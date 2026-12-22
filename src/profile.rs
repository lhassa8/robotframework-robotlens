//! Attribute only time outside child keywords. Control-flow elements are
//! transparent. Unmeasured direct children make the parent's self time unknown.
use crate::{
    report::{attr, Result},
    scan_with_trace, Limits,
};
use quick_xml::events::BytesStart;
use serde::Serialize;
use std::{collections::BTreeMap, io::Write, sync::Arc};

#[derive(Default)]
struct Frame {
    depth: usize,
    name: String,
    elapsed: Option<u64>,
    children: Option<u64>,
    excluded: bool,
    seen: bool,
}
#[derive(Default, Serialize)]
pub struct Metric {
    pub calls: u64,
    pub self_us: u64,
    pub max_us: u64,
    pub example: Arc<str>,
}
#[derive(Default)]
pub struct Profile {
    frames: Vec<Frame>,
    observe: bool,
    ordinal: usize,
    test_depth: Option<usize>,
    pub waits: BTreeMap<String, crate::advice::Wait>,
    pub environment: Option<String>,
    pub data: BTreeMap<String, Metric>,
    location: Vec<Arc<str>>,
    label_bytes: usize,
    pub omitted: u64,
    pub total: u64,
}

// Legacy Robot timestamps are local calendar readings, YYYYMMDD HH:MM:SS.sss.
// Convert both ends on a common Gregorian day axis, including midnight.
fn stamp(s: &str) -> Option<u64> {
    if !s.is_ascii() || s.len() < 17 || &s[8..9] != " " || &s[11..12] != ":" || &s[14..15] != ":" {
        return None;
    }
    let num = |i, j| {
        let digits = s.get(i..j)?;
        digits
            .bytes()
            .all(|b| b.is_ascii_digit())
            .then(|| digits.parse::<u64>().ok())
            .flatten()
    };
    let (y, m, d) = (num(0, 4)?, num(4, 6)?, num(6, 8)?);
    let (h, n, t) = (num(9, 11)?, num(12, 14)?, num(15, 17)?);
    if y == 0 || !(1..=12).contains(&m) || h >= 24 || n >= 60 || t >= 60 {
        return None;
    }
    let leap = y % 4 == 0 && (y % 100 != 0 || y % 400 == 0);
    let months = [
        31,
        28 + u64::from(leap),
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ];
    let i = m as usize - 1;
    if d == 0 || d > months[i] {
        return None;
    }
    let a = y - 1;
    let days = 365 * a + a / 4 - a / 100 + a / 400 + months[..i].iter().sum::<u64>() + d - 1;
    let frac = if s.len() == 17 {
        0
    } else {
        let digits = s[17..].strip_prefix('.')?;
        if digits.len() > 6 || !digits.bytes().all(|x| x.is_ascii_digit()) {
            return None;
        }
        digits.parse::<u64>().ok()? * 10u64.pow(6 - digits.len() as u32)
    };
    Some((((days * 24 + h) * 60 + n) * 60 + t) * 1_000_000 + frac)
}
fn elapsed(e: &BytesStart) -> Result<Option<u64>> {
    if let Some(s) = attr(e, "elapsed")? {
        let v = s.parse::<f64>().unwrap_or(f64::NAN) * 1e6;
        return Ok((0.0..=9_007_199_254_740_991.0)
            .contains(&v)
            .then(|| v.round() as u64));
    }
    let start = attr(e, "starttime")?.and_then(|s| stamp(&s));
    let end = attr(e, "endtime")?.and_then(|s| stamp(&s));
    Ok(start.zip(end).and_then(|(a, b)| b.checked_sub(a)))
}
impl Profile {
    pub fn observed() -> Self {
        Self {
            observe: true,
            ..Self::default()
        }
    }
    pub fn enter_test(&mut self, name: &str) {
        self.ordinal += 1;
        self.enter(name);
        self.test_depth = Some(self.location.len());
    }
    pub fn enter(&mut self, name: &str) {
        self.location.push(Arc::from(name))
    }
    pub fn leave(&mut self) {
        if self.test_depth == Some(self.location.len()) {
            self.test_depth = None;
        }
        self.location.pop();
    }
    pub fn start(&mut self, e: &BytesStart, depth: usize) -> Result<()> {
        if e.name().as_ref() == "robot" {
            self.environment = attr(e, "generator")?;
        }
        if self.location.is_empty() {
            return Ok(());
        }
        if e.name().as_ref() == "kw" {
            let owner = attr(e, "owner")?
                .or(attr(e, "library")?)
                .unwrap_or_default();
            let name = attr(e, "name")?.unwrap_or_default();
            self.frames.push(Frame {
                depth,
                name: if owner.is_empty() {
                    name
                } else {
                    format!("{owner}.{name}")
                },
                children: Some(0),
                ..Default::default()
            });
        } else if e.name().as_ref() == "status" {
            if let Some(f) = self.frames.last_mut().filter(|f| f.depth + 1 == depth) {
                if f.seen {
                    return Err("duplicate keyword status".into());
                }
                f.seen = true;
                f.excluded = attr(e, "status")?.as_deref() == Some("NOT RUN");
                f.elapsed = elapsed(e)?;
            }
        }
        Ok(())
    }
    pub fn end(&mut self, depth: usize) -> Result<()> {
        if self.frames.last().is_none_or(|f| f.depth != depth) {
            return Ok(());
        }
        let f = self.frames.pop().unwrap();
        if f.excluded {
            return Ok(());
        }
        let measured = f
            .elapsed
            .zip(f.children)
            .and_then(|(a, b)| a.checked_sub(b));
        if let Some(parent) = self.frames.last_mut() {
            parent.children = parent
                .children
                .zip(f.elapsed.filter(|_| measured.is_some()))
                .and_then(|(a, b)| a.checked_add(b));
        }
        let Some(us) = measured else {
            self.omitted += 1;
            return Ok(());
        };
        self.total = self
            .total
            .checked_add(us)
            .filter(|v| *v <= 9_007_199_254_740_991)
            .ok_or("keyword time exceeds safe range")?;
        if self.observe && f.name == "BuiltIn.Sleep" {
            let caller = self.frames.last().map_or("", |p| p.name.as_str());
            if caller.len() > 4096 || (self.waits.len() >= 4096 && !self.waits.contains_key(caller))
            {
                return Err("too many or oversized wait callers".into());
            }
            let w = self.waits.entry(caller.to_owned()).or_default();
            w.observe(
                us,
                self.test_depth.map(|_| self.ordinal),
                self.location.last().unwrap(),
            );
        }
        let name_len = f.name.len();
        let m = self.data.entry(f.name).or_default();
        if m.calls == 0 || us > m.max_us {
            // A single long test name may appear once per distinct keyword.
            let example = self.location.last().unwrap();
            self.label_bytes = (self.label_bytes - m.example.len())
                .checked_add(if m.calls == 0 { name_len } else { 0 })
                .and_then(|size| size.checked_add(example.len()))
                .filter(|size| *size <= 128 << 20)
                .ok_or("profile exceeds 128 MiB of keyword and example labels per run")?;
            m.max_us = us;
            m.example = example.clone();
        }
        m.calls += 1;
        m.self_us += us;
        Ok(())
    }
}

