"""Single source of NVIDIA driver release and packaging metadata."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROVIDERS = 'supported-drivers.json'


def registry(root=None):
    root = ROOT if root is None else Path(root)
    data = json.loads((root / PROVIDERS).read_text())
    if data.get('schema_version') != 1 or not data.get('drivers'):
        raise ValueError('Unsupported NVIDIA driver registry schema or empty supported list')
    return data


def packaging_defaults(root=ROOT):
    """Packaging names shared by every supported driver branch."""
    defaults = registry(root).get('packaging_defaults')
    if not isinstance(defaults, dict):
        raise ValueError('Missing packaging_defaults in supported-drivers.json')
    for key in ('conflicts', 'source_packages'):
        if not isinstance(defaults.get(key), list):
            raise ValueError('Missing packaging_defaults.' + key)
    return defaults


def profile(version=None, root=None):
    data = registry(root)
    entries = data['drivers']
    if version is None:
        defaults = [v for v, p in entries.items() if p.get('default', False)]
        if len(defaults) != 1:
            raise ValueError('Exactly one supported driver must be the default')
        version = defaults[0]
    if version not in entries:
        raise ValueError(
            'Unsupported NVIDIA open version ' + str(version) +
            '; supported: ' + ', '.join(sorted(entries))
        )
    item = entries[version]
    if item.get('status') != 'supported' or not isinstance(item.get('source'), dict):
        raise ValueError('Supported-driver profile mismatch: ' + version)
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)+', version):
        raise ValueError('Invalid NVIDIA version')
    source = dict(item['source'], driver_version=version)
    # Derive the official URL from the version key so it cannot drift from it.
    source['url'] = (
        'https://codeload.github.com/NVIDIA/open-gpu-kernel-modules/tar.gz/refs/tags/'
        + version
    )
    return dict(item, driver_version=version, source=source)
