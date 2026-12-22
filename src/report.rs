use quick_xml::{
    events::{BytesStart, Event},
    Reader,
};
use std::io::Read;
use std::sync::Arc;
use std::{borrow::Cow, error::Error, io::BufRead};

pub type SuitePath = Arc<[Arc<str>]>;

fn check_chars(s: &str) -> Result<()> {
    if s.chars().any(|c| matches!(c, '\x00'..='\x08' | '\x0b' | '\x0c' | '\x0e'..='\x1f' | '\u{fffe}' | '\u{ffff}')) {
        return Err("invalid XML character".into());
    }
    Ok(())
}

pub type Result<T> = std::result::Result<T, Box<dyn Error>>;

#[derive(Default)]
pub struct Test {
    pub id: String,
    pub name: String,
    pub status: String,
    pub elapsed: Option<f64>,
    pub message: String,
}

#[derive(Default, Debug, PartialEq, Clone, Copy)]
pub struct Counts {
    pub pass: u64,
    pub fail: u64,
    pub skip: u64,
}

impl Counts {
    pub fn total(&self) -> u64 {
        self.pass + self.fail + self.skip
    }
}

// XML 1.0 sections 2.11 and 3.3.3: normalize literal whitespace before
// resolving character references. In particular, &#13; must remain a CR.
fn line_ends(raw: &str) -> Cow<'_, str> {
    if raw.contains('\r') {
        Cow::Owned(raw.replace("\r\n", "\n").replace('\r', "\n"))
    } else {
        Cow::Borrowed(raw)
    }
}

pub(crate) fn attr(e: &BytesStart, key: &str) -> Result<Option<String>> {
    let Some(a) = e.try_get_attribute(key)? else {
        return Ok(None);
    };
    let mut raw = line_ends(&a.value);
    if raw.contains(['\n', '\t']) {
        raw = Cow::Owned(raw.replace(['\n', '\t'], " "));
    }
    Ok(Some(quick_xml::escape::unescape(&raw)?.into_owned()))
}

fn required(e: &BytesStart, key: &str) -> Result<String> {
    attr(e, key)?.ok_or_else(|| format!("missing {key} attribute").into())
}

#[derive(Clone, Copy, PartialEq)]
enum Override {
    Skip,
    Fail,
    // Robot 4.0 also failed previously skipped tests. 4.1 changed that rule.
    FailAll,
}

impl Counts {
    fn from_stat(e: &BytesStart) -> Result<Self> {
        Ok(Self {
            pass: required(e, "pass")?.parse()?,
            fail: required(e, "fail")?.parse()?,
            skip: required(e, "skip")?.parse()?,
        })
    }

    fn status(&self) -> &'static str {
        if self.fail > 0 {
            "FAIL"
        } else if self.pass > 0 {
            "PASS"
        } else {
            "SKIP"
        }
    }

    fn apply(&mut self, action: Override) {
        if action == Override::FailAll {
            self.fail = self.total();
            self.skip = 0;
            self.pass = 0;
        } else if action == Override::Skip {
            self.skip = self.total();
            self.pass = 0;
            self.fail = 0;
        } else {
            self.fail += self.pass;
            self.pass = 0;
        }
    }
}

impl Test {
    fn apply(&mut self, action: Override, message: &str) {
        if action == Override::Skip {
            self.status = "SKIP".into();
            let old = std::mem::take(&mut self.message);
            self.message = format!("Skipped in parent suite teardown:\n{message}");
            if !old.is_empty() {
                self.message.push_str("\n\nEarlier message:\n");
                self.message.push_str(&old);
            }
        } else {
            if action == Override::FailAll || self.status != "SKIP" {
                self.status = "FAIL".into();
            }
            self.message.push_str(if self.message.is_empty() {
                "Parent suite teardown failed:\n"
            } else {
                "\n\nAlso parent suite teardown failed:\n"
            });
            self.message.push_str(message);
        }
    }
}

#[derive(Default)]
struct Frame {
    index: usize,
    declared: Option<String>,
    teardown: Option<String>,
    message: String,
    counts: Counts,
}

#[derive(Clone, Copy, PartialEq)]
enum Node {
    Root,
    Suite,
    TestCase,
    Outcome,
    SuiteStatus,
    Teardown,
    TeardownStatus,
    Statistics,
    Total,
    SuiteStats,
    Errors,
    ExecutionError,
    Diagnostic,
    Other,
}

