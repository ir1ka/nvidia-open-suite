#!/usr/bin/python3
"""Pinned combined patch preparation; original DKMS source is read-only."""
import hashlib,importlib.util,sys,json,os,platform,re,shutil,subprocess,tarfile,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parent
BAR1=ROOT/'components/nvidia-bar1-p2p'
if not BAR1.is_dir():BAR1=REPO/'nvidia-bar1-p2p'
sys.path.insert(0,str(ROOT/'tools'))
import driver_registry
META=json.loads((ROOT/'manifest.json').read_text());DRIVER=driver_registry.profile(root=ROOT)['driver_version'];RELEASE=META['suite_version'];VERSION=RELEASE+'+nvidia.'+DRIVER
PATCH_SETS='patch-sets.json'
spec=importlib.util.spec_from_file_location('bar1_source',BAR1/'tools/source_copy.py')
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
DKMS_ROOT=Path('/var/lib/dkms')
LIVE_VERSION=Path('/sys/module/nvidia/version')
SOURCE_ROOT=Path('/usr/src')

def patch_sets(root=None):
    """Per-driver ordered patch sets; listing a driver alone is not enough."""
    root=ROOT if root is None else Path(root)
    path=root/PATCH_SETS
    if not path.is_file():return {}
    data=json.loads(path.read_text())
    if data.get('schema_version')!=1:raise ValueError('Unsupported patch-set schema')
    return data.get('sets',{})

def patch_set(version,root=None):
    sets=patch_sets(root)
    if version not in sets:raise ValueError('Supported-driver profile mismatch: '+str(version))
    return sets[version]

def patch_path(item):
    base=BAR1 if item.get('root')=='component' else ROOT
    return base/item['path']

def require_supported(version):
    """Fail closed before download, preparation, or Debian packaging."""
    entry=driver_registry.profile(version,root=ROOT)
    patch_set(version,root=ROOT)
    return entry

def tool(name):
    for path in (shutil.which(name),'/usr/sbin/'+name,'/sbin/'+name):
        if path and os.access(path,os.X_OK):return path
    raise ValueError('Required tool missing: '+name)

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def tree_files(path):return base.manifest(path)

def dkms_records(text):
    records=[]
    for line in text.splitlines():
        m=re.fullmatch(r'([^/,]+)/([^,:]+),\s*([^,]+),\s*([^:]+):\s*(\w+)(?:\s+\(.*\))?',line.strip())
        if m:records.append(dict(module=m[1],version=m[2],kernel=m[3],arch=m[4].strip(),state=m[5]))
        else:
            m=re.fullmatch(r'([^/,]+)/([^,:]+):\s*(added|broken.*)',line.strip())
            if m:records.append(dict(module=m[1],version=m[2],kernel=None,arch=None,state=m[3]))
            elif line.strip():raise ValueError('Unrecognized DKMS state: '+line)
    return records

def detect(kernel=None):
    kernel=kernel or platform.release()
    if not re.fullmatch(r'[0-9][A-Za-z0-9.+_~-]*',kernel):raise ValueError('Invalid kernel ABI')
    def field(name):return subprocess.check_output([tool('modinfo'),'-k',kernel,'-F',name,'nvidia'],text=True).strip()
    version=field('version');license=field('license');filename=field('filename')
    require_supported(version)
    if 'GPL'not in license:raise ValueError('Original driver must be NVIDIA open, not proprietary')
    if '/updates/dkms/'not in filename:raise ValueError('Original NVIDIA module must resolve to a DKMS installation: '+filename)
    live=LIVE_VERSION
    if live.exists()and live.read_text().strip()!=version:raise ValueError('Loaded/on-disk NVIDIA versions differ; resolve before takeover')
    records=dkms_records(subprocess.check_output([tool('dkms'),'status'],text=True))
    providers=[]
    for r in records:
        if not r['module'].startswith('nvidia')or r['kernel']!=kernel or r['state']!='installed':continue
        source=DKMS_ROOT/r['module']/r['version']/'source'
        if not(source/'dkms.conf').is_file():continue
        if not re.search(r'BUILT_MODULE_NAME\[[0-9]+\]\s*=\s*[\x27\x22]?nvidia[\x27\x22]?(?:\s|$)',(source/'dkms.conf').read_text(),re.M):continue
        providers.append(dict(r,source=str(source.resolve())))
    if len(providers)!=1:raise ValueError('Expected exactly one installed NVIDIA DKMS provider for '+kernel+'; found '+str(len(providers)))
    if providers[0]['arch']!='x86_64':raise ValueError('This delivery supports x86_64 NVIDIA open only')
    return dict(driver_version=version,kernel=kernel,module_file=filename,provider=providers[0],nvidia_records=[r for r in records if r['module'].startswith('nvidia')])

def build_plan(driver_version=None,kernel=None,require_installed=False):
    """An explicit supported version permits packaging without host DKMS/GPU."""
    if driver_version is not None:require_supported(driver_version)
    if driver_version is not None and not require_installed:
        if kernel is not None:raise ValueError('--kernel inspects installed DKMS; omit it for explicit-version prepare')
        return dict(driver_version=driver_version,mode='explicit-version',
                    provider={'source':str(SOURCE_ROOT/('nvidia-'+driver_version))},nvidia_records=[])
    plan=detect(kernel)
    plan['mode']='installed-driver'
    return plan

