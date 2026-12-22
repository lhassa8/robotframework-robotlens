# Beta release notes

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
