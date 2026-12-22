//! Independent investigation format. Never change the v1 compare contract.
use crate::{
    scan_with_trace,
    trace::{Collector, Trace},
    Counts, Limits, Result, SuitePath,
};
use serde::Serialize;
use serde_json::{json, Value};
use std::{collections::BTreeMap, io::Write, sync::Arc};

#[derive(Serialize)]
pub(crate) struct Outcome {
    #[serde(skip)]
    pub raw: crate::trace::Direct,
    id: String,
    pub status: String,
    pub message: String,
    pub trace: Vec<Arc<Trace>>,
}
// An ordinal keeps duplicate names separate when no cross-run join is needed.
type Key = (SuitePath, String, usize);
pub(crate) type Run = BTreeMap<Key, Outcome>;

pub(crate) fn read(
    path: &str,
    limits: Limits,
    comparing: bool,
    timing: Option<&mut crate::profile::Profile>,
) -> Result<(Counts, Run)> {
    let mut evidence = Collector::default();
    let mut rows = Vec::new();
    // A single large suite teardown message can appear in every corrected row.
    // Bound retained text after expansion, independently of the pending spool.
    let mut remaining = 128usize << 20;
    let counts = scan_with_trace(
        path,
        limits,
        true,
        crate::Observers {
            diagnostic: None,
            trace: Some(&mut evidence),
            timing,
        },
        |suite, t| {
            let failed = t.status == "FAIL";
            for bytes in [t.id.len(), t.name.len(), t.message.len()] {
                remaining = remaining
                    .checked_sub(bytes)
                    .ok_or("analysis exceeds 128 MiB of result text per run")?;
            }
            rows.push((
                (
                    suite.clone(),
                    t.name.clone(),
                    if comparing { 0 } else { rows.len() },
                ),
                Outcome {
                    raw: crate::trace::Direct::Other,
                    id: t.id.clone(),
                    status: t.status.clone(),
                    message: if failed || t.status == "SKIP" {
                        t.message.clone()
                    } else {
                        String::new()
                    },
                    trace: Vec::new(),
                },
            ));
            Ok(())
        },
    )
    .map_err(|e| format!("{path:?} {e}"))?;
    let mut run = Run::new();
    for (ordinal, (key, mut value)) in rows.into_iter().enumerate() {
        if value.status == "FAIL" {
            value.raw = evidence.raw(ordinal);
            value.trace = evidence.paths(ordinal)
        }
        if run.insert(key, value).is_some() {
            return Err("ambiguous duplicate suite path and test name in analysis".into());
        }
    }
    Ok((counts, run))
}

// Only mask explicit request identifiers. Keep codes, amounts, host names,
// assertions and every other number intact. Preserve exact text on every case.
fn pattern(message: &str, exact: bool) -> String {
    if exact || message.contains("<id>") {
        return message.to_owned();
    }
    let mut result = String::with_capacity(message.len());
    for token in message.split_inclusive(char::is_whitespace) {
        let mut masked = false;
        for prefix in ["request_id=", "request-id=", "trace_id=", "trace-id="] {
            if let Some(rest) = token.strip_prefix(prefix) {
                let id = rest.trim_end();
                if id.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-')
                    && id.bytes().any(|b| b.is_ascii_digit())
                {
                    result.push_str(prefix);
                    result.push_str("<id>");
                    result.push_str(&rest[id.len()..]);
                    masked = true;
                    break;
                }
            }
        }
        if !masked {
            result.push_str(token)
        }
    }
    result
}

#[derive(Serialize)]
struct Case {
    suite: SuitePath,
    name: String,
    change: &'static str,
    before: Option<Outcome>,
    after: Option<Outcome>,
}
fn classify(
    before: Option<&Outcome>,
    after: &Outcome,
    baseline: bool,
    exact: bool,
) -> &'static str {
    if !baseline {
        return "observed";
    }
    let Some(old) = before else { return "added" };
    match (old.status.as_str(), after.status.as_str()) {
        ("FAIL", "FAIL")
            if old.trace != after.trace
                || old.message.contains("<id>") != after.message.contains("<id>")
                || pattern(&old.message, exact) != pattern(&after.message, exact) =>
        {
            "changed_failure"
        }
        (a, b) if a == b => "unchanged",
        ("PASS", "FAIL") => "regression",
        ("SKIP", "FAIL") => "now_failing",
        ("FAIL", "PASS") => "recovered",
        (_, "SKIP") => "now_skipped",
        _ => "now_passing",
    }
}