#[derive(Serialize)]
pub struct Entry {
    name: String,
    current: Option<Metric>,
    before: Option<Metric>,
    delta_us: Option<i64>,
}
#[derive(Serialize)]
pub struct Report {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub advice: Option<crate::advice::Advice>,
    format: u8,
    total_us: u64,
    omitted: u64,
    before_us: Option<u64>,
    before_omitted: Option<u64>,
    keywords: Vec<Entry>,
}
impl Report {
    pub fn new(current: Profile, before: Option<Profile>) -> Self {
        let before_us = before.as_ref().map(|p| p.total);
        let before_omitted = before.as_ref().map(|p| p.omitted);
        let mut old = before.unwrap_or_default().data;
        let mut keywords = Vec::new();
        for (name, m) in current.data {
            let prev = old.remove(&name);
            let delta_us = prev.as_ref().map(|p| m.self_us as i64 - p.self_us as i64);
            keywords.push(Entry {
                name,
                current: Some(m),
                before: prev,
                delta_us,
            });
        }
        for (name, m) in old {
            keywords.push(Entry {
                name,
                current: None,
                before: Some(m),
                delta_us: None,
            });
        }
        keywords.sort_by_key(|k| std::cmp::Reverse(k.current.as_ref().map(|v| v.self_us)));
        Self {
            advice: None,
            format: 1,
            total_us: current.total,
            omitted: current.omitted,
            before_us,
            before_omitted,
            keywords,
        }
    }
}
pub fn run(paths: &[String], limits: Limits, out: &mut impl Write, json: bool) -> Result<bool> {
    let mut before = None;
    let mut current = Profile::default();
    let mut fail = false;
    for (i, path) in paths.iter().enumerate() {
        if i > 0 {
            before = Some(std::mem::take(&mut current))
        }
        fail = scan_with_trace(
            path,
            limits,
            false,
            crate::Observers {
                diagnostic: None,
                trace: None,
                timing: Some(&mut current),
            },
            |_, _| Ok(()),
        )
        .map_err(|e| format!("{path:?} {e}"))?
        .fail
            > 0;
    }
    let report = Report::new(current, before);
    if json {
        serde_json::to_writer(&mut *out, &report)?;
        writeln!(out)?;
    } else {
        writeln!(
            out,
            "{:.3}s measured keyword self time   {} omitted calls",
            report.total_us as f64 / 1e6,
            report.omitted
        )?;
        if let Some(prev) = report.before_us {
            writeln!(
                out,
                "Baseline {:.3}s   {} omitted calls",
                prev as f64 / 1e6,
                report.before_omitted.unwrap()
            )?;
        }
        writeln!(
            out,
            "Time excludes nested keywords. Totals can overlap across parallel workers."
        )?;
        for row in report.keywords.iter().take(10) {
            let Some(m) = &row.current else { break };
            writeln!(
                out,
                "{:.3}s  {:?}   {} calls   {:.2} ms/call   slowest in {:?}",
                m.self_us as f64 / 1e6,
                row.name,
                m.calls,
                m.self_us as f64 / 1000.0 / m.calls as f64,
                m.example
            )?;
            if let Some(p) = &row.before {
                writeln!(
                    out,
                    "    {:+.3}s vs baseline   previously {} calls at {:.2} ms/call",
                    row.delta_us.unwrap() as f64 / 1e6,
                    p.calls,
                    p.self_us as f64 / 1000.0 / p.calls as f64
                )?;
            }
            if row.name == "BuiltIn.Sleep" {
                writeln!(
                    out,
                    "    Check whether a condition-based wait can replace this fixed delay."
                )?
            }
        }
    }
    Ok(fail)
}
