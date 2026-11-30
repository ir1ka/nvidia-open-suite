#!/usr/bin/python3
"""Internal read-only source-copy and patch preparation helpers for Suite."""
import importlib.util,hashlib,json,re,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
suite=ROOT.parents[1] if (ROOT.parents[1]/'supported-drivers.json').is_file() else ROOT.parent/'nvidia-open-suite'
spec=importlib.util.spec_from_file_location('component_driver_registry',suite/'tools/driver_registry.py')
registry=importlib.util.module_from_spec(spec);spec.loader.exec_module(registry)
VENDOR=registry.profile()['source']
IGNORES=shutil.ignore_patterns('.git','_out','build','__pycache__','*.o','*.ko','*.ko.*','*.o_binary','*.mod','*.mod.c','.*.cmd','Module.symvers','modules.order','*.rej','*.orig','*.key','*.pem','*.p12','*.pfx')

def run(args,**kwargs):
    return subprocess.run([str(x)for x in args],check=True,**kwargs)

def manifest(source):
    return {str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(source.rglob('*'))if p.is_file()and p.name not in ('full-bar1-source.json','nvidia-suite-source.json')}

def source_version(source):
    try:text=(source/'version.mk').read_text()
    except FileNotFoundError as error:raise ValueError('Cannot identify NVIDIA source version: missing version.mk; source layout may not match') from error
    match=re.search(r'^NVIDIA_VERSION\s*=\s*([0-9.]+)\s*$',text,re.M)
    if not match:raise ValueError('Missing NVIDIA_VERSION in full open source')
    return match.group(1)

def patch_set(version):
    path=suite/'patch-sets.json'
    sets=json.loads(path.read_text()).get('sets',{})if path.is_file()else{}
    if version not in sets:raise ValueError('Unvalidated NVIDIA version: '+version)
    return sets[version]

def patch_path(item):
    return (ROOT if item.get('root')=='component'else suite)/item['path']

def prepare_local(source,destination,patch_paths=None,finalize=None,metadata_name="nvidia-suite-source.json",prepare_hook=None,checks=None):
    source=source.resolve();destination=destination.resolve()
    version=source_version(source)
    try:vendor=registry.profile(version)['source']
    except ValueError as error:raise ValueError('Unvalidated NVIDIA version: '+version) from error
    selected=patch_set(version)
    if checks is None:checks=[ROOT/'tests'/name for name in selected.get('bar1_checks',[])]
    if any((source/name).exists()for name in ('full-bar1-source.json','nvidia-suite-source.json')):raise ValueError('Already patched source: use the Suite package builder or supply original source')
    if destination.exists()or source==destination or source in destination.parents:raise ValueError('Use a new destination outside the source tree')
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.installed-bar1-',dir=destination.parent)as tmp:
        stage=Path(tmp)/'source'
        # No external links may be followed into the build/source package.
        def ignore(directory,names):
            skipped=set(IGNORES(directory,names))
            for name in set(names)-skipped:
                if (Path(directory)/name).is_symlink():raise ValueError('Source symlink requires review: '+str(Path(directory)/name))
            return skipped
        shutil.copytree(source,stage,ignore=ignore)
        baseline=manifest(stage)
        for path in stage.rglob('*'):
            if path.is_file():path.chmod(path.stat().st_mode|0o200)
        preparation=prepare_hook(stage)if prepare_hook is not None else {}
        chain=list(patch_paths)if patch_paths is not None else [patch_path(selected['bar1_patch'])]
        for item in chain:
            try:
                run(['patch','--no-backup-if-mismatch','--dry-run','--batch','--fuzz=0','--forward','-p1','-i',item],cwd=stage)
                run(['patch','--no-backup-if-mismatch','--batch','--fuzz=0','--forward','-p1','-i',item],cwd=stage)
            except subprocess.CalledProcessError as error:
                raise ValueError('Patch '+str(item)+' failed: source may not match, may conflict with existing patches, or may contain precompiled RM binaries instead of the required source. See patch output above.') from error
        for test in checks:
            run([sys.executable,test,'--source',stage])
        extra=finalize(stage)if finalize is not None else {}
        meta=dict(vendor,origin='installed-source',original_source=str(source),patch_set=version,
                  original_files=baseline,original_tree_sha256=hashlib.sha256(json.dumps(baseline,sort_keys=True).encode()).hexdigest(),
                  patch_sha256=hashlib.sha256(chain[0].read_bytes()).hexdigest()if chain else None,prepared_files=manifest(stage))
        meta.update(preparation)
        meta.update(extra)
        if patch_paths is not None:meta['patch_chain']=[{'name':str(p), 'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}for p in chain]
        (stage/metadata_name).write_text(json.dumps(meta,indent=2)+'\n')
        # Detect changes to copied inputs during preparation; never edit originals.
        for name,digest in baseline.items():
            if not (source/name).is_file()or hashlib.sha256((source/name).read_bytes()).hexdigest()!=digest:
                raise ValueError('Original source changed during preparation: '+name)
        shutil.move(stage,destination)
    return destination
