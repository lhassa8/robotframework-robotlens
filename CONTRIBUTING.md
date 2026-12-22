# Help improve RobotLens

RobotLens is licensed under the [MIT License](LICENSE). Coordinate proposed changes with the maintainer. Submit only material you have the right to contribute under MIT and preserve third-party notices. Keep evaluation data and credentials private.

## The most useful feedback

Tell us what you needed to decide, which RobotLens finding you followed and whether the original Robot log confirmed it. A false lead or a case where Robot’s own tools were faster is especially useful. For security concerns follow [private reporting](SECURITY.md).

## Reproduce a problem safely

1. Record `robotlens --version`, the Robot Framework version, OS, architecture and shell. On Windows include the filesystem and long-path policy if known.
2. Reduce the case to made-up tests. Keep the relevant status changes, keyword nesting and fixture phase. A test name can be as sensitive as its failure message.
3. Give the exact command with placeholder paths, exit code, expected result and observed result. Keep real reports, screenshots, credentials and logs private.
4. Identify whether you tested a source build or an extracted bundle. Include its SHA-256 if available.

## Development

Use a separate branch and checkout. Start with [development setup](DEVELOPMENT.md), [repository guidance](AGENTS.md) and [the machine contract](CONTRACT.md). Add a regression test that fails before the fix. Preserve defaults and exit codes. Update docs and packaging when commands or assets change. Record the tests run and any skips. A proposed change must never publish packages or change visibility.
