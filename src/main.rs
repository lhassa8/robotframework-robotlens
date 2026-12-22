mod advice;
mod analysis;
mod diagnostic;
mod history;
mod parallel;
mod profile;
mod report;
mod rows;
mod source;
mod trace;
use report::{Counts, Limits, Result, SuitePath, Test};
use serde_json::json;
use std::{
    collections::BTreeMap,
    env,
    fs::File,
    io::{self, BufReader, Write},
};

const HELP: &str = concat!(
    "RobotLens ",
    env!("CARGO_PKG_VERSION"),
    " — read Robot Framework XML (schemas 2–5)

  robotlens advise [OLDER ...] CURRENT [--source DIR] [--json | --html]
  robotlens diagnose FILE [--json]   (unverified evidence, always exits 1 or 2)
  robotlens profile [BEFORE] CURRENT [--json] [--fail-on-failure]
  robotlens analyze [BEFORE] CURRENT [--source DIR] [--exact] [--json | --html] [--fail-on-failure]
  robotlens summary FILE... [--json] [--fail-on-failure]
  robotlens failures FILE... [--json] [--fail-on-failure]
  robotlens export FILE... [--fail-on-failure]
  robotlens html FILE... [--fail-on-failure] > report.html
  robotlens history OLD.xml ... NEW.xml [--json | --html] [--fail-on-flaky]
  robotlens flaky OLD.xml ... NEW.xml [--json] [--fail-on-flaky]
  robotlens compare BEFORE AFTER [--fail-on-failure]

Advise compares up to 30 prior runs, oldest first. Source lookup is opt-in.
Profile ranks keyword self time and compares calls and averages.
Analyze groups failures by message and keyword path. --exact keeps request IDs.
History takes at least two runs in chronological order. Flaky candidates
have two or more PASS/FAIL changes, ignoring skips and missing tests.
Use --jobs N (1 to 64) for parallel input files, except compare, profile, advise, diagnose and analyze. Default 1.
Optional per-input limits: --max-bytes N, --max-tests N, --max-suites N,
--max-depth N (1 to 512, default 512), --max-field-bytes N (raw attribute
or direct element text), --max-event-bytes N (parser read), --max-spool-bytes N
(pending records). --max-output-bytes N caps the whole report. Limits exit 2.
Use --strict to require complete Robot statistics, identities and diagnostics.
Use --min-executed N to require at least N passing or failing tests per input.
Use --memory-only to disable temporary storage for pending records.
Use -o PATH or --output PATH to create a new UTF-8 file. Existing files are protected.
Use - once for stdin. JSON output is one object per line. Compare lists
changed, added and removed tests by suite path and name. Exit 2 means
discard all output. Framework ERROR or FATAL diagnostics also exit 2. With --fail-on-failure, exit 1 means failed tests
(in the final input for advise, profile, analyze, compare, history and flaky)."
);

#[derive(Default)]
struct Observers<'a> {
    trace: Option<&'a mut trace::Collector>,
    timing: Option<&'a mut profile::Profile>,
    diagnostic: Option<&'a mut diagnostic::Diagnostic>,
}

fn scan(
    path: &str,
    limits: Limits,
    collect: bool,
    emit: impl FnMut(&SuitePath, &Test) -> Result<()>,
) -> Result<Counts> {
    scan_with_trace(path, limits, collect, Observers::default(), emit)
}
fn scan_with_trace(
    path: &str,
    limits: Limits,
    collect: bool,
    trace: Observers,
    mut emit: impl FnMut(&SuitePath, &Test) -> Result<()>,
) -> Result<Counts> {
    if path == "-" {
        return report::read_traced(io::stdin().lock(), limits, collect, trace, &mut emit);
    }
    let file = File::open(path)?;
    if let Some(max) = limits.bytes {
        let meta = file.metadata()?;
        if meta.is_file() && meta.len() > max {
            return Err("input exceeds --max-bytes".into());
        }
    }
    report::read_traced(
        BufReader::with_capacity(65536, file),
        limits,
        collect,
        trace,
        &mut emit,
    )
}

// Match the original JSON key order without allocating a Value tree per test.
#[derive(serde::Serialize)]
struct Export<'a> {
    elapsed_seconds: Option<f64>,
    file: &'a str,
    id: &'a str,
    message: &'a str,
    name: &'a str,
    status: &'a str,
    suite: &'a SuitePath,
}