#[derive(PartialEq, Eq, PartialOrd, Ord)]
struct Signature {
    literal_marker: bool,
    path: Vec<Arc<Trace>>,
    message: String,
    // There is no evidence of a shared symptom if both fields are absent.
    isolated: Option<usize>,
}
#[derive(Default)]
struct Group {
    cases: Vec<Case>,
    attention: usize,
}
struct Writer<'a, W> {
    out: &'a mut W,
    html: bool,
    json: bool,
}
impl<W: Write> Writer<'_, W> {
    fn record(&mut self, value: Value) -> Result<()> {
        if self.html {
            writeln!(self.out, "{}", value.to_string().replace('<', "\\u003c"))?;
        } else {
            serde_json::to_writer(&mut self.out, &value)?;
            writeln!(self.out)?;
        }
        Ok(())
    }
    fn case(&mut self, case: &Case, group: Option<usize>) -> Result<()> {
        if self.html || self.json {
            self.record(json!({"type":"case","group":group,"case":case}))?;
        } else {
            let status = |o: &Option<Outcome>| {
                o.as_ref()
                    .map_or("missing".to_string(), |v| v.status.clone())
            };
            write!(self.out, "    {:?} / {:?}", case.suite, case.name)?;
            if case.change != "observed" {
                write!(
                    self.out,
                    "  {} ({} -> {})",
                    case.change,
                    status(&case.before),
                    status(&case.after)
                )?;
            }
            writeln!(self.out)?;
            if case.change == "changed_failure" {
                let old = case.before.as_ref().unwrap();
                writeln!(self.out, "      Before {:?}", old.message)?;
                for path in &old.trace {
                    writeln!(self.out, "        {}  {:?}", path.phase, path.keywords)?;
                }
                writeln!(
                    self.out,
                    "      Now    {:?}",
                    case.after.as_ref().unwrap().message
                )?;
            }
        }
        Ok(())
    }
}

