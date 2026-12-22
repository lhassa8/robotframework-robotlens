//! Read only explicit local Robot sources. Never follow XML paths, imports or links.
use crate::Result;
use std::{collections::BTreeMap, fs, io::Read, path::Path};

#[derive(Default)]
pub struct Index {
    sites: BTreeMap<(String, String), Vec<String>>,
    pub skipped: usize,
    visited: usize,
    remaining: usize,
}
fn normal(s: &str) -> String {
    s.chars()
        .filter(|c| !c.is_whitespace() && *c != '_')
        .flat_map(char::to_lowercase)
        .collect()
}
fn short(s: &str) -> &str {
    s.rsplit('.').next().unwrap_or(s)
}
fn linked(meta: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        meta.file_attributes() & 0x400 != 0
    }
    #[cfg(not(windows))]
    meta.is_symlink()
}
impl Index {
    pub fn empty(&self) -> bool {
        self.sites.is_empty()
    }
    pub fn load(dir: Option<&str>) -> Result<Self> {
        let mut idx = Self {
            remaining: 32 << 20,
            ..Default::default()
        };
        if let Some(path) = dir {
            let root = Path::new(path);
            let m = root.symlink_metadata()?;
            if !m.is_dir() || linked(&m) {
                return Err("--source requires a real directory".into());
            }
            idx.walk(root, root, 0)?;
        }
        Ok(idx)
    }
    fn walk(&mut self, root: &Path, path: &Path, depth: usize) -> Result<()> {
        if depth > 32 {
            return Err("source tree exceeds 32 levels".into());
        }
        for entry in fs::read_dir(path)? {
            self.visited += 1;
            if self.visited > 50000 {
                return Err("source tree exceeds 50000 entries".into());
            }
            let entry = entry?;
            let name = entry.file_name();
            let name = name.to_string_lossy();
            if name.starts_with('.') || matches!(&*name, "node_modules" | "target" | "venv") {
                continue;
            }
            let path = entry.path();
            let meta = path.symlink_metadata()?;
            if linked(&meta) {
                self.skipped += 1;
                continue;
            }
            if meta.is_dir() {
                self.walk(root, &path, depth + 1)?;
                continue;
            }
            if !meta.is_file()
                || !matches!(
                    path.extension().and_then(|s| s.to_str()),
                    Some("robot" | "resource")
                )
            {
                continue;
            }
            let mut bytes = Vec::new();
            fs::File::open(&path)?
                .take((2 << 20) + 1)
                .read_to_end(&mut bytes)?;
            self.remaining = self
                .remaining
                .checked_sub(bytes.len())
                .ok_or("source scan exceeds 32 MiB")?;
            if bytes.len() > 2 << 20 {
                self.skipped += 1;
                continue;
            }
            let Ok(text) = std::str::from_utf8(&bytes) else {
                self.skipped += 1;
                continue;
            };
            self.index(
                &path
                    .strip_prefix(root)?
                    .to_string_lossy()
                    .replace('\\', "/"),
                text,
            )?;
        }
        Ok(())
    }
    fn index(&mut self, path: &str, text: &str) -> Result<()> {
        let mut active = false;
        let mut parent = String::new();
        for (i, line) in text.trim_start_matches('\u{feff}').lines().enumerate() {
            let t = line.trim();
            if t.starts_with('*') {
                active = matches!(
                    normal(t.trim_matches('*')).as_str(),
                    "keyword" | "keywords" | "testcase" | "testcases" | "tasks" | "task"
                );
                parent.clear();
                continue;
            }
            if !active || t.is_empty() || t.starts_with(['#', '|']) {
                continue;
            }
            let cells = t.replace('\t', "  ");
            let mut cells = cells.split("  ").map(str::trim).filter(|s| !s.is_empty());
            let Some(first) = cells.next() else { continue };
            if !line.starts_with(char::is_whitespace) {
                parent = normal(first);
                continue;
            }
            let item = if first.starts_with(['$', '@', '&'])
                || first.eq_ignore_ascii_case("[teardown]")
                || first.eq_ignore_ascii_case("[setup]")
            {
                cells.next().unwrap_or("")
            } else {
                first
            };
            if parent.is_empty() || item.is_empty() || item.starts_with(['[', '#']) {
                continue;
            }
            self.remaining = self
                .remaining
                .checked_sub(path.len() + parent.len() + item.len() + 128)
                .ok_or("source index exceeds 32 MiB")?;
            self.sites
                .entry((parent.clone(), normal(short(item))))
                .or_default()
                .push(format!("{path}:{}", i + 1));
        }
        Ok(())
    }
    pub fn locate(&self, parent: &str, child: &str) -> Option<String> {
        let matches = self
            .sites
            .get(&(normal(short(parent)), normal(short(child))))?;
        (matches.len() == 1).then(|| matches[0].clone())
    }
}
