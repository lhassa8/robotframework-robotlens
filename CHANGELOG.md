# Beta release notes

## 1.0.0rc7 · Beta 2

- Start with [review](docs/REVIEW.md) to see which tests were blocked by suite setup, which failures appeared after a change and which passing steps grew slower. Compare polling across builds with repeated `--baseline` arguments.
- Use [swarm](docs/SWARM.md) to investigate iterations of one completed RFSwarm run. Check missing evidence first, then compare a failing path with passing examples. Agent differences can suggest where to investigate. They cannot prove a cause.
- The package reuses the RC6 engines. The Windows executable remains unsigned. Generated reports may contain sensitive names and paths. The listener and demo retain the original view.

## 1.0.0rc6.post3

Redirected Windows output now reports usable file URLs for extended drive paths and standard UNC shares containing Unicode. Unusual device names that cannot be represented safely use escaped path text. File access and all three native engines are unchanged.

## 1.0.0rc6.post2

The Python companion uses extended Windows paths for long XML inputs and dashboard destinations. Listener warnings now suggest a shorter output directory without exposing report contents. Robot Framework can independently hit Windows path limits while writing its own files. The kit includes verification and first-time Python setup instructions. The native executables remain unchanged.

## 1.0.0rc6.post1

The pip package includes the 1.0.0-rc.6 engine. This revision updates the package description and installation guidance. The executable and Python runtime code are unchanged from RC6.

- Group failures by shared messages and keyword paths, compare outcomes and inspect repeated waits.
- Generate a local dashboard from existing Robot Framework output.xml, or opt in to a listener.
- Export structured evidence for CI and agents. Check Robot’s log before treating a lead as a cause.

Use trusted UTF-8 Robot XML schemas 2–5. Keep reports and temporary files private. See [installation limits](INSTALL.md) and [security guidance](SECURITY.md).