fn status(e: &BytesStart) -> Result<String> {
    let s = required(e, "status")?;
    if !matches!(s.as_str(), "PASS" | "FAIL" | "SKIP") {
        return Err(format!("unsupported status {s:?}").into());
    }
    Ok(s)
}

#[derive(Clone, Copy, Default)]
pub struct Limits {
    pub strict: bool,
    pub minimum: Option<u64>,
    pub bytes: Option<u64>,
    pub event: Option<u64>,
    pub field: Option<usize>,
    pub spool: Option<usize>,
    pub tests: Option<usize>,
    pub suites: Option<usize>,
    pub depth: Option<usize>,
    pub memory_only: bool,
}

// Summary needs only counters. Other commands delay emitting rows until all
// enclosing suites and trailing execution errors have been reconciled.
#[cfg(test)]
pub fn read(
    input: impl BufRead,
    limits: Limits,
    collect: bool,
    mut emit: impl FnMut(&SuitePath, &Test) -> Result<()>,
) -> Result<Counts> {
    read_traced(
        input,
        limits,
        collect,
        crate::Observers::default(),
        &mut emit,
    )
}
pub fn read_traced(
    input: impl BufRead,
    limits: Limits,
    collect: bool,
    mut observers: crate::Observers,
    emit: &mut dyn FnMut(&SuitePath, &Test) -> Result<()>,
) -> Result<Counts> {
    use Node::*;
    // A one-byte lookahead distinguishes EOF at the exact limit from a
    // valid-looking prefix followed by data. This also works on stdin.
    let cap = limits.bytes.unwrap_or(u64::MAX).saturating_add(1);
    let mut xml = Reader::from_reader(input.take(cap).take(u64::MAX));
    let event_cap = limits.event.unwrap_or(u64::MAX).saturating_add(1);
    let mut text_sizes = Vec::<usize>::new();
    let mut tests_seen = 0usize;
    let max_depth = limits.depth.unwrap_or(512);
    xml.config_mut().expand_empty_elements = true;
    xml.config_mut().check_comments = true;
    let mut buf = Vec::new();
    let mut stack = Vec::new();
    let mut suites: Vec<Frame> = Vec::new();
    let mut names: Vec<Arc<str>> = Vec::new();
    let mut paths: Vec<SuitePath> = Vec::new();
    let mut test_ids = std::collections::HashSet::new();
    let mut parents = Vec::new();
    let mut overrides = Vec::new();
    let mut seen_decl = false;
    let mut suite_ids = std::collections::HashMap::new();
    let mut per_suite = Vec::new();
    let mut rows = crate::rows::Rows::new(limits.memory_only, limits.spool);
    let mut test = Test::default();
    let mut generator = String::new();
    let mut legacy_fail_all = false;
    let mut seen_root = false;
    let mut seen_stats = false;
    let mut seen_errors = false;
    let mut expected = None;
    let mut diagnostic = String::new();

    loop {
        let parent = stack.last().copied();
        // Bound the bytes consumed by one parser call, even for an
        // unterminated token. The inner Take tracks the whole document.
        xml.get_mut().set_limit(event_cap);
        let event = xml.read_event_into(&mut buf);
        if xml.get_ref().get_ref().limit() == 0 {
            return Err("input exceeds --max-bytes".into());
        }
        if xml.get_ref().limit() == 0 {
            return Err("XML parser read exceeds --max-event-bytes".into());
        }
        let event = event?;
        if limits.strict {
            let raw = &*event;
            check_chars(raw)?;
            if matches!(event, Event::GeneralRef(_)) {
                check_chars(&quick_xml::escape::unescape(&format!("&{raw};"))?)?;
            }
        }
        if let Some(max) = limits.field {
            match &event {
                Event::Start(_) => text_sizes.push(0),
                Event::End(_) => {
                    text_sizes.pop();
                }
                Event::Text(_) | Event::CData(_) | Event::GeneralRef(_) => {
                    if let Some(size) = text_sizes.last_mut() {
                        let delimiters = if matches!(event, Event::GeneralRef(_)) {
                            2
                        } else {
                            0
                        };
                        *size = size.saturating_add(event.len()).saturating_add(delimiters);
                        if *size > max {
                            return Err("element text exceeds --max-field-bytes".into());
                        }
                    }
                }
                _ => {}
            }
        }
        match event {
            Event::Decl(decl) => {
                if seen_root || seen_decl {
                    return Err("unexpected XML declaration".into());
                }
                seen_decl = true;
                if let Some(enc) = decl.encoding() {
                    if !enc?.eq_ignore_ascii_case("utf-8") {
                        return Err("expected UTF-8 XML".into());
                    }
                }
            }
            Event::Start(e) => {
                if stack.len() >= max_depth {
                    return Err(format!("XML nesting exceeds --max-depth {max_depth}").into());
                }
                // Check all attributes on result-bearing elements, including
                // duplicate keys after the attribute we need.
                if limits.strict || limits.field.is_some() || !matches!(parent, Some(Other)) {
                    for a in e.attributes() {
                        let a = a?;
                        if limits.strict {
                            let raw = &*a.value;
                            if raw.contains('<') {
                                return Err("invalid XML attribute".into());
                            }
                            check_chars(&quick_xml::escape::unescape(raw)?)?;
                        }
                        if limits.field.is_some_and(|max| a.value.len() > max) {
                            return Err("attribute exceeds --max-field-bytes".into());
                        }
                    }
                }
                if (parent == Some(Suite) && suites.last().is_some_and(|f| f.declared.is_some()))
                    || (parent == Some(TestCase) && !test.status.is_empty())
                {
                    return Err("unexpected content after result status".into());
                }
                let node = match (parent, e.name().as_ref()) {
                    (None, "robot") if !seen_root => {
                        let schema = required(&e, "schemaversion")?;
                        if !matches!(schema.as_str(), "2" | "3" | "4" | "5") {
                            return Err(format!("unsupported Robot schema {schema:?}").into());
                        }
                        let generator_attr = attr(&e, "generator")?.unwrap_or_default();
                        let mut parts = generator_attr.split_whitespace();
                        generator = parts.next().unwrap_or("").to_ascii_lowercase();
                        legacy_fail_all = schema == "2"
                            && parts
                                .next()
                                .is_some_and(|v| v == "4.0" || v.starts_with("4.0."));
                        seen_root = true;
                        Root
                    }
                    (None, _) => return Err("expected a single robot root".into()),
                    (Some(Root | Suite), "suite") => {
                        if parent == Some(Root) && !per_suite.is_empty() {
                            return Err("multiple root suites".into());
                        }
                        if e.try_get_attribute("src")?.is_some() {
                            return Err("split suite XML is unsupported, combine the report with Rebot first".into());
                        }
                        let index = per_suite.len();
                        if limits.suites.is_some_and(|n| index >= n) {
                            return Err("input exceeds --max-suites".into());
                        }
                        let id = attr(&e, "id")?;
                        if limits.strict && id.as_deref().is_none_or(|id| id.trim().is_empty()) {
                            return Err("--strict requires a suite id".into());
                        }
                        if let Some(id) = id {
                            if suite_ids.insert(id, index).is_some() {
                                return Err("duplicate suite id".into());
                            }
                        }
                        let name = required(&e, "name")?;
                        if limits.strict && name.trim().is_empty() {
                            return Err("empty suite name".into());
                        }
                        names.push(Arc::from(name));
                        // Share ancestor strings and paths across result rows.
                        if collect {
                            paths.push(Arc::from(names.as_slice()));
                        }
                        parents.push(suites.last().map(|p| p.index));
                        overrides.push(None);
                        per_suite.push(Counts::default());
                        suites.push(Frame {
                            index,
                            ..Frame::default()
                        });
                        Suite
                    }
                    (Some(Suite), "status") => {
                        let frame = suites.last_mut().ok_or("missing suite")?;
                        // The content-after-status guard above also rejects duplicates.
                        frame.declared = Some(status(&e)?);
                        SuiteStatus
                    }
                    (Some(Suite), "test") => {
                        if limits.tests.is_some_and(|n| tests_seen >= n) {
                            return Err("input exceeds --max-tests".into());
                        }
                        tests_seen += 1;
                        test = Test {
                            name: required(&e, "name")?,
                            id: required(&e, "id")?,
                            ..Test::default()
                        };
                        if limits.strict
                            && (test.name.trim().is_empty()
                                || test.id.trim().is_empty()
                                || !test_ids.insert(test.id.clone()))
                        {
                            return Err(
                                "--strict requires named tests and unique nonempty test ids".into(),
                            );
                        }
                        TestCase
                    }
                    (Some(TestCase), "status") => {
                        test.status = status(&e)?;
                        if let Some(t) = observers.trace.as_deref_mut() {
                            t.direct(&test.status);
                        }
                        if let Some(raw) = attr(&e, "elapsed")? {
                            let elapsed = raw.parse::<f64>()?;
                            if !elapsed.is_finite() || elapsed < 0.0 {
                                return Err("invalid elapsed time".into());
                            }
                            test.elapsed = Some(elapsed);
                        }
                        Outcome
                    }
                    (Some(Suite), "kw") if attr(&e, "type")?.as_deref() == Some("TEARDOWN") => {
                        Teardown
                    }
                    (Some(Teardown), "status") => {
                        let frame = suites.last_mut().ok_or("missing suite")?;
                        // A dry-run fixture is useful diagnostic evidence. It must never
                        // enter the normal validated result path.
                        let value = match observers.diagnostic.as_deref_mut() {
                            Some(d) if attr(&e, "status")?.as_deref() == Some("NOT RUN") => {
                                d.unexecuted_teardowns += 1;
                                "NOT RUN".to_string()
                            }
                            _ => status(&e)?,
                        };
                        if frame.teardown.replace(value).is_some() {
                            return Err("duplicate teardown status".into());
                        }
                        TeardownStatus
                    }
                    (Some(Root), "statistics") if !seen_stats && !per_suite.is_empty() => {
                        if limits.strict && seen_errors {
                            return Err("statistics after errors".into());
                        }
                        seen_stats = true;
                        Statistics
                    }
                    (Some(Statistics), "total") if expected.is_none() => Total,
                    (Some(Statistics), "suite") => SuiteStats,
                    (Some(Statistics), "tag") => Other,
                    (Some(Total), "stat") if expected.is_none() => {
                        expected = Some(Counts::from_stat(&e)?);
                        Other
                    }
                    (Some(SuiteStats), "stat") => {
                        let id = required(&e, "id")?;
                        let index = suite_ids
                            .remove(&id)
                            .ok_or("unknown or repeated suite statistic")?;
                        if Counts::from_stat(&e)? != per_suite[index] {
                            return Err(format!("inconsistent statistics for suite {id:?}").into());
                        }
                        Other
                    }
                    (Some(Root), "errors") if !seen_errors && !per_suite.is_empty() => {
                        seen_errors = true;
                        Errors
                    }
                    (Some(Errors), "msg") => match required(&e, "level")?.as_str() {
                        "ERROR" | "FATAL" => ExecutionError,
                        "WARN" | "INFO" | "DEBUG" | "TRACE" => Diagnostic,
                        _ => return Err("unknown framework diagnostic level".into()),
                    },
                    (
                        Some(
                            Root | Outcome | SuiteStatus | TeardownStatus | Statistics | Total
                            | SuiteStats | Errors | ExecutionError | Diagnostic,
                        ),
                        _,
                    )
                    | (_, "robot" | "suite" | "test" | "errors" | "statistics") => {
                        return Err("unexpected result structure".into())
                    }
                    _ => Other,
                };
                if let Some(c) = observers.trace.as_deref_mut() {
                    match node {
                        Suite => c.suite(),
                        TestCase => c.test(),
                        _ => c.start(&e, stack.len())?,
                    }
                }
                if let Some(t) = observers.timing.as_deref_mut() {
                    match node {
                        Suite => t.enter(names.last().unwrap()),
                        TestCase => t.enter_test(&test.name),
                        _ => t.start(&e, stack.len())?,
                    }
                }
                stack.push(node);
            }
            Event::Text(t)
                if parent.is_none() && !t.as_bytes().iter().all(u8::is_ascii_whitespace) =>
            {
                return Err("text outside robot root".into())
            }
            Event::CData(_) if parent.is_none() => return Err("CDATA outside robot root".into()),
            event @ (Event::Text(_) | Event::CData(_) | Event::GeneralRef(_))
                if matches!(parent, Some(Outcome | TeardownStatus | ExecutionError)) =>
            {
                let text = match &event {
                    Event::Text(t) => line_ends(t),
                    Event::CData(t) => line_ends(t),
                    Event::GeneralRef(r) => {
                        let raw = format!("&{};", r.as_ref());
                        Cow::Owned(quick_xml::escape::unescape(&raw)?.into_owned())
                    }
                    _ => unreachable!(),
                };
                match parent {
                    Some(Outcome) if collect => test.message.push_str(&text),
                    Some(TeardownStatus) if collect => suites
                        .last_mut()
                        .ok_or("missing suite")?
                        .message
                        .push_str(&text),
                    Some(ExecutionError) => diagnostic
                        .extend(text.chars().take(500usize.saturating_sub(diagnostic.len()))),
                    _ => {}
                }
            }
            Event::Text(t)
                if matches!(
                    parent,
                    Some(Root | Suite | TestCase | Errors | Statistics | Total | SuiteStats)
                ) && !t.as_bytes().iter().all(u8::is_ascii_whitespace) =>
            {
                return Err("unexpected text in result structure".into())
            }
            Event::GeneralRef(_) if parent.is_none() => {
                return Err("reference outside robot root".into())
            }
            Event::CData(_) | Event::GeneralRef(_)
                if matches!(
                    parent,
                    Some(Root | Suite | TestCase | Errors | Statistics | Total | SuiteStats)
                ) =>
            {
                return Err("unexpected CDATA in result structure".into())
            }
            Event::DocType(_) => return Err("DOCTYPE is unsupported".into()),
            Event::End(_) => {
                let node = stack.pop().ok_or("unexpected closing tag")?;
                if let Some(c) = observers.trace.as_deref_mut() {
                    match node {
                        Suite => c.end_suite(),
                        TestCase => c.end_test(),
                        _ => c.end(stack.len()),
                    }
                }
                if let Some(t) = observers.timing.as_deref_mut() {
                    match node {
                        Suite | TestCase => t.leave(),
                        _ => t.end(stack.len())?,
                    }
                }
                match node {
                    TestCase => {
                        let frame = suites.last_mut().ok_or("missing suite")?;
                        match test.status.as_str() {
                            "PASS" => frame.counts.pass += 1,
                            "FAIL" => frame.counts.fail += 1,
                            "SKIP" => frame.counts.skip += 1,
                            _ => return Err("test missing status".into()),
                        }
                        if let Some(d) = observers.diagnostic.as_deref_mut() {
                            d.observe(&test);
                        }
                        if collect {
                            rows.push(frame.index, &test)?;
                        }
                    }
                    Teardown if suites.last().is_none_or(|f| f.teardown.is_none()) => {
                        return Err("missing suite teardown status".into())
                    }
                    ExecutionError => {
                        if let Some(d) = observers.diagnostic.as_deref_mut() {
                            d.error(std::mem::take(&mut diagnostic));
                        } else {
                            return Err(
                                format!("Robot Framework execution error: {diagnostic:?}").into()
                            );
                        }
                    }
                    Statistics | Total if expected.is_none() => {
                        return Err("missing aggregate totals".into())
                    }
                    Suite => {
                        let mut f = suites.pop().ok_or("missing suite")?;
                        let declared = f.declared.ok_or("missing suite status")?;
                        if let Some(kind @ ("FAIL" | "SKIP")) = f.teardown.as_deref() {
                            // Rebot output already contains the post-teardown outcomes.
                            match generator.as_str() {
                                "robot" => {
                                    let action = if kind == "SKIP" {
                                        Override::Skip
                                    } else if legacy_fail_all {
                                        Override::FailAll
                                    } else {
                                        Override::Fail
                                    };
                                    f.counts.apply(action);
                                    for c in &mut per_suite[f.index + 1..] {
                                        c.apply(action);
                                    }
                                    overrides[f.index] = Some((action, f.message));
                                }
                                "rebot" => {}
                                _ => {
                                    return Err(
                                        "cannot resolve teardown without Robot or Rebot generator"
                                            .into(),
                                    )
                                }
                            }
                        }
                        if declared != f.counts.status() {
                            return Err(format!(
                                "suite {:?} declares {declared}, test outcomes imply {}",
                                names,
                                f.counts.status()
                            )
                            .into());
                        }
                        per_suite[f.index] = f.counts;
                        if let Some(p) = suites.last_mut() {
                            p.counts.pass += f.counts.pass;
                            p.counts.fail += f.counts.fail;
                            p.counts.skip += f.counts.skip;
                        }
                        names.pop();
                    }
                    _ => {}
                }
            }
            Event::Eof => break,
            _ => {}
        }
        buf.clear();
    }
    if !stack.is_empty() || per_suite.is_empty() {
        return Err("incomplete Robot XML".into());
    }
    if limits.strict && (!seen_stats || !seen_errors || !suite_ids.is_empty()) {
        return Err(
            "--strict requires totals, statistics for every suite and an errors section".into(),
        );
    }
    let counts = per_suite[0];
    if expected.is_some_and(|stats| stats != counts) {
        return Err("test counts disagree with Robot totals".into());
    }
    if let Some(minimum) = limits.minimum {
        let executed = counts.pass + counts.fail;
        if executed < minimum {
            return Err(format!(
                "only {executed} PASS/FAIL outcomes, below --min-executed {minimum}"
            )
            .into());
        }
    }
    // Keep one copy of each teardown message. Materialize its effect
    // only on the current row, from the innermost suite outwards.
    rows.replay(|index, row| {
        let mut suite = Some(index);
        while let Some(i) = suite {
            if let Some((action, message)) = &overrides[i] {
                row.apply(*action, message);
            }
            suite = parents[i];
        }
        emit(&paths[index], row)
    })?;
    Ok(counts)
}
#[cfg(test)]
mod tests {
    use super::*;

