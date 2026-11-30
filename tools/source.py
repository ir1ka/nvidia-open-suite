#!/usr/bin/python3
"""Prepare patched NVIDIA DKMS sources from pinned release archives."""
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import driver_registry

ROOT = TOOLS.parent
REPO = ROOT.parent
BAR1 = ROOT / 'components/nvidia-bar1-p2p'
if not BAR1.is_dir():
    BAR1 = REPO / 'nvidia-bar1-p2p'

META = json.loads((ROOT / 'manifest.json').read_text())
DRIVER = driver_registry.profile(root=ROOT)['driver_version']
RELEASE = META['suite_version']
VERSION = RELEASE + '+nvidia.' + DRIVER

_spec = importlib.util.spec_from_file_location('bar1_source', BAR1 / 'tools/source_copy.py')
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

# The component owns patch-set parsing and path resolution.
PATCH_SETS = base.PATCH_SETS
patch_sets = base.patch_sets
patch_set = base.patch_set
patch_path = base.patch_path

DKMS_ROOT = Path('/var/lib/dkms')
LIVE_VERSION = Path('/sys/module/nvidia/version')
SOURCE_ROOT = Path('/usr/src')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require_supported(version):
    """Fail closed before download, preparation, or packaging."""
    entry = driver_registry.profile(version, root=ROOT)
    patch_set(version, root=ROOT)
    return entry


def tool(name):
    for path in (shutil.which(name), '/usr/sbin/' + name, '/sbin/' + name):
        if path and os.access(path, os.X_OK):
            return path
    raise ValueError('Required tool missing: ' + name)


def dkms_records(text):
    records = []
    for line in text.splitlines():
        match = re.fullmatch(
            r'([^/,]+)/([^,:]+),\s*([^,]+),\s*([^:]+):\s*(\w+)(?:\s+\(.*\))?',
            line.strip(),
        )
        if match:
            records.append(dict(
                module=match[1], version=match[2], kernel=match[3],
                arch=match[4].strip(), state=match[5],
            ))
            continue
        match = re.fullmatch(r'([^/,]+)/([^,:]+):\s*(added|broken.*)', line.strip())
        if match:
            records.append(dict(module=match[1], version=match[2], kernel=None, arch=None, state=match[3]))
        elif line.strip():
            raise ValueError('Unrecognized DKMS state: ' + line)
    return records


def detect(kernel=None):
    kernel = kernel or platform.release()
    if not re.fullmatch(r'[0-9][A-Za-z0-9.+_~-]*', kernel):
        raise ValueError('Invalid kernel ABI')

    def field(name):
        return subprocess.check_output(
            [tool('modinfo'), '-k', kernel, '-F', name, 'nvidia'], text=True
        ).strip()

    version = field('version')
    license_text = field('license')
    filename = field('filename')
    require_supported(version)
    if 'GPL' not in license_text:
        raise ValueError('Original driver must be NVIDIA open, not proprietary')
    if '/updates/dkms/' not in filename:
        raise ValueError('Original NVIDIA module must resolve to a DKMS installation: ' + filename)
    if LIVE_VERSION.exists() and LIVE_VERSION.read_text().strip() != version:
        raise ValueError('Loaded/on-disk NVIDIA versions differ; resolve before takeover')

    records = dkms_records(subprocess.check_output([tool('dkms'), 'status'], text=True))
    providers = []
    for record in records:
        if not record['module'].startswith('nvidia'):
            continue
        if record['kernel'] != kernel or record['state'] != 'installed':
            continue
        source = DKMS_ROOT / record['module'] / record['version'] / 'source'
        if not (source / 'dkms.conf').is_file():
            continue
        if not re.search(
            r'BUILT_MODULE_NAME\[[0-9]+\]\s*=\s*[\x27\x22]?nvidia[\x27\x22]?(?:\s|$)',
            (source / 'dkms.conf').read_text(), re.M,
        ):
            continue
        providers.append(dict(record, source=str(source.resolve())))

    if len(providers) != 1:
        raise ValueError(
            'Expected exactly one installed NVIDIA DKMS provider for ' + kernel +
            '; found ' + str(len(providers))
        )
    if providers[0]['arch'] != 'x86_64':
        raise ValueError('This delivery supports x86_64 NVIDIA open only')
    return dict(
        driver_version=version,
        kernel=kernel,
        module_file=filename,
        provider=providers[0],
        nvidia_records=[r for r in records if r['module'].startswith('nvidia')],
    )


def build_plan(driver_version=None, kernel=None, require_installed=False):
    """An explicit supported version permits packaging without host DKMS/GPU."""
    if driver_version is not None:
        require_supported(driver_version)
    if driver_version is not None and not require_installed:
        if kernel is not None:
            raise ValueError('--kernel inspects installed DKMS; omit it for explicit-version prepare')
        return dict(
            driver_version=driver_version,
            mode='explicit-version',
            provider={'source': str(SOURCE_ROOT / ('nvidia-' + driver_version))},
            nvidia_records=[],
        )
    plan = detect(kernel)
    plan['mode'] = 'installed-driver'
    return plan


