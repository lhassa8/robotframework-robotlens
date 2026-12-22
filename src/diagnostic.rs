//! Non-authoritative, bounded evidence from the strict reader. No replay or CI success.
use crate::{Limits, Observers, Result, Test};
use serde::Serialize;
use std::io::Write;

#[derive(Default, Serialize)]
pub struct Diagnostic {
    format: u8,
    authoritative: bool,
    stop: Option<String>,
    pub unexecuted_teardowns: usize,
    completed_records: usize,
    direct_failures: usize,
    failure_examples: Vec<String>,
    framework_errors: usize,
    errors: Vec<String>,
    next_step: &'static str,
}
impl Diagnostic {
    pub fn observe(&mut self, t: &Test) {
        self.completed_records += 1;
        if t.status == "FAIL" {
            self.direct_failures += 1;
            if self.failure_examples.len() < 5 {
                self.failure_examples
                    .push(t.name.chars().take(200).collect());
            }
        }
    }
    pub fn error(&mut self, msg: String) {
        self.framework_errors += 1;
        if self.errors.len() < 5 {
            self.errors.push(msg)
        }
    }
}
pub fn run(path: &str, mut limits: Limits, out: &mut impl Write, json: bool) -> Result<()> {
    limits.strict = true;
    let mut d = Diagnostic {
        format: 1,
        ..Default::default()
    };
    let result = crate::scan_with_trace(
        path,
        limits,
        false,
        Observers {
            diagnostic: Some(&mut d),
            ..Default::default()
        },
        |_, _| Ok(()),
    );
    if let Err(e) = result {
        let s = e.to_string();
        if e.is::<std::io::Error>() || s.contains("--max-") {
            return Err(e);
        }
        d.stop = Some(s.chars().take(500).collect());
    }
    d.next_step = if d.framework_errors > 0 {
        "Resolve runner errors and regenerate complete XML."
    } else if d.unexecuted_teardowns > 0 || d.stop.as_ref().is_some_and(|s| s.contains("NOT RUN")) {
        "Inspect unexecuted fixtures and dry-run settings. Verify with Robot."
    } else if d.stop.is_some() {
        "Check the input and obtain a complete report. Later records may be missing."
    } else {
        "Use summary --strict for validated outcomes, including suite overrides."
    };
    if json {
        serde_json::to_writer(&mut *out, &d)?;
        writeln!(out)?
    } else {
        writeln!(
            out,
            "UNVERIFIED · direct records only · no suite corrections · never use for CI"
        )?;
        writeln!(
            out,
            "{} completed test records · {} direct failures · {} framework errors",
            d.completed_records, d.direct_failures, d.framework_errors
        )?;
        if d.unexecuted_teardowns > 0 {
            writeln!(
                out,
                "  {} unexecuted suite teardowns",
                d.unexecuted_teardowns
            )?;
        }
        for name in d.failure_examples {
            writeln!(out, "  Test {name:?}")?
        }
        for error in d.errors {
            writeln!(out, "  Framework {error:?}")?
        }
        if let Some(reason) = d.stop {
            writeln!(out, "  Stopped at {reason:?}")?
        }
        writeln!(out, "{}", d.next_step)?;
    }
    Ok(())
}
