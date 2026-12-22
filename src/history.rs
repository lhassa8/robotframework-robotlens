use crate::{
    report::{Counts, Limits, Result, SuitePath},
    scan,
};
use serde_json::{json, Value};
use std::{collections::BTreeMap, io::Write, thread};

type Key = (SuitePath, String);
type Run = BTreeMap<Key, (char, Option<f64>)>;

fn load(path: &str, limits: Limits) -> Result<(Run, Counts)> {
    let mut rows = Run::new();
    let counts = scan(path, limits, true, |suite, t| {
        let code = match t.status.as_str() {
            "PASS" => 'P',
            "FAIL" => 'F',
            "SKIP" => 'S',
            _ => return Err("unsupported test status".into()),
        };
        if rows
            .insert((suite.clone(), t.name.clone()), (code, t.elapsed))
            .is_some()
        {
            return Err(format!("duplicate test {:?} in suite {suite:?}", t.name).into());
        }
        Ok(())
    })
    .map_err(|e| format!("{path:?} {e}"))?;
    Ok((rows, counts))
}

#[derive(Default)]
struct History {
    timeline: String,
    pass: usize,
    fail: usize,
    skip: usize,
    changes: usize,
    previous: Option<char>,
    timed: usize,
    mean: f64,
}

impl History {
    fn add(&mut self, index: usize, code: char, elapsed: Option<f64>) {
        // Timeline positions are ASCII, one byte per supplied run.
        self.timeline
            .extend(std::iter::repeat_n('-', index - self.timeline.len()));
        self.timeline.push(code);
        if code == 'S' {
            self.skip += 1;
            return;
        }
        if code == 'P' {
            self.pass += 1;
        } else {
            self.fail += 1;
        }
        if self.previous.is_some_and(|old| old != code) {
            self.changes += 1;
        }
        self.previous = Some(code);
        if let Some(seconds) = elapsed {
            self.timed += 1;
            self.mean += (seconds - self.mean) / self.timed as f64;
        }
    }

    fn category(&self) -> &'static str {
        match (self.changes, self.previous) {
            (0, None) => "no_outcome",
            (0, Some('P')) => "passing",
            (0, _) => "failing",
            (1, Some('P')) => "recovered",
            (1, _) => "regressed",
            _ => "flaky",
        }
    }
}

fn rate(pass: u64, fail: u64) -> Option<f64> {
    (pass + fail > 0).then(|| pass as f64 / (pass + fail) as f64)
}

fn record(out: &mut impl Write, value: Value, html: bool) -> Result<()> {
    if html {
        writeln!(out, "{}", value.to_string().replace('<', "\\u003c"))?;
    } else {
        writeln!(out, "{value}")?;
    }
    Ok(())
}

pub fn run(
    paths: &[String],
    jobs: usize,
    limits: Limits,
    out: &mut impl Write,
    only_flaky: bool,
    html: bool,
    json_output: bool,
) -> Result<(bool, bool)> {
    let mut tests: BTreeMap<Key, History> = BTreeMap::new();
    let mut totals = Vec::new();
    let mut merge = |(rows, counts): (Run, Counts)| {
        for (key, (code, elapsed)) in rows {
            tests
                .entry(key)
                .or_default()
                .add(totals.len(), code, elapsed);
        }
        totals.push(counts);
    };
    for batch in paths.chunks(jobs) {
        if batch.len() == 1 {
            merge(load(&batch[0], limits)?);
        } else {
            thread::scope(|scope| -> Result<()> {
                let mut readers = Vec::new();
                for path in batch {
                    readers.push(thread::Builder::new().spawn_scoped(scope, move || {
                        load(path, limits).map_err(|e| e.to_string())
                    })?);
                }
                for reader in readers {
                    merge(reader.join().map_err(|_| "reader panicked")??);
                }
                Ok(())
            })?;
        }
    }

    let candidates = tests.values().filter(|h| h.changes >= 2).count();
    let structured = html || json_output;
    if html {
        out.write_all(include_bytes!("shell.html"))?;
        out.write_all(include_bytes!("history-header.html"))?;
    }
    if !structured {
        writeln!(
            out,
            "{} runs   {} unique tests   Flaky candidates: {candidates}",
            paths.len(),
            tests.len()
        )?;
    }
    if !only_flaky {
        for (i, (path, c)) in paths.iter().zip(&totals).enumerate() {
            let pass_rate = rate(c.pass, c.fail);
            if structured {
                record(
                    out,
                    json!({"type":"run","run":i+1,"file":path,"total":c.total(),
                    "pass":c.pass,"fail":c.fail,"skip":c.skip,"pass_rate":pass_rate}),
                    html,
                )?;
            } else {
                let pct = pass_rate.map_or("—".into(), |r| format!("{:.1}%", r * 100.0));
                writeln!(
                    out,
                    "{:>3}  {path:?}   {} passed   {} failed   {} skipped   {pct}",
                    i + 1,
                    c.pass,
                    c.fail,
                    c.skip
                )?;
            }
        }
    }
    if !structured {
        writeln!(
            out,
            "\nOldest first    P pass   F fail   S skipped   - missing"
        )?;
    }
    for ((suite, name), mut h) in tests {
        if only_flaky && h.changes < 2 {
            continue;
        }
        let missing = paths.len() - h.pass - h.fail - h.skip;
        h.timeline
            .extend(std::iter::repeat_n('-', paths.len() - h.timeline.len()));
        let mean = (h.timed > 0).then_some(h.mean);
        if structured {
            record(
                out,
                json!({"type":"test","name":name,"suite":suite,"timeline":h.timeline,
                "category":h.category(),"flaky":h.changes>=2,"changes":h.changes,
                "pass":h.pass,"fail":h.fail,"skip":h.skip,"missing":missing,
                "pass_rate":rate(h.pass as u64,h.fail as u64),
                "mean_seconds":mean,"timed_runs":h.timed}),
                html,
            )?;
        } else {
            let time = mean.map_or("—".into(), |s| format!("{s:.3}s"));
            writeln!(
                out,
                "{}  {:<11}  changes={}   avg {time}   {suite:?} / {name:?}",
                h.timeline,
                h.category(),
                h.changes
            )?;
        }
    }
    if html {
        out.write_all(include_bytes!("history-footer.html"))?;
    }
    Ok((totals.last().is_some_and(|c| c.fail > 0), candidates > 0))
}