def fetch_original(archive, work, driver=None):
    driver = driver or DRIVER
    require_supported(driver)
    vendor = driver_registry.profile(driver, root=ROOT)['source']
    if archive is None:
        archive = work / 'nvidia-official-source.tar.gz'
        partial = work / 'nvidia-official-source.download'
        print('Downloading official NVIDIA source: ' + vendor['url'], flush=True)
        with urllib.request.urlopen(vendor['url'], timeout=60) as response, partial.open('xb') as out:
            shutil.copyfileobj(response, out)
        partial.rename(archive)
    target = work / 'official'
    target.mkdir()
    with tarfile.open(archive) as tar:
        tar.extractall(target, filter='data')
    original = target / ('open-gpu-kernel-modules-' + driver)
    if base.source_version(original) != driver:
        raise ValueError('Archive source version does not match the supported driver version')
    return original


def acquire(plan, work, source=None, archive=None):
    # Never implicitly reuse installed or retained driver trees. The pinned
    # release archive is the reproducible default, including Suite rebuilds.
    driver = plan.get('driver_version', DRIVER)
    if source is None:
        return (
            fetch_original(archive, work, driver),
            'official-archive' if archive is not None else 'official-download',
        )
    if archive is not None:
        raise ValueError('Use either --source or --archive, not both')
    original = source.resolve()
    if any((original / name).exists() for name in ('nvidia-suite-source.json', 'full-bar1-source.json')):
        raise ValueError('Explicit source is already patched; supply original source or use the official download')
    if base.source_version(original) != driver:
        raise ValueError('Source/driver version mismatch')
    return original, 'explicit-local-source'


def finalize(stage, driver=None):
    driver = driver or DRIVER
    version = RELEASE + '+nvidia.' + driver
    if not (stage / 'COPYING').exists():
        shutil.copyfile(ROOT / 'licenses/NVIDIA-COPYING', stage / 'COPYING')
    for name in ('dkms.conf', 'suite-build.sh', 'check-modules.sh'):
        text = (ROOT / 'packaging' / name).read_text()
        text = text.replace('@DKMS_VERSION@', version)
        text = text.replace('@DRIVER_VERSION@', driver)
        text = text.replace('@SUITE_VERSION@', RELEASE)
        (stage / name).write_text(text)
    (stage / 'suite-build.sh').chmod(0o755)
    (stage / 'check-modules.sh').chmod(0o755)
    return dict(
        driver_registry_sha256=digest(ROOT / 'supported-drivers.json'),
        suite_version=RELEASE,
        suite_manifest_sha256=digest(ROOT / 'manifest.json'),
        patch_sets_sha256=digest(ROOT / PATCH_SETS),
        cmpunlocker_commit=META['commit'],
    )


def prepare(plan, work, source=None, archive=None):
    driver = plan['driver_version']
    require_supported(driver)
    spec = patch_set(driver)

    chain = []
    for item in spec.get('patches', []):
        path = patch_path(item)
        if digest(path) != item['sha256']:
            raise ValueError('Suite input hash mismatch: ' + item['path'])
        chain.append(path)

    checks = {
        'nvidia_copying_sha256': ROOT / 'licenses/NVIDIA-COPYING',
        'suite_build_sha256': ROOT / 'packaging/suite-build.sh',
        'dkms_conf_sha256': ROOT / 'packaging/dkms.conf',
        'check_modules_sha256': ROOT / 'packaging/check-modules.sh',
        'modprobe_nocmp_sha256': ROOT / 'packaging/modprobe-nocmp.conf',
    }
    for key, path in checks.items():
        if digest(path) != META[key]:
            raise ValueError('Suite input hash mismatch: ' + key)
    if spec.get('cmp') and digest(ROOT / 'patches/cmpunlocker-prepare-only.patch') != META['cmp_prepare_only_sha256']:
        raise ValueError('Suite input hash mismatch: cmp_prepare_only_sha256')

    original, origin = acquire(plan, work, source, archive)
    import cmp_prepare
    hook = (lambda stage: cmp_prepare.prepare(stage, root=ROOT)) if spec.get('cmp') else None
    path = base.prepare_local(
        original,
        work / 'patched-source',
        patch_paths=chain,
        finalize=lambda stage: finalize(stage, driver),
        metadata_name='nvidia-suite-source.json',
        prepare_hook=hook,
        checks=[BAR1 / 'tests' / name for name in spec.get('checks', [])],
    )
    meta = json.loads((path / 'nvidia-suite-source.json').read_text())
    if base.source_version(path) != driver:
        raise ValueError('Copied source version changed during preparation')
    meta.update(
        source_origin=origin,
        detected_install=plan,
        cmp_patch_state='upstream-build-script' if spec.get('cmp') else 'not-applicable',
    )
    (path / 'nvidia-suite-source.json').write_text(json.dumps(meta, indent=2) + '\n')
    if spec.get('cmp'):
        base.run([sys.executable, ROOT / 'tests/check_cmp.py', '--source', path])
    return path
