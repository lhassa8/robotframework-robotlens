// A bounded pipe per input keeps slow early files from buffering later files in RAM.
use crate::report::Result;
use std::{
    io::{self, Write},
    sync::mpsc::{sync_channel, SyncSender},
    thread,
};

struct Pipe(SyncSender<Vec<u8>>);

impl Write for Pipe {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        let n = data.len().min(65536);
        self.0
            .send(data[..n].to_vec())
            .map_err(|_| io::Error::from(io::ErrorKind::BrokenPipe))?;
        Ok(n)
    }
    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

pub fn ordered(
    paths: &[String],
    jobs: usize,
    out: &mut dyn Write,
    process: impl Fn(&str, &mut dyn Write) -> Result<bool> + Sync,
) -> Result<bool> {
    let mut failed = false;
    for batch in paths.chunks(jobs) {
        if batch.len() == 1 {
            failed |= process(&batch[0], out)?;
            continue;
        }
        thread::scope(|scope| -> Result<()> {
            let mut workers = Vec::new();
            for path in batch {
                let (tx, rx) = sync_channel(2);
                let process = &process;
                let handle = thread::Builder::new().spawn_scoped(scope, move || {
                    let mut sink = io::BufWriter::with_capacity(65536, Pipe(tx));
                    let result = process(path, &mut sink).map_err(|e| e.to_string())?;
                    sink.flush().map_err(|e| e.to_string())?;
                    Ok::<bool, String>(result)
                })?;
                workers.push((rx, handle));
            }
            for (rx, handle) in workers {
                for block in rx {
                    out.write_all(&block)?;
                }
                failed |= handle.join().map_err(|_| "worker panicked")??;
            }
            Ok(())
        })?;
    }
    Ok(failed)
}
