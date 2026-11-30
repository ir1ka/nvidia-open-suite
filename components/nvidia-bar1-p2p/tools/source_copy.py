#!/usr/bin/python3
"""Read-only source copy and ordered patch preparation for Suite."""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
suite = (
    ROOT.parents[1]
    if (ROOT.parents[1] / 'supported-drivers.json').is_file()
    else ROOT.parent / 'nvidia-open-suite'
)
PATCH_SETS = 'patch-sets.json'

_spec = importlib.util.spec_from_file_location(
    'component_driver_registry', suite / 'tools/driver_registry.py'
)
registry = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(registry)

VENDOR = registry.profile()['source']
IGNORES = shutil.ignore_patterns(
    '.git', '_out', 'build', '__pycache__', '*.o', '*.ko', '*.ko.*',
    '*.o_binary', '*.mod', '*.mod.c', '.*.cmd', 'Module.symvers',
    'modules.order', '*.rej', '*.orig', '*.key', '*.pem', '*.p12', '*.pfx',
)


def run(args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_version(source):
    try:
        text = (source / 'version.mk').read_text()
    except FileNotFoundError as error:
        raise ValueError(
            'Cannot identify NVIDIA source version: missing version.mk; '
            'source layout may not match'
        ) from error
    match = re.search(r'^NVIDIA_VERSION\s*=\s*([0-9.]+)\s*$', text, re.M)
    if not match:
        raise ValueError('Missing NVIDIA_VERSION in full open source')
    return match.group(1)


def patch_sets(root=None):
    """Per-driver ordered patch sets; listing a driver alone is not enough."""
    root = suite if root is None else Path(root)
    path = root / PATCH_SETS
    if not path.is_file():
        return {}
    data = json.loads(path.read_text())
    if data.get('schema_version') != 1:
        raise ValueError('Unsupported patch-set schema')
    return data.get('sets', {})


def patch_set(version, root=None):
    sets = patch_sets(root)
    if version not in sets:
        raise ValueError('Supported-driver profile mismatch: ' + str(version))
    return sets[version]


def patch_path(item):
    return (ROOT if item.get('root') == 'component' else suite) / item['path']


def source_identity(source, chain):
    """Cheap build identity: source version plus the ordered patch contents.

    The upstream source itself is trusted; its full file tree is deliberately
    not hashed or compared.
    """
    hasher = hashlib.sha256()
    hasher.update((source / 'version.mk').read_bytes())
    for path in chain:
        hasher.update(b'\0')
        hasher.update(Path(path).read_bytes())
    return hasher.hexdigest()


def prepare_local(source, destination, patch_paths=None, finalize=None,
                  metadata_name='nvidia-suite-source.json',
                  prepare_hook=None, checks=None):
    source = source.resolve()
    destination = destination.resolve()
    version = source_version(source)
    try:
        vendor = registry.profile(version)['source']
    except ValueError as error:
        raise ValueError('Unvalidated NVIDIA version: ' + version) from error

    selected = patch_set(version)
    if checks is None:
        checks = [ROOT / 'tests' / name for name in selected.get('bar1_checks', [])]
    if any((source / name).exists() for name in ('full-bar1-source.json', 'nvidia-suite-source.json')):
        raise ValueError('Already patched source: use the Suite package builder or supply original source')
    if destination.exists() or source == destination or source in destination.parents:
        raise ValueError('Use a new destination outside the source tree')

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.installed-bar1-', dir=destination.parent) as tmp:
        stage = Path(tmp) / 'source'

        # No external links may be followed into the build/source package.
        def ignore(directory, names):
            skipped = set(IGNORES(directory, names))
            for name in set(names) - skipped:
                if (Path(directory) / name).is_symlink():
                    raise ValueError('Source symlink requires review: ' + str(Path(directory) / name))
            return skipped

        shutil.copytree(source, stage, ignore=ignore)
        for path in stage.rglob('*'):
            if path.is_file():
                path.chmod(path.stat().st_mode | 0o200)

        preparation = prepare_hook(stage) if prepare_hook is not None else {}
        chain = list(patch_paths) if patch_paths is not None else [patch_path(selected['bar1_patch'])]
        for item in chain:
            try:
                run(['patch', '--no-backup-if-mismatch', '--dry-run', '--batch',
                     '--fuzz=0', '--forward', '-p1', '-i', item], cwd=stage)
                run(['patch', '--no-backup-if-mismatch', '--batch',
                     '--fuzz=0', '--forward', '-p1', '-i', item], cwd=stage)
            except subprocess.CalledProcessError as error:
                raise ValueError(
                    'Patch ' + str(item) + ' failed: source may not match, may conflict '
                    'with existing patches, or may contain precompiled RM binaries instead '
                    'of the required source. See patch output above.'
                ) from error

        for test in checks:
            run([sys.executable, test, '--source', stage])

        extra = finalize(stage) if finalize is not None else {}
        meta = dict(
            vendor,
            origin='installed-source',
            original_source=str(source),
            patch_set=version,
            source_identity=source_identity(source, chain),
            patch_chain=[{'name': str(path), 'sha256': digest(path)} for path in chain],
        )
        meta.update(preparation)
        meta.update(extra)
        (stage / metadata_name).write_text(json.dumps(meta, indent=2) + '\n')
        shutil.move(stage, destination)

    return destination