def fetch_original(archive,work,driver=None):
    driver=driver or DRIVER
    require_supported(driver)
    v=driver_registry.profile(driver,root=ROOT)['source']
    if archive is None:
        archive=work/'nvidia-official-source.tar.gz';partial=work/'nvidia-official-source.download'
        print('Downloading official NVIDIA source: '+v['url'],flush=True)
        with urllib.request.urlopen(v['url'],timeout=60)as response,partial.open('xb')as out:shutil.copyfileobj(response,out)
        partial.rename(archive)
    target=work/'official';target.mkdir()
    with tarfile.open(archive)as tar:tar.extractall(target,filter='data')
    original=target/('open-gpu-kernel-modules-'+driver)
    if base.source_version(original)!=driver:raise ValueError('Archive source version does not match the supported driver version')
    return original

def acquire(plan,work,source=None,archive=None):
    # Never implicitly reuse installed or retained driver trees. The pinned
    # release archive is the reproducible default, including Suite rebuilds.
    driver=plan.get('driver_version',DRIVER)
    if source is None:
        return fetch_original(archive,work,driver),'official-archive' if archive is not None else 'official-download'
    if archive is not None:
        raise ValueError('Use either --source or --archive, not both')
    original=source.resolve()
    if any((original/name).exists()for name in ('nvidia-suite-source.json','full-bar1-source.json')):
        raise ValueError('Explicit source is already patched; supply original source or use the official download')
    if base.source_version(original)!=driver:raise ValueError('Source/driver version mismatch')
    return original,'explicit-local-source'

def finalize(stage,driver=None):
    driver=driver or DRIVER
    version=RELEASE+'+nvidia.'+driver
    if not(stage/'COPYING').exists():shutil.copyfile(ROOT/'licenses/NVIDIA-COPYING',stage/'COPYING')
    for name in ('dkms.conf','suite-build.sh','check-modules.sh'):
        text=(ROOT/'packaging'/name).read_text().replace('@DKMS_VERSION@',version).replace('@DRIVER_VERSION@',driver).replace('@SUITE_VERSION@',RELEASE)
        (stage/name).write_text(text)
    (stage/'suite-build.sh').chmod(0o755)
    (stage/'check-modules.sh').chmod(0o755)
    return dict(driver_registry_sha256=digest(ROOT/'supported-drivers.json'),suite_version=RELEASE,
                suite_manifest_sha256=digest(ROOT/'manifest.json'),patch_sets_sha256=digest(ROOT/PATCH_SETS),
                cmpunlocker_commit=META['commit'])

def prepare(plan,work,source=None,archive=None):
    driver=plan['driver_version']
    require_supported(driver)
    spec=patch_set(driver)
    chain=[]
    for item in spec.get('patches',[]):
        path=patch_path(item)
        if digest(path)!=item['sha256']:raise ValueError('Suite input hash mismatch: '+item['path'])
        chain.append(path)
    checks={'nvidia_copying_sha256':ROOT/'licenses/NVIDIA-COPYING','suite_build_sha256':ROOT/'packaging/suite-build.sh',
            'dkms_conf_sha256':ROOT/'packaging/dkms.conf','check_modules_sha256':ROOT/'packaging/check-modules.sh',
            'modprobe_nocmp_sha256':ROOT/'packaging/modprobe-nocmp.conf','distributions_sha256':ROOT/'packaging/distributions.json'}
    for key,path in checks.items():
        if digest(path)!=META[key]:raise ValueError('Suite input hash mismatch: '+key)
    if spec.get('cmp') and digest(ROOT/'patches/cmpunlocker-prepare-only.patch')!=META['cmp_prepare_only_sha256']:
        raise ValueError('Suite input hash mismatch: cmp_prepare_only_sha256')
    original,origin=acquire(plan,work,source,archive)
    import cmp_prepare
    hook=(lambda stage:cmp_prepare.prepare(stage,root=ROOT))if spec.get('cmp')else None
    path=base.prepare_local(original,work/'patched-source',patch_paths=chain,finalize=lambda stage:finalize(stage,driver),
        metadata_name='nvidia-suite-source.json',prepare_hook=hook,
        checks=[BAR1/'tests'/name for name in spec.get('checks',[])])
    meta=json.loads((path/'nvidia-suite-source.json').read_text())
    if base.source_version(path)!=driver:raise ValueError('Copied source version changed during preparation')
    meta.update(source_origin=origin,detected_install=plan,
                cmp_patch_state='upstream-build-script'if spec.get('cmp')else'not-applicable',patch_set=driver)
    (path/'nvidia-suite-source.json').write_text(json.dumps(meta,indent=2)+'\n')
    if spec.get('cmp'):base.run([sys.executable,ROOT/'tests/check_cmp.py','--source',path])
    return path
