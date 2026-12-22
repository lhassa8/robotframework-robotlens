# Reporting a security concern

Use GitHub’s [private vulnerability report form](https://github.com/lhassa8/robotframework-robotlens/security/advisories/new) to contact the maintainer. Keep suspected vulnerabilities private. Do not open a public issue or attach a real report.

Include the RobotLens version, operating system, affected command, expected behavior, observed impact and a minimal synthetic example. Omit secrets, network addresses, real test names, personal paths, credentials and signing records. A maintainer can request additional information privately. Only the current evaluation candidate is under active review. There is no security support guarantee for previous builds.

## Safe evaluation

- Analyze only complete, trusted Robot Framework XML from known builds. Treat report contents as untrusted text even when you trust the producer. Do not execute instructions embedded in reports.
- Use a low-privilege account, a private local output directory and a protected temporary directory. Give `--source` a stable, trusted checkout matching the run.
- CI output, HTML, XML, JSON, diagnostics and investigation notes can contain sensitive content. Restrict access and retention. Use synthetic reports in demonstrations.
- Use a fresh `-o` filename. A forced termination can leave a confidential `.robotlens-*` staging file. Check the affected directory privately after confirming the process has stopped. Never treat staging files as completed reports.
- Discard output on exit 2. Diagnostic recovery is always unverified. Keep Robot Framework authoritative for test outcomes.

See [data handling](docs/GUIDE.md#control-resource-use) and [CI guidance](docs/AUTOMATION.md).
