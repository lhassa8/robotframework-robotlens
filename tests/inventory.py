"""Reject changes to the reviewed Cargo inventory before building."""
import json
from pathlib import Path
import tomllib

root = Path(__file__).resolve().parents[1]
project = tomllib.loads((root/'Cargo.toml').read_text())['package']
if project.get("license") != "MIT" or project.get("publish") is not False:
    raise SystemExit("Verify the MIT declaration and private Cargo publishing policy")
if not (root/'LICENSE').read_text().startswith("MIT License"):
    raise SystemExit("Missing MIT license text")
packages = tomllib.loads((root/'Cargo.lock').read_text())['package']
inventory = json.loads((root/'DEPENDENCIES.json').read_text())


def matches(packages, inventory):
    local = [p['name'] for p in packages if 'source' not in p]
    registry = [p for p in packages if 'source' in p]
    return (local == ['robotlens'] and len(registry) == len(inventory) and all(
        p['name'] == item['name'] and p['version'] == item['version']
        and p['checksum'] == item['sha256'] and not item['yanked']
        and p['source'] == item['source'] == 'registry+https://github.com/rust-lang/crates.io-index'
        and p.get('dependencies', []) == item['dependencies']
        for p, item in zip(registry, inventory, strict=True)))


if not matches(packages, inventory):
    raise SystemExit('Cargo.lock differs from the reviewed registry inventory')
for change in [dict(sha256='0'*64), dict(source='git'), dict(yanked=True),
               dict(version='0.0.0'), dict(dependencies=['unexpected'])]:
    if matches(packages, [dict(inventory[0], **change), *inventory[1:]]):
        raise SystemExit('Inventory drift was missed')
if matches([*packages, {'name':'unreviewed'}], inventory) or matches(packages, inventory[:-1]):
    raise SystemExit('Package count drift was missed')
print(len(inventory), 'registry dependencies match the reviewed inventory')
