# Build and test

Install Rust 1.88.0 with rustup. Run in a clean checkout. The standalone Rust executable supports explicit report commands. Auto-discovery, demo and listener integration come from the Python package.

```sh
cargo +1.88.0 fmt --check
cargo +1.88.0 clippy --locked --all-targets -- -D warnings
cargo +1.88.0 test --locked
cargo +1.88.0 test --release --locked
cargo +1.88.0 build --release --locked
python3 tests/distribution.py target/release/robotlens
python3 tests/docs.py target/release/robotlens
```

Use Python 3.12 for development. On Windows use `py -3.12` and append `.exe` to the binary path. For the broader suite install Robot Framework 7.5.1, jsonschema 4.26.0 and hypothesis 6.131.9 in a dedicated test environment. Run tests/compatibility.py, tests/contract.py, tests/investigation.py, tests/profile.py, tests/advice.py and tests/properties.py with the same binary argument. Rendering tests use Node and jsdom 26. Run scripts/check_versions.py with the binary to compare all fourteen supported test fixtures. Keep data synthetic.

The companion release builder validates exact engine hashes. It accepts only the reviewed platform executables. Use a local Cargo build directly for development. Signing keys and distribution credentials never belong in this checkout.