type Index = BTreeMap<(SuitePath, String), String>;

fn index(path: &str, limits: Limits) -> Result<(Index, Counts)> {
    let mut map = Index::new();
    let counts = scan(path, limits, true, |suite, t| {
        let key = (suite.clone(), t.name.clone());
        if map.insert(key, t.status.clone()).is_some() {
            return Err(format!("ambiguous duplicate test name {:?}", t.name).into());
        }
        Ok(())
    })
    .map_err(|e| format!("{path:?} {e}"))?;
    Ok((map, counts))
}

fn compare(out: &mut impl Write, paths: &[String], limits: Limits) -> Result<bool> {
    let (mut old, _) = index(&paths[0], limits)?;
    let (new, counts) = index(&paths[1], limits)?;
    for (key, status) in new {
        let before = old.remove(&key);
        if before.as_ref() != Some(&status) {
            writeln!(
                out,
                "{}",
                json!({"suite":key.0,"name":key.1,"before":before,"after":status})
            )?;
        }
    }
    for ((suite, name), status) in old {
        writeln!(
            out,
            "{}",
            json!({"suite":suite,"name":name,"before":status,"after":null})
        )?;
    }
    Ok(counts.fail > 0)
}

struct ReportWriter<'a> {
    sink: &'a mut dyn Write,
    remaining: usize,
}

impl Write for ReportWriter<'_> {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        if data.len() > self.remaining {
            return Err(io::Error::other("report exceeds --max-output-bytes"));
        }
        let written = self.sink.write(data)?;
        self.remaining -= written;
        Ok(written)
    }
    fn flush(&mut self) -> io::Result<()> {
        self.sink.flush()
    }
}

