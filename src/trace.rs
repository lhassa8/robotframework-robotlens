//! Optional streaming evidence. A failing child only propagates through failing
//! parents. A passing retry, TRY or error handler discards its failed children.
use crate::report::{attr, Result};
use quick_xml::events::BytesStart;
use serde::Serialize;
use std::sync::Arc;

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize)]
pub struct Trace {
    pub phase: &'static str,
    pub keywords: Vec<String>,
}
#[derive(Default)]
struct Frame {
    depth: usize,
    phase: &'static str,
    keyword: Option<String>,
    failed: bool,
    // Last failing branch, innermost first until the outer keyword closes.
    branch: Vec<String>,
}
#[derive(Default)]
struct Fixture {
    parent: Option<usize>,
    setup: Option<Arc<Trace>>,
    teardown: Option<Arc<Trace>>,
}
#[derive(Default, Clone, Copy, PartialEq)]
pub enum Direct {
    Pass,
    Fail,
    #[default]
    Other,
}
#[derive(Default)]
struct Evidence {
    raw: Direct,
    suite: usize,
    setup: Option<Arc<Trace>>,
    body: Option<Arc<Trace>>,
    teardown: Option<Arc<Trace>>,
}
#[derive(Default)]
pub struct Collector {
    stack: Vec<Frame>,
    fixtures: Vec<Fixture>,
    suite: Option<usize>,
    in_test: bool,
    rows: Vec<Evidence>,
}
impl Collector {
    pub fn suite(&mut self) {
        self.fixtures.push(Fixture {
            parent: self.suite,
            ..Default::default()
        });
        self.suite = Some(self.fixtures.len() - 1);
    }
    pub fn end_suite(&mut self) {
        self.suite = self.fixtures[self.suite.unwrap()].parent;
    }
    pub fn test(&mut self) {
        self.in_test = true;
        self.rows.push(Evidence {
            suite: self.suite.unwrap(),
            ..Default::default()
        });
    }
    pub fn direct(&mut self, status: &str) {
        self.rows.last_mut().unwrap().raw = match status {
            "PASS" => Direct::Pass,
            "FAIL" => Direct::Fail,
            _ => Direct::Other,
        };
    }
    pub fn raw(&self, index: usize) -> Direct {
        self.rows[index].raw
    }
    pub fn end_test(&mut self) {
        self.in_test = false;
    }
    pub fn start(&mut self, e: &BytesStart, depth: usize) -> Result<()> {
        if self.suite.is_none() {
            return Ok(());
        }
        let mut f = Frame {
            depth,
            ..Default::default()
        };
        match e.name().as_ref() {
            "status" => {
                if let Some(top) = self.stack.last_mut().filter(|t| t.depth + 1 == depth) {
                    top.failed = attr(e, "status")?.as_deref() == Some("FAIL");
                }
                return Ok(());
            }
            "kw" => {
                let name = attr(e, "name")?.unwrap_or_default();
                let owner = attr(e, "owner")?
                    .or(attr(e, "library")?)
                    .unwrap_or_default();
                f.keyword = Some(if owner.is_empty() {
                    name
                } else {
                    format!("{owner}.{name}")
                });
                f.phase = match (self.in_test, attr(e, "type")?.as_deref()) {
                    (true, Some("SETUP")) => "Test setup",
                    (true, Some("TEARDOWN")) => "Test teardown",
                    (false, Some("SETUP")) => "Suite setup",
                    (false, Some("TEARDOWN")) => "Suite teardown",
                    _ => "Test body",
                };
            }
            "try" | "branch" | "if" | "iter" | "for" | "while" | "group" => f.phase = "Test body",
            _ => return Ok(()),
        }
        self.stack.push(f);
        Ok(())
    }
    pub fn end(&mut self, depth: usize) {
        if self.stack.last().is_none_or(|f| f.depth != depth) {
            return;
        }
        let mut f = self.stack.pop().unwrap();
        if !f.failed {
            return;
        }
        if let Some(name) = f.keyword {
            f.branch.push(name)
        }
        if f.branch.is_empty() {
            return;
        }
        if let Some(parent) = self.stack.last_mut() {
            parent.branch = f.branch;
            return;
        }
        f.branch.reverse();
        let path = Some(Arc::new(Trace {
            phase: f.phase,
            keywords: f.branch,
        }));
        if self.in_test {
            let row = self.rows.last_mut().unwrap();
            match f.phase {
                "Test setup" => row.setup = path,
                "Test teardown" => row.teardown = path,
                _ => row.body = path,
            }
        } else {
            let suite = &mut self.fixtures[self.suite.unwrap()];
            match f.phase {
                "Suite setup" => suite.setup = path,
                "Suite teardown" => suite.teardown = path,
                _ => {}
            }
        }
    }
    // Use document position, not test IDs (which may repeat in legacy XML).
    // Resolve late fixture failures only after the parser validates the run.
    pub fn paths(&self, ordinal: usize) -> Vec<Arc<Trace>> {
        let row = &self.rows[ordinal];
        let mut suite = Some(row.suite);
        let mut trace = Vec::new();
        let mut teardown = Vec::new();
        while let Some(i) = suite {
            let f = &self.fixtures[i];
            trace.extend(f.setup.iter().cloned());
            teardown.extend(f.teardown.iter().cloned());
            suite = f.parent;
        }
        trace.reverse();
        trace.extend(
            [&row.setup, &row.body, &row.teardown]
                .into_iter()
                .flatten()
                .cloned(),
        );
        trace.extend(teardown);
        trace
    }
}
