//! Delay output until trailing statistics and framework diagnostics validate.
//! Only the current test is materialized when replaying the private spool.
use crate::report::{Result, Test};
use std::fs::File;
use std::io::{BufReader, BufWriter, Read, Seek, Write};

enum Storage {
    Memory(Vec<u8>),
    Disk(BufWriter<File>),
}

fn private_file() -> std::io::Result<File> {
    let file = tempfile::tempfile()?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::{MetadataExt, PermissionsExt};
        // Anonymous files can inherit a permissive umask. Verify that
        // unlinking succeeded even on the named-file fallback path.
        file.set_permissions(std::fs::Permissions::from_mode(0o600))?;
        let info = file.metadata()?;
        if info.nlink() != 0 || info.mode() & 0o077 != 0 {
            return Err(std::io::Error::other("pending file is not private"));
        }
    }
    Ok(file)
}

pub struct Rows {
    storage: Storage,
    memory_limit: usize,
    count: usize,
    remaining: usize,
}

impl Rows {
    pub fn new(memory_only: bool, cap: Option<usize>) -> Self {
        let limit = if memory_only { usize::MAX } else { 1 << 20 };
        Self {
            storage: Storage::Memory(Vec::new()),
            memory_limit: limit,
            count: 0,
            remaining: cap.unwrap_or(usize::MAX),
        }
    }

    // Private, process-local format. Lengths precede strings so line breaks,
    // embedded delimiters and arbitrary Unicode require no quoting.
    pub fn push(&mut self, suite: usize, test: &Test) -> Result<()> {
        // Suite index, elapsed seconds, four lengths and four UTF-8 fields.
        let fields = [&test.id, &test.name, &test.status, &test.message];
        let overhead = 5 * size_of::<usize>() + size_of::<f64>();
        let before = self.remaining;
        self.remaining = fields.iter().try_fold(
            self.remaining
                .checked_sub(overhead)
                .ok_or("records exceed --max-spool-bytes")?,
            |left, s| {
                left.checked_sub(s.len())
                    .ok_or("records exceed --max-spool-bytes")
            },
        )?;
        self.encode(suite, test, fields, before - self.remaining)
            .map_err(|e| {
                format!(
                "cannot buffer pending records ({e}), check temporary storage or use --memory-only"
            )
            })?;
        self.count += 1;
        Ok(())
    }

    fn encode(
        &mut self,
        suite: usize,
        test: &Test,
        fields: [&String; 4],
        size: usize,
    ) -> std::io::Result<()> {
        if let Storage::Memory(bytes) = &self.storage {
            if bytes.len().saturating_add(size) > self.memory_limit {
                let mut file = private_file()?;
                file.write_all(bytes)?;
                self.storage = Storage::Disk(BufWriter::with_capacity(65536, file));
            }
        }
        let w: &mut dyn Write = match &mut self.storage {
            Storage::Memory(buf) => buf,
            Storage::Disk(writer) => writer,
        };
        w.write_all(&suite.to_le_bytes())?;
        // The XML reader accepts only finite, non-negative elapsed values.
        w.write_all(&test.elapsed.unwrap_or(-1.0).to_le_bytes())?;
        for field in fields {
            w.write_all(&field.len().to_le_bytes())?;
            w.write_all(field.as_bytes())?;
        }
        Ok(())
    }

    pub fn replay(self, mut emit: impl FnMut(usize, &mut Test) -> Result<()>) -> Result<()> {
        if self.count == 0 {
            return Ok(());
        }
        let source: Box<dyn Read> = match self.storage {
            Storage::Memory(buf) => Box::new(std::io::Cursor::new(buf)),
            Storage::Disk(writer) => {
                let mut file = writer.into_inner().map_err(|e| format!("cannot flush pending records ({e}), check temporary storage or use --memory-only"))?;
                file.rewind()?;
                Box::new(file)
            }
        };
        let mut reader = BufReader::with_capacity(65536, source);
        let mut test = Test::default();
        let mut bytes = Vec::new();
        for _ in 0..self.count {
            let mut number = [0; size_of::<usize>()];
            reader.read_exact(&mut number)?;
            let suite = usize::from_le_bytes(number);
            let mut seconds = [0; 8];
            reader.read_exact(&mut seconds)?;
            let elapsed = f64::from_le_bytes(seconds);
            test.elapsed = (elapsed >= 0.0).then_some(elapsed);
            for field in [
                &mut test.id,
                &mut test.name,
                &mut test.status,
                &mut test.message,
            ] {
                reader.read_exact(&mut number)?;
                bytes.resize(usize::from_le_bytes(number), 0);
                reader.read_exact(&mut bytes)?;
                field.clear();
                field.push_str(std::str::from_utf8(&bytes)?);
            }
            emit(suite, &mut test)?;
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rollover_and_replay() {
        for memory in [true, false] {
            let mut rows = Rows::new(memory, None);
            let input = Test {
                id: "id".into(),
                name: "é".into(),
                status: "PASS".into(),
                elapsed: Some(0.0),
                message: "\n🎵".repeat(230000),
            };
            rows.push(10, &input).unwrap();
            rows.push(11, &Test::default()).unwrap();
            assert_eq!(matches!(rows.storage, Storage::Disk(_)), !memory);
            let mut seen = Vec::new();
            rows.replay(|idx, t| {
                seen.push(idx);
                if idx == 10 {
                    assert_eq!(t.message, input.message);
                    assert_eq!(t.elapsed, Some(0.0));
                    assert_eq!(t.name, input.name);
                } else {
                    assert!(t.message.is_empty());
                    assert_eq!(t.elapsed, None);
                }
                Ok(())
            })
            .unwrap();
            assert_eq!(seen, [10, 11]);
        }
    }
}