fn run() -> Result<u8> {
    let mut args = env::args_os()
        .skip(1)
        .map(|a| {
            a.into_string()
                .map_err(|_| "arguments must be UTF-8".into())
        })
        .collect::<Result<Vec<_>>>()?
        .into_iter();
    let cmd = args.next().unwrap_or_default();
    match cmd.as_str() {
        "" | "-h" | "--help" => {
            writeln!(io::stdout().lock(), "{HELP}")?;
            return Ok(0);
        }
        "--version" => {
            writeln!(
                io::stdout().lock(),
                "robotlens {}",
                env!("CARGO_PKG_VERSION")
            )?;
            return Ok(0);
        }
        "advise" | "diagnose" | "profile" | "analyze" | "summary" | "failures" | "export"
        | "html" | "compare" | "history" | "flaky" => {}
        _ => return Err(format!("unknown command {cmd:?}, see --help").into()),
    }
    let historical = matches!(cmd.as_str(), "history" | "flaky");
    let mut source = None;
    let mut dashboard = false;
    let mut exact = false;
    let mut check_flaky = false;
    let mut output = None;
    let mut max_output = None;
    let mut paths = Vec::new();
    let mut json_output = false;
    let mut check = false;
    let mut flags = true;
    let mut jobs = 1usize;
    let mut limits = Limits::default();
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--source" if flags && matches!(cmd.as_str(), "advise" | "analyze") => {
                if source.is_some() {
                    return Err("duplicate --source".into());
                }
                source = Some(
                    args.next()
                        .filter(|p| !p.is_empty() && !p.starts_with('-'))
                        .ok_or("--source requires a directory")?,
                );
            }
            "--exact" if flags && cmd == "analyze" => exact = true,
            "--strict" if flags => limits.strict = true,
            "--memory-only" if flags => limits.memory_only = true,
            "--" if flags => flags = false,
            "-o" | "--output" if flags => {
                if output.is_some() {
                    return Err("only one output file is allowed".into());
                }
                output = Some(
                    args.next()
                        .filter(|path| !path.is_empty() && !path.starts_with('-'))
                        .ok_or("--output requires a path, use ./-name for a leading dash")?,
                );
            }
            "--max-bytes" | "--max-tests" | "--max-suites" | "--max-depth"
            | "--max-output-bytes" | "--max-field-bytes" | "--max-event-bytes"
            | "--max-spool-bytes" | "--min-executed"
                if flags =>
            {
                let n = args
                    .next()
                    .and_then(|s| s.parse::<usize>().ok())
                    .filter(|n| *n > 0)
                    .ok_or_else(|| format!("{arg} requires a positive integer"))?;
                let repeat = match arg.as_str() {
                    "--min-executed" => limits.minimum.replace(n as u64).is_some(),
                    "--max-bytes" => limits.bytes.replace(n as u64).is_some(),
                    "--max-output-bytes" => max_output.replace(n).is_some(),
                    "--max-event-bytes" => limits.event.replace(n as u64).is_some(),
                    "--max-field-bytes" => limits.field.replace(n).is_some(),
                    "--max-spool-bytes" => limits.spool.replace(n).is_some(),
                    "--max-tests" => limits.tests.replace(n).is_some(),
                    "--max-suites" => limits.suites.replace(n).is_some(),
                    _ if n > 512 => return Err("--max-depth cannot exceed 512".into()),
                    _ => limits.depth.replace(n).is_some(),
                };
                if repeat {
                    return Err(format!("duplicate flag {arg}").into());
                }
            }
            "--jobs" if flags => {
                jobs = args.next().ok_or("--jobs requires a number")?.parse()?;
                if !(1..=64).contains(&jobs)
                    || matches!(
                        cmd.as_str(),
                        "advise" | "diagnose" | "analyze" | "profile" | "compare"
                    )
                {
                    return Err(
                        "--jobs accepts 1 to 64 for commands other than advise, diagnose, compare, profile or analyze".into(),
                    );
                }
            }
            "--fail-on-flaky" if flags && historical => check_flaky = true,
            "--html" if flags && matches!(cmd.as_str(), "history" | "analyze" | "advise") => {
                dashboard = true
            }
            "--json" if flags && cmd != "html" => json_output = true,
            "--fail-on-failure" if flags => check = true,
            "-" if paths.iter().any(|p| p == "-") => {
                return Err("stdin can be used only once".into())
            }
            s if flags && s.starts_with('-') && s != "-" => {
                return Err(format!("unknown flag {s:?}").into())
            }
            _ => paths.push(arg),
        }
    }
    if cmd == "analyze" && source.is_some() && json_output {
        return Err("use advise --json for source findings".into());
    }
    if cmd == "diagnose" && (check || limits.minimum.is_some() || limits.spool.is_some()) {
        return Err("diagnose cannot assert outcomes or spool tests".into());
    }
    if dashboard && json_output {
        return Err("choose either --html or --json".into());
    }
    if historical && paths.len() < 2 {
        return Err("supply at least two runs, oldest first".into());
    }
    if (cmd == "diagnose" && paths.len() != 1)
        || (cmd == "advise" && paths.len() > 31)
        || paths.is_empty()
        || (matches!(cmd.as_str(), "profile" | "analyze") && paths.len() > 2)
        || (cmd == "compare" && paths.len() != 2)
    {
        return Err("wrong number of input files, see --help".into());
    }
    let write_report = |sink: &mut dyn Write| -> Result<u8> {
        let mut out = io::BufWriter::new(ReportWriter {
            sink,
            remaining: max_output.unwrap_or(usize::MAX),
        });
        let failed;
        if cmd == "diagnose" {
            diagnostic::run(&paths[0], limits, &mut out, json_output)?;
            out.flush()?;
            return Ok(1);
        } else if cmd == "advise" {
            failed = advice::run(
                &paths,
                limits,
                &mut out,
                json_output,
                dashboard,
                source.as_deref(),
            )?;
        } else if cmd == "profile" {
            failed = profile::run(&paths, limits, &mut out, json_output)?
        } else if cmd == "analyze" {
            failed = analysis::run(
                &paths,
                limits,
                &mut out,
                dashboard,
                json_output,
                exact,
                source.as_deref(),
            )?;
        } else if historical {
            let (latest_failed, candidates) = history::run(
                &paths,
                jobs,
                limits,
                &mut out,
                cmd == "flaky",
                dashboard,
                json_output,
            )?;
            out.flush()?;
            return Ok(u8::from(
                (check && latest_failed) || (check_flaky && candidates),
            ));
        } else if cmd == "compare" {
            failed = compare(&mut out, &paths, limits)?;
        } else {
            if cmd == "html" {
                out.write_all(include_bytes!("shell.html"))?;
                out.write_all(include_bytes!("header.html"))?;
            }
            failed = parallel::ordered(&paths, jobs, &mut out, |path, out| {
                let counts = scan(path, limits, cmd != "summary", |suite, t| {
                    if cmd == "summary" || (cmd == "failures" && t.status != "FAIL") {
                        return Ok(());
                    }
                    if cmd == "html" {
                        // Keep all input inert, including literal HTML end tags in failure text.
                        let row = json!([t.status, suite, t.name, t.id, t.elapsed, t.message]);
                        writeln!(out, "{}", row.to_string().replace('<', "\\u003c"))?;
                    } else if json_output || cmd == "export" {
                        serde_json::to_writer(
                            &mut *out,
                            &Export {
                                elapsed_seconds: t.elapsed,
                                file: path,
                                id: &t.id,
                                message: &t.message,
                                name: &t.name,
                                status: &t.status,
                                suite,
                            },
                        )?;
                        out.write_all(b"\n")?;
                    } else {
                        writeln!(
                            out,
                            "{path:?}  {:?}  {:?} / {:?}\n  {:?}",
                            t.id, suite, t.name, t.message
                        )?;
                    }
                    Ok(())
                })
                .map_err(|e| format!("{path:?} {e}"))?;
                if cmd == "html" {
                    let end = json!({"file":path, "count":counts.total()});
                    writeln!(out, "{}", end.to_string().replace('<', "\\u003c"))?;
                }
                if cmd == "summary" {
                    if json_output {
                        writeln!(
                            out,
                            "{}",
                            json!({"file":path, "total":counts.total(),
                            "pass":counts.pass, "fail":counts.fail, "skip":counts.skip})
                        )?;
                    } else {
                        writeln!(
                            out,
                            "{path:?}  {} tests   {} passed   {} failed   {} skipped",
                            counts.total(),
                            counts.pass,
                            counts.fail,
                            counts.skip
                        )?;
                    }
                }
                Ok(counts.fail > 0)
            })?;
            if cmd == "html" {
                out.write_all(include_bytes!("footer.html"))?;
            }
        }
        out.flush()?;
        Ok(u8::from(check && failed))
    };
    if let Some(path) = output {
        let dest = std::path::Path::new(&path);
        #[cfg(windows)]
        let resolved = windows_output(dest).map_err(|e| format!("cannot stage {path:?} {e}"))?;
        #[cfg(windows)]
        let dest = resolved.as_path();
        if dest.symlink_metadata().is_ok() {
            return Err(format!("cannot create {path:?} destination exists").into());
        }
        let dir = dest
            .parent()
            .filter(|p| !p.as_os_str().is_empty())
            .unwrap_or(std::path::Path::new("."));
        let mut staged = tempfile::Builder::new()
            .prefix(".robotlens-")
            .tempfile_in(dir)
            .map_err(|e| format!("cannot stage {path:?} {e}"))?;
        let status = write_report(staged.as_file_mut())?;
        staged.as_file().sync_all()?;
        staged
            .persist_noclobber(dest)
            .map_err(|e| format!("cannot create {path:?} {}", e.error))?;
        Ok(status)
    } else {
        write_report(&mut io::stdout().lock())
    }
}