// Keep individual matching strict. In the dashboard only, retain current
// evidence and aggregate timings when identities cannot be joined safely.
fn unique(run: &Run) -> bool {
    let mut keys = run.keys().map(|(s, n, _)| (s, n)).peekable();
    while let Some(key) = keys.next() {
        if keys.peek() == Some(&key) {
            return false;
        }
    }
    true
}
fn keyed(run: Run) -> Run {
    run.into_iter()
        .map(|((suite, name, _), t)| ((suite, name, 0), t))
        .collect()
}
pub fn run(
    paths: &[String],
    limits: Limits,
    out: &mut impl Write,
    html: bool,
    json: bool,
    exact: bool,
    source: Option<&str>,
) -> Result<bool> {
    let mut baseline = paths.len() == 2;
    let extra = html || source.is_some();
    let mut previous = (baseline && extra).then(crate::profile::Profile::default);
    let mut timing = extra.then(crate::profile::Profile::observed);
    let mut old = if baseline {
        read(&paths[0], limits, !html, previous.as_mut())?.1
    } else {
        Run::new()
    };
    let current = paths.last().unwrap();
    let (counts, mut rows) = read(current, limits, baseline && !html, timing.as_mut())?;
    let mut advice = if let Some(p) = timing.as_ref() {
        let mut history = crate::advice::History::default();
        if let Some(b) = previous.as_ref() {
            history.add(b, &old)?;
        }
        Some(history.finish(p, &rows, source)?)
    } else {
        None
    };
    if baseline && html {
        if unique(&old) && unique(&rows) {
            old = keyed(old);
            rows = keyed(rows);
        } else {
            baseline = false;
            old.clear();
            advice.as_mut().unwrap().warnings.insert(0,"Ambiguous test names. Showing current failures and aggregate timing comparison only.".into());
        }
    }
    let mut groups = BTreeMap::<Signature, Group>::new();
    let mut changes = Vec::new();
    let mut totals = BTreeMap::new();
    for (n, (key, after)) in rows.into_iter().enumerate() {
        let before = old.remove(&key);
        let change = classify(before.as_ref(), &after, baseline, exact);
        *totals.entry(change).or_insert(0usize) += 1;
        let (suite, name, _) = key;
        if after.status == "FAIL" {
            let message = pattern(&after.message, exact);
            let signature = Signature {
                literal_marker: after.message.contains("<id>"),
                isolated: (message.trim().is_empty() && after.trace.is_empty()).then_some(n),
                message,
                path: after.trace.clone(),
            };
            let g = groups.entry(signature).or_default();
            g.attention += usize::from(!matches!(change, "unchanged" | "observed"));
            g.cases.push(Case {
                suite,
                name,
                change,
                before,
                after: Some(after),
            });
        } else if !matches!(change, "unchanged" | "observed") {
            changes.push(Case {
                suite,
                name,
                change,
                before,
                after: Some(after),
            });
        }
    }
    for ((suite, name, _), before) in old {
        *totals.entry("removed").or_default() += 1;
        changes.push(Case {
            suite,
            name,
            change: "removed",
            before: Some(before),
            after: None,
        });
    }
    let mut ranked: Vec<_> = groups.into_iter().collect();
    ranked.sort_by_key(|(_, g)| std::cmp::Reverse((g.attention, g.cases.len())));
    let mut w = Writer { out, html, json };
    if html {
        w.out.write_all(include_bytes!("investigate.html"))?;
        let mut profile = crate::profile::Report::new(timing.unwrap(), previous);
        profile.advice = advice.take();
        serde_json::to_writer(HtmlJson(&mut *w.out), &profile)?;
        writeln!(w.out)?;
        writeln!(
            w.out,
            r#"</script><script type="application/json" id="records">"#
        )?
    }
    if html || json {
        w.record(json!({"type":"analysis","format":1,"file":current,"baseline":if baseline{Some(&paths[0])}else{None},
        "total":counts.total(),"fail":counts.fail,"pass":counts.pass,"skip":counts.skip,"groups":ranked.len(),"changes":totals,"exact":exact}))?;
    } else {
        writeln!(
            w.out,
            "{} tests   {} passed   {} failed   {} skipped   {} failure groups",
            counts.total(),
            counts.pass,
            counts.fail,
            counts.skip,
            ranked.len()
        )?;
        if let Some(a) = advice {
            a.print(w.out)?;
        }
        if baseline {
            for (kind, n) in totals {
                writeln!(w.out, "  {kind}  {n}")?
            }
        }
        if counts.fail > 0 {
            writeln!(
                w.out,
                "Grouped by failure message and keyword path. Verify shared causes in Robot logs."
            )?
        }
    }
    let concise = !html && !json;
    let total_groups = ranked.len();
    for (i, (signature, mut g)) in ranked.into_iter().enumerate() {
        if concise && i == 10 {
            writeln!(
                w.out,
                "\n{} more groups. Use --html or --json for all evidence.",
                total_groups - i
            )?;
            break;
        }
        g.cases.sort_by_key(|c| c.change == "unchanged");
        let id = i + 1;
        if html || json {
            w.record(json!({"type":"group","id":id,"size":g.cases.len(),"attention":g.attention,"pattern":signature.message,"trace":signature.path}))?;
        } else {
            writeln!(
                w.out,
                "\n#{id}  {} affected   {:?}",
                g.cases.len(),
                signature.message
            )?;
            for path in signature.path {
                writeln!(w.out, "  {}  {:?}", path.phase, path.keywords)?
            }
        }
        for case in g.cases.iter().take(if concise { 3 } else { usize::MAX }) {
            w.case(case, Some(id))?
        }
        if concise && g.cases.len() > 3 {
            writeln!(
                w.out,
                "    + {} more tests. Use --html or --json for all evidence.",
                g.cases.len() - 3
            )?;
        }
    }
    if !changes.is_empty() && !html && !json {
        writeln!(w.out, "\nOther changes")?
    }
    for (n, case) in changes.iter().enumerate() {
        if concise && n == 10 {
            writeln!(
                w.out,
                "    + {} more changes. Use --html or --json for all evidence.",
                changes.len() - n
            )?;
            break;
        }
        w.case(case, None)?
    }
    if html {
        w.out.write_all(include_bytes!("investigate-end.html"))?;
        crate::advice::end_html(w.out)?
    }
    Ok(counts.fail > 0)
}

// Escape script boundaries while preserving streaming output and its byte limit.
pub(crate) struct HtmlJson<W>(pub W);

impl<W: Write> Write for HtmlJson<W> {
    fn write(&mut self, bytes: &[u8]) -> std::io::Result<usize> {
        for (i, part) in bytes.split(|b| *b == b'<').enumerate() {
            if i > 0 {
                self.0.write_all(br"\u003c")?;
            }
            self.0.write_all(part)?;
        }
        Ok(bytes.len())
    }
    fn flush(&mut self) -> std::io::Result<()> {
        self.0.flush()
    }
}
