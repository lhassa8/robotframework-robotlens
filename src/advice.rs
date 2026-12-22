//! Findings are review leads. Keep observed facts separate from proposed actions.
use crate::{
    analysis::{self, Run},
    profile::Profile,
    source::Index,
    Limits, Result,
};
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    io::Write,
};

fn label(s: &str) -> String {
    if s.chars().count() > 200 {
        format!("{}…", s.chars().take(200).collect::<String>())
    } else {
        s.to_owned()
    }
}
#[derive(Default, Serialize)]
pub struct Wait {
    calls: u64,
    self_us: u64,
    tests: usize,
    #[serde(skip)]
    last: Option<usize>,
    examples: Vec<String>,
}
impl Wait {
    pub fn observe(&mut self, us: u64, id: Option<usize>, name: &str) {
        self.calls += 1;
        self.self_us += us;
        if id.is_some() && id != self.last {
            self.tests += 1;
            self.last = id;
            if self.examples.len() < 3 {
                self.examples.push(label(name))
            }
        }
    }
}
#[derive(Default, Serialize)]
struct Finding {
    kind: &'static str,
    subject: String,
    evidence: String,
    action: &'static str,
    source: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    metrics: Option<serde_json::Value>,
}
#[derive(Serialize)]
pub struct Advice {
    format: u8,
    tests: usize,
    failed: usize,
    prior_runs: usize,
    measured_us: u64,
    omitted: u64,
    pub warnings: Vec<String>,
    findings: Vec<Finding>,
    hidden: usize,
}
impl Advice {
    pub fn print(&self, out: &mut impl Write) -> Result<()> {
        writeln!(
            out,
            "{} tests · {} failed · {} previous runs · {:.3}s measured keyword self time",
            self.tests,
            self.failed,
            self.prior_runs,
            self.measured_us as f64 / 1e6
        )?;
        for w in &self.warnings {
            writeln!(out, "Caution — {w}")?;
        }
        for f in self.findings.iter().take(12) {
            writeln!(out, "\n{}  {:?}\n  {}", f.kind, f.subject, f.evidence)?;
            if let Some(s) = &f.source {
                writeln!(out, "  Possible source {s:?}")?
            }
            writeln!(out, "  {}", f.action)?;
        }
        if self.findings.is_empty() {
            writeln!(
                out,
                "No prioritized findings. Review Robot logs for context."
            )?
        }
        if self.findings.len() > 12 || self.hidden > 0 {
            writeln!(
                out,
                "Showing {} of {} findings. Use --json for details.",
                self.findings.len().min(12),
                self.findings.len() + self.hidden
            )?
        }
        Ok(())
    }
}
#[derive(Default)]
struct Cluster {
    affected: usize,
    passed: usize,
    failed: usize,
    examples: Vec<String>,
}
fn recurring(path: &[String]) -> Option<&str> {
    path.windows(3)
        .find(|w| w[0] == w[1] && w[1] == w[2])
        .map(|w| w[0].as_str())
}
fn failures(rows: &Run, index: &Index) -> Vec<Finding> {
    let mut buckets = BTreeMap::new();
    for ((_, name, _), r) in rows.iter().filter(|(_, r)| r.status == "FAIL") {
        let msg = r.message.to_lowercase();
        let mut seen = BTreeSet::new();
        for t in &r.trace {
            if let Some(k) = recurring(&t.keywords) {
                seen.insert(("recursion", k, k));
            }
            if t.phase != "Test body" {
                if let Some(first) = t.keywords.first() {
                    seen.insert((
                        t.phase,
                        first.as_str(),
                        t.keywords.get(1).map_or("", String::as_str),
                    ));
                }
            }
        }
        let class = if msg.contains("stopped due to a fatal error")
            || msg.contains("execution terminated by signal")
        {
            Some("interrupted")
        } else if [
            "sessionnotcreated",
            "could not create a session",
            "already paired with",
            "browser session not created",
        ]
        .iter()
        .any(|x| msg.contains(x))
        {
            Some("browser session")
        } else if [
            "no module named",
            "no keyword with name",
            "importing library",
            "library does not exist",
        ]
        .iter()
        .any(|x| msg.contains(x))
        {
            Some("dependency")
        } else if [
            "connection refused",
            "failed to establish a new connection",
            "connection reset",
            "name resolution",
            "connectionerror",
        ]
        .iter()
        .any(|x| msg.contains(x))
        {
            Some("connection")
        } else if [
            "element with locator",
            "element not found",
            "no such element",
            "element '",
            "locator.waitfor",
            "locator.click",
        ]
        .iter()
        .any(|x| msg.contains(x))
        {
            Some("locator")
        } else {
            None
        };
        if let Some(kind) = class {
            let path = r
                .trace
                .iter()
                .find(|t| t.phase == "Test body")
                .or_else(|| r.trace.first())
                .map(|t| t.keywords.as_slice())
                .unwrap_or_default();
            let leaf = path.last().map_or("", String::as_str);
            let caller = path.iter().rev().nth(1).map_or("", String::as_str);
            seen.insert((kind, caller, leaf));
        }
        for key in seen {
            let c: &mut Cluster = buckets.entry(key).or_default();
            c.affected += 1;
            c.passed += usize::from(r.raw == crate::trace::Direct::Pass);
            c.failed += usize::from(r.raw == crate::trace::Direct::Fail);
            if c.examples.len() < 3 {
                c.examples.push(label(name))
            }
        }
    }
    let mut findings = Vec::new();
    for ((kind, parent, child), c) in buckets {
        let action=match kind{
            "recursion"=>"Repeated self-call. Check for a wrapper shadowing a library keyword. Qualify the library call and retest in isolation.",
            "Suite teardown"=>"Inspect cleanup first. Investigate tests already failing before the suite override separately.",
            "Test teardown"=>"Check cleanup and original test evidence separately.",
            "Suite setup"|"Test setup"=>"Verify the shared setup before rerunning individual tests.",
            "browser session"=>"Check browser ownership, driver compatibility and concurrent sessions.",
            "dependency"=>"Verify imports, keyword spelling and dependencies in the actual runner.",
            "connection"=>"Check endpoint availability and network configuration from the runner.",
            "locator"=>"Compare selectors and page readiness in the original logs. Different elements may be affected.",
            _=>"Check the first failure and runner shutdown logs. Interrupted tests may be downstream effects.",
        };
        let subject = match (parent, child) {
            ("", "") => "Run".to_owned(),
            ("", _) => label(child),
            (_, "") => label(parent),
            _ if parent == child => label(parent),
            _ => format!("{} → {}", label(parent), label(child)),
        };
        let mut evidence = format!("{} affected tests", c.affected);
        if kind == "Suite teardown" {
            evidence += &format!(
                " · {} passed and {} failed before suite overrides",
                c.passed, c.failed
            );
        }
        findings.push((kind!="recursion",std::cmp::Reverse(c.affected),Finding{kind,subject,evidence,action,source:index.locate(parent,child),
            metrics:Some(serde_json::json!({"affected":c.affected,"direct_pass":c.passed,"direct_fail":c.failed,"examples":c.examples}))}));
    }
    findings.sort_by_key(|v| (v.0, v.1));
    findings.into_iter().map(|v| v.2).collect()
}