// tempfile passes both paths straight to Win32 during persist_noclobber.
// Resolve the existing directory only (the output must not exist). Windows
// canonicalize returns an extended path and also handles UNC shares.
#[cfg(windows)]
fn windows_output(path: &std::path::Path) -> std::io::Result<std::path::PathBuf> {
    use std::io::{Error, ErrorKind};
    use std::os::windows::ffi::OsStrExt;
    let full = std::path::absolute(path)?;
    let invalid = || Error::new(ErrorKind::InvalidInput, "invalid output filename");
    let parent = full.parent().ok_or_else(invalid)?;
    // Leave ordinary short paths alone. Allow space for the sibling
    // separator, .robotlens- prefix and tempfile's six random characters.
    if full.as_os_str().encode_wide().count() < 260
        && parent.as_os_str().encode_wide().count() + 18 < 260
    {
        return Ok(path.to_owned());
    }
    let leaf = path.file_name().ok_or_else(invalid)?;
    if full.file_name() != Some(leaf)
        || !path
            .as_os_str()
            .to_string_lossy()
            .ends_with(leaf.to_string_lossy().as_ref())
        || leaf.to_string_lossy().ends_with([' ', '.'])
        || leaf.to_string_lossy().contains(':')
    {
        return Err(invalid());
    }
    Ok(parent.canonicalize()?.join(leaf))
}

fn main() -> std::process::ExitCode {
    match run() {
        Ok(code) => code.into(),
        Err(e) => {
            let _ = writeln!(
                io::stderr().lock(),
                "robotlens: {e}. Discard any partial output."
            );
            2.into()
        }
    }
}