    fn parse(xml: &str) -> Result<Counts> {
        read(xml.as_bytes(), Limits::default(), true, |_, _| Ok(()))
    }

    #[test]
    fn direct_status_only() {
        let xml = r#"<robot schemaversion="5"><suite name="A"><suite name="B">
            <test id="1" name="x"><kw><status status="FAIL"/></kw>
            <status status="PASS" elapsed="1.2">a&amp;<![CDATA[<b>]]></status></test>
            <status status="PASS"/></suite><status status="PASS"/></suite></robot>"#;
        let counts = read(xml.as_bytes(), Limits::default(), true, |s, t| {
            assert_eq!(
                s.iter().map(AsRef::as_ref).collect::<Vec<&str>>(),
                ["A", "B"]
            );
            assert_eq!(t.message, "a&<b>");
            assert_eq!(t.elapsed, Some(1.2));
            Ok(())
        })
        .unwrap();
        assert_eq!(counts.pass, 1);
        assert_eq!(counts.fail, 0);
    }

    #[test]
    fn xml_whitespace() {
        let xml=b"<robot schemaversion='5'><suite name='A\r\nB'><test name='X\tY&#9;Z' id='1'><status status='PASS'>a\rb\r\nc&#13;d<![CDATA[e\r\nf]]></status></test><status status='PASS'/></suite></robot>";
        let counts = read(&xml[..], Limits::default(), true, |s, t| {
            assert_eq!(s.iter().map(AsRef::as_ref).collect::<Vec<&str>>(), ["A B"]);
            assert_eq!(t.name, "X Y\tZ");
            assert_eq!(t.message, "a\nb\nc\rde\nf");
            Ok(())
        })
        .unwrap();
        assert_eq!(counts.pass, 1);
    }

    #[test]
    fn invalid_inputs() {
        let valid = r#"<robot schemaversion="5"><suite name="A"><test id="1" name="X"><status status="PASS"/></test><status status="PASS"/></suite></robot>"#;
        assert!(parse(valid).is_ok());
        for bad in [
            String::new(), valid.replace("5","9"), valid.replace("PASS","UNKNOWN"),
            valid.replace("</test>","</suite>"), valid.replace("</robot>",""),
            valid.replace("<status status=\"PASS\"/>",""),
            valid.replace("</test>","<status status=\"FAIL\"/></test>"),
            valid.replace("</robot>",r#"<statistics><total><stat pass="0" fail="1" skip="0"/></total></statistics></robot>"#),
            format!("<!DOCTYPE robot>{valid}"), format!("{valid}{valid}"),
            format!("{}{}", "<robot schemaversion=\"5\">", "<a>".repeat(513)),
        ] {
            assert!(parse(&bad).is_err(), "{bad}");
        }
    }
}