type Selection = BTreeMap<(crate::SuitePath, String), usize>;
fn selection(rows: &Run) -> Selection {
    let mut s = Selection::new();
    for (suite, name, _) in rows.keys() {
        *s.entry((suite.clone(), name.clone())).or_default() += 1
    }
    s
}
#[derive(Default)]
pub struct History {
    samples: BTreeMap<String, Vec<(u64, u64)>>,
    runs: usize,
    entries: usize,
    labels: usize,
    first: Option<Selection>,
    environment: Option<String>,
    changed: bool,
    outcomes: Option<(usize, usize)>,
    partial: bool,
}
fn median(mut values: Vec<f64>) -> f64 {
    values.sort_by(f64::total_cmp);
    let i = values.len() / 2;
    (values[i] + values[(values.len() - 1) / 2]) / 2.
}
fn outcomes(rows: &Run) -> (usize, usize) {
    (
        rows.values().filter(|v| v.status == "FAIL").count(),
        rows.values().filter(|v| v.status == "SKIP").count(),
    )
}
impl History {
    pub fn add(&mut self, p: &Profile, rows: &Run) -> Result<()> {
        let s = selection(rows);
        if self.runs == 0 {
            self.first = Some(s);
            self.environment = p.environment.clone();
            self.outcomes = Some(outcomes(rows));
        } else {
            self.changed |= self.first.as_ref() != Some(&s) || self.environment != p.environment;
        }
        self.changed |= self.outcomes != Some(outcomes(rows));
        self.runs += 1;
        self.partial |= p.omitted > 0 || p.data.is_empty();
        for (name, m) in &p.data {
            self.entries += 1;
            self.labels += name.len();
            if self.entries > 1_000_000 || self.labels > 128 << 20 {
                return Err("history exceeds keyword sample budget".into());
            }
            self.samples
                .entry(name.clone())
                .or_default()
                .push((m.calls, m.self_us));
        }
        Ok(())
    }
    pub fn finish(self, p: &Profile, rows: &Run, source: Option<&str>) -> Result<Advice> {
        let index = Index::load(source)?;
        let current = selection(rows);
        let changed = self.changed
            || self.first.as_ref().is_some_and(|s| {
                *s != current
                    || self.environment != p.environment
                    || self.outcomes != Some(outcomes(rows))
            });
        let partial = self.partial || p.omitted > 0 || p.data.is_empty();
        let mut warnings = vec![];
        if current.values().any(|n| *n > 1) {
            warnings.push("Duplicate test identities. Timing and current evidence only. No individual cross-run matching.".into())
        }
        if changed {
            warnings.push("Test selection, failure or skip counts, or Robot generator changed. Treat timing differences as observations.".into())
        }
        if partial {
            warnings.push(
                "Partial or absent timing data. Check omitted calls and use original XML.".into(),
            )
        }
        if self.runs > 0 && self.runs < 3 {
            warnings.push("Fewer than three prior runs. Differences are observations only.".into())
        }
        if index.skipped > 0 {
            warnings.push(format!(
                "Skipped {} linked, oversized or non-UTF-8 source entries.",
                index.skipped
            ))
        }
        let mut findings = failures(rows, &index);
        if source.is_some() && index.empty() {
            warnings.push(
                "No recognizable Robot call sites found. Check the source directory and syntax."
                    .into(),
            )
        }
        let mut waits = p.waits.iter().collect::<Vec<_>>();
        waits.sort_by_key(|(_, w)| std::cmp::Reverse(w.self_us));
        for (parent, w) in waits {
            if w.self_us == 0 || (w.self_us < 1_000_000 && w.calls < 3) {
                continue;
            }
            let share = 100. * w.self_us as f64 / p.total.max(1) as f64;
            let subject = if parent.is_empty() {
                "BuiltIn.Sleep".into()
            } else {
                format!("{} → BuiltIn.Sleep", label(parent))
            };
            let site = if parent.is_empty() && w.tests == 1 {
                &w.examples[0]
            } else {
                parent
            };
            let evidence = format!(
                "{:.2}s across {} calls · {:.1}% of measured self time · {} test{} containing calls",
                w.self_us as f64 / 1e6,
                w.calls,
                share,
                w.tests,
                if w.tests == 1 { "" } else { "s" }
            );
            findings.push(Finding{
                kind:"fixed wait",
                subject,
                source:index.locate(site,"Sleep"),
                evidence,
                action:"Check whether the test requires a specific delay. Try a readiness check or shorter wait in isolation. Repeat on each backend. Savings may be smaller than measured time.",
                metrics:Some(serde_json::to_value(w)?)
            });
        }
        for name in [
            "SeleniumLibrary.Open Browser",
            "Browser.New Browser",
            "AppiumLibrary.Open Application",
        ] {
            if let Some(m) = p
                .data
                .get(name)
                .filter(|m| m.calls >= 3 && m.self_us >= 5_000_000 && m.self_us >= p.total / 5)
            {
                findings.push(Finding{
                    kind:"session startup",
                    subject:name.into(),
                    evidence:format!("{:.2}s in {} launches · {:.1}% of measured self time · {:.2}s slowest",m.self_us as f64/1e6,m.calls,100.*m.self_us as f64/p.total as f64,m.max_us as f64/1e6),
                    action:"Compare driver and runner startup costs. Test a shared process only with fresh, isolated sessions. Check for leaked state.",
                    metrics:Some(serde_json::json!({"calls":m.calls,"self_us":m.self_us,"max_us":m.max_us,"examples":[label(&m.example)]})),
                    ..Default::default()
                });
            }
        }
        if self.runs > 0 {
            let mut changes = Vec::new();
            for name in self
                .samples
                .keys()
                .chain(p.data.keys())
                .collect::<BTreeSet<_>>()
            {
                let prior = self
                    .samples
                    .get(name)
                    .map(Vec::as_slice)
                    .unwrap_or_default();
                let now = p.data.get(name);
                let time = now.map_or(0, |m| m.self_us) as f64;
                let mut times = prior.iter().map(|v| v.1 as f64).collect::<Vec<_>>();
                times.resize(self.runs, 0.);
                let base = median(times.clone());
                let diff = time - base;
                let spread = median(times.iter().map(|v| (v - base).abs()).collect());
                if diff.abs() < 250_000. || diff.abs() < base * 0.15 || diff.abs() <= 3. * spread {
                    continue;
                }
                let calls = now.map_or(0, |m| m.calls) as f64;
                let matched = prior.len() == self.runs && now.is_some();
                let count = if matched {
                    median(prior.iter().map(|v| v.0 as f64).collect())
                } else {
                    0.
                };
                let volume = if matched {
                    Some((calls - count) * base / count)
                } else {
                    None
                };
                let rate = volume.map(|v| diff - v);
                let kind = if now.is_none() {
                    "no longer measured"
                } else if prior.is_empty() {
                    "newly measured"
                } else if !matched {
                    "intermittent"
                } else if diff < 0. {
                    "decrease"
                } else if self.runs >= 3 && !changed && !partial && times.iter().all(|v| time > *v)
                {
                    "possible regression"
                } else {
                    "increase"
                };
                let mut evidence = format!(
                    "{:+.3}s vs {:.3}s median · {:.3}s now · {} of {} prior runs measured",
                    diff / 1e6,
                    base / 1e6,
                    time / 1e6,
                    prior.len(),
                    self.runs
                );
                if let (Some(v), Some(r)) = (volume, rate) {
                    evidence += &format!(
                        " · calls {count} → {calls} · {:+.3}s from count, {:+.3}s from average",
                        v / 1e6,
                        r / 1e6
                    );
                }
                changes.push((diff.abs(),Finding{kind,subject:label(name),evidence,action:if matched{"Compare inputs, retries, environment and worker counts. Confirm the change in repeated runs."}else{"Check renames, omitted calls and test selection. Unmeasured runs count as zero for this comparison."},
                    metrics:Some(serde_json::json!({"median_us":base,"current_us":time,"delta_us":diff,"mad_us":spread,"prior_measured":prior.len(),"calls_us":volume,"average_us":rate})),..Default::default()}));
            }
            changes.sort_by(|a, b| b.0.total_cmp(&a.0));
            findings.extend(changes.into_iter().map(|x| x.1));
        }
        let hidden = findings.len().saturating_sub(100);
        findings.truncate(100);
        Ok(Advice {
            format: 1,
            tests: rows.len(),
            failed: rows.values().filter(|r| r.status == "FAIL").count(),
            prior_runs: self.runs,
            measured_us: p.total,
            omitted: p.omitted,
            warnings,
            findings,
            hidden,
        })
    }
}
pub fn run(
    paths: &[String],
    limits: Limits,
    out: &mut impl Write,
    json: bool,
    html: bool,
    source: Option<&str>,
) -> Result<bool> {
    let (last, prior) = paths.split_last().unwrap();
    let mut history = History::default();
    for path in prior {
        let mut p = Profile::default();
        let (_, rows) = analysis::read(path, limits, false, Some(&mut p))?;
        history.add(&p, &rows)?;
    }
    let mut p = Profile::observed();
    let (counts, rows) = analysis::read(last, limits, false, Some(&mut p))?;
    let report = history.finish(&p, &rows, source)?;
    if html {
        out.write_all(include_bytes!("advice.html"))?;
        serde_json::to_writer(analysis::HtmlJson(&mut *out), &report)?;
        out.write_all(include_bytes!("advice-end.html"))?;
        end_html(out)?;
    } else if json {
        serde_json::to_writer(&mut *out, &report)?;
        writeln!(out)?;
    } else {
        report.print(out)?
    }
    Ok(counts.fail > 0)
}

pub fn end_html(out: &mut impl Write) -> Result<()> {
    out.write_all(include_bytes!("finding.js"))?;
    out.write_all(b"</script></body></html>\n")?;
    Ok(())
}
