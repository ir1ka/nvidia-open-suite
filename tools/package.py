#!/usr/bin/python3
"""Source-bearing five-module DKMS package for a target distribution; no host registration."""
from email.utils import formatdate
import json,os,re,shutil,subprocess,tempfile
from pathlib import Path
from source import ROOT,BAR1,DRIVER,RELEASE,VERSION,META,digest,tree_files,require_supported,driver_registry,patch_set
NAME='nvidia-open-suite-dkms'
TARGET_PROVIDER='nvidia-kernel-open-dkms'
FIRMWARE_PACKAGE='firmware-nvidia-gsp'
DISTRIBUTIONS='packaging/distributions.json'

def distributions(root=None):
    root=ROOT if root is None else Path(root)
    data=json.loads((root/DISTRIBUTIONS).read_text())
    if data.get('schema_version')!=1:raise ValueError('Unsupported distribution schema')
    return data['distributions']

def host_distribution():
    """Map /etc/os-release to a package profile; ID wins over ID_LIKE."""
    fields={}
    for line in Path('/etc/os-release').read_text().splitlines():
        name,sep,value=line.partition('=')
        if sep:fields[name]=value.strip().strip('"')
    for name in (fields.get('ID'),*fields.get('ID_LIKE','').split()):
        if name in distributions():return name
    raise ValueError('Unsupported build distribution: '+str(fields.get('ID')))

def distribution(name=None):
    if name in (None,'auto'):name=host_distribution()
    if name not in distributions():raise ValueError('Unsupported target distribution: '+str(name))
    return name

def expand(pattern,driver):
    return pattern.replace('{major}',driver.split('.')[0]).replace('{driver}',driver)

def open_providers(driver=None,distro=None):
    driver=driver or DRIVER;distro=distro or host_distribution()
    return tuple(expand(p,driver) for p in distributions()[distro]['open_providers'])

def native_providers(driver=None,distro=None):
    driver=driver or DRIVER;distro=distro or host_distribution()
    return tuple(expand(p,driver) for p in distributions()[distro]['native_providers'])

def firmware_candidates(driver=None,distro=None):
    driver=driver or DRIVER;distro=distro or host_distribution()
    return tuple(expand(p,driver) for p in distributions()[distro]['firmware'])

def source_packages(driver=None,distro=None):
    driver=driver or DRIVER;distro=distro or host_distribution()
    return tuple(expand(p,driver) for p in distributions()[distro]['source_packages'])

def conflicts(driver=None,distro=None):
    # All these packages install the same NVIDIA module names; they cannot coexist.
    driver=driver or DRIVER;distro=distro or host_distribution()
    names=(*open_providers(driver,distro),*native_providers(driver,distro),
           'nvidia-kernel-dkms','nvidia-open-kernel-dkms','nvidia-kernel-open-dkms',
           'nvidia-dkms','nvidia-dkms-open','nvidia-bar1-p2p-dkms','nvidia-bar1-p2p-prebuilt')
    return tuple(dict.fromkeys(names))

def provided_packages(versions):
    return tuple(versions)

def validate_provides(versions,driver=None,distro=None):
    driver=driver or DRIVER;distro=distro or host_distribution()
    allowed=open_providers(driver,distro)
    for name,version in versions.items():
        if name not in allowed or not re.fullmatch(r'(?:[0-9]+:)?'+re.escape(driver)+r'(?:[-+~][A-Za-z0-9.+:~\-]+)?',version):
            raise ValueError('Expected '+' or '.join(allowed)+'=<full NVIDIA '+driver+' package version>')
    return dict(versions)

def provide_versions(arguments=(),installed=None,driver=None,distro=None):
    driver=driver or DRIVER;distro=distro or host_distribution()
    allowed=open_providers(driver,distro)
    versions={k:v for k,v in (installed or {}).items()if k in allowed}
    overrides={}
    for item in arguments:
        name,sep,version=item.partition('=')
        if not sep or name in overrides:raise ValueError('Use --provide-version PACKAGE=VERSION once')
        overrides[name]=version
    versions.update(overrides)
    return validate_provides(versions,driver,distro)

def query_installed(name):
    result=subprocess.run(['dpkg-query','-W','-f=${db:Status-Status}\t${Version}',name],capture_output=True,text=True)
    if result.returncode==0 and result.stdout.startswith('installed\t'):
        return result.stdout.split('\t',1)[1].strip()
    return None

def installed_version(name):
    value=query_installed(name)
    if value is None:raise ValueError('Installed '+name+' metadata unavailable; specify target --provide-version and --firmware-package explicitly')
    return value

def source_owner(path):
    """Package owning a source-tree file, e.g. nvidia-dkms-open or nvidia-kernel-open-dkms."""
    result=subprocess.run(['dpkg-query','-S',str(Path(path).resolve())],capture_output=True,text=True)
    if result.returncode!=0:return set()
    return {name.strip().split(':')[0].strip() for name in result.stdout.splitlines()[0].split(': ',1)[0].split(',')}

def provider_from_owner(owner,driver=None,distro=None):
    driver=driver or DRIVER;distro=distro or host_distribution()
    allowed=open_providers(driver,distro)
    if owner in allowed:return owner
    # Distribution source packages own the tree; the DKMS provider is separate.
    if owner=='nvidia-kernel-source-open':provider='nvidia-dkms-open'
    elif owner=='nvidia-kernel-source':provider='nvidia-dkms'
    else:
        match=re.fullmatch(r'nvidia-kernel-source-([0-9]+(?:-server)?)(-open)?',owner)
        provider=('nvidia-dkms-'+match[1]+(match[2]or''))if match else None
    return provider if provider in allowed else None

def installed_providers(driver=None,distro=None):
    found={}
    for name in open_providers(driver,distro):
        value=query_installed(name)
        if value:found[name]=value
    return found

def detect_provider(source=None,driver=None,distro=None):
    """Resolve the installed official open provider, preferring the source-tree owner."""
    driver=driver or DRIVER;distro=distro or host_distribution()
    owners=source_owner(Path(source)/'header-presence-tests.mk')if source else set()
    for owner in sorted(owners):
        provider=provider_from_owner(owner,driver,distro)
        if provider:
            value=query_installed(provider)
            if value:return {provider:value}
            raise ValueError('Detected open provider '+provider+' is not registered')
    found=installed_providers(driver,distro)
    if len(found)==1:return found
    if not found:raise ValueError('No installed open NVIDIA DKMS provider for '+driver+'; specify --provide-version PACKAGE=VERSION')
    raise ValueError('Multiple installed open NVIDIA DKMS providers; specify --provide-version PACKAGE=VERSION')

def installed_firmware(driver=None,distro=None):
    found={}
    for name in firmware_candidates(driver,distro):
        value=query_installed(name)
        if value and re.fullmatch(r'(?:[0-9]+:)?'+re.escape(driver)+r'(?:[-+~][A-Za-z0-9.+:~\-]+)?',value):found[name]=value
    return found

def target_metadata(arguments=(),firmware=None,detect=True,driver=None,distro=None,source=None):
    # Explicit target metadata takes precedence and never needs host packages.
    driver=driver or DRIVER;distro=distro or host_distribution()
    versions=provide_versions(arguments,driver=driver,distro=distro)
    if not versions:
        if not detect:raise ValueError('Cross-system builds require --provide-version PACKAGE=VERSION')
        versions=validate_provides(detect_provider(source,driver=driver,distro=distro),driver,distro)
    if firmware is None:
        if not detect:raise ValueError('Cross-system builds require --firmware-package PACKAGE=VERSION')
        found=installed_firmware(driver,distro)
        if len(found)!=1:raise ValueError('Specify --firmware-package PACKAGE=VERSION; installed candidates: '+repr(sorted(found)))
        name,value=next(iter(found.items()));firmware=name+'='+value
    firmware_dependency(firmware,driver,distro)
    return versions,firmware

def firmware_dependency(spec=None,driver=None,distro=None):
    """Exact independent target firmware metadata; never infer from DKMS."""
    driver=driver or DRIVER;distro=distro or host_distribution()
    if spec is None:raise ValueError('Specify --firmware-package PACKAGE=VERSION')
    name,sep,version=spec.partition('=')
    if not sep or not re.fullmatch(r'[a-z0-9][a-z0-9+.-]+',name):
        raise ValueError('Use --firmware-package PACKAGE=VERSION')
    if name not in firmware_candidates(driver,distro):
        raise ValueError('Firmware package must be one of: '+', '.join(firmware_candidates(driver,distro)))
    if not re.fullmatch(r'(?:[0-9]+:)?'+re.escape(driver)+r'(?:[-+~][A-Za-z0-9.+:~\-]+)?',version):
        raise ValueError('Firmware package version must match NVIDIA '+driver)
    return name+' (= '+version+')'

def export_toolkit(destination):
    ignored=shutil.ignore_patterns('.git','__pycache__','build','dist','diagnostics','*.pyc','release.json','history-map.json','check_release.py')
    # Keep the installed toolkit layout stable; source uses a nested component.
    def suite_ignored(path,names):
        result=ignored(path,names)
        if Path(path)==ROOT and 'components' in names:result.add('components')
        if Path(path)==ROOT/'tests' and 'hardware' in names:result.add('hardware')
        return result
    shutil.copytree(ROOT,destination/'nvidia-open-suite',ignore=suite_ignored)
    shutil.copytree(BAR1,destination/'nvidia-bar1-p2p',ignore=ignored)


def build(source,output,provides_versions=None,firmware_package=None,distro=None):
    """Build both packages with debhelper; dh_dkms owns DKMS maintscripts."""
    require_supported(DRIVER)
    distro=distribution(distro)
    meta=json.loads((source/'nvidia-suite-source.json').read_text())
    driver=meta['detected_install']['driver_version']
    require_supported(driver)
    spec=patch_set(driver)
    if meta.get('driver_registry_sha256')!=digest(ROOT/'supported-drivers.json'):raise ValueError('Prepared driver registry changed; prepare source again')
    if meta['suite_version']!=RELEASE or meta['suite_manifest_sha256']!=digest(ROOT/'manifest.json'):raise ValueError('Source suite manifest mismatch')
    if meta.get('patch_sets_sha256')!=digest(ROOT/'patch-sets.json'):raise ValueError('Prepared patch set changed; prepare source again')
    if tree_files(source)!=meta['prepared_files']:raise ValueError('Prepared source changed since validation')
    suite_version=RELEASE+'+nvidia.'+driver
    # Revision precedes the source hash, so source changes cannot downgrade APT.
    version='1:'+suite_version+'.pkg'+str(META['package_revision'])+'.local.'+meta['original_tree_sha256'][:12]+'.'+distro+'-'+str(META['package_revision'])
    versions,firmware_package=target_metadata(
        [name+"="+value for name,value in (provides_versions or {}).items()],firmware_package,driver=driver,distro=distro)
    firmware=firmware_dependency(firmware_package,driver,distro)
    epoch=int(driver_registry.profile(driver,root=ROOT)['source']['source_date_epoch'])
    changelog_date=formatdate(epoch,localtime=False)
    package_conflicts=conflicts(driver,distro)
    replaces=provided_packages(versions)
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='nvidia-suite-deb-')as tmp:
        root=Path(tmp)/'source';debian=root/'debian';debian.mkdir(parents=True)
        main=root/'payload/main';tools=root/'payload/tools'
        def copy(src,stage,name,mode=0o644):
            p=stage/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,p);p.chmod(mode)
        shutil.copytree(source,main/'usr/src'/('nvidia-open-suite-'+suite_version))
        export_toolkit(tools/'usr/share/nvidia-open-suite/toolkit')
        copy(ROOT/'bin/nvidia-open-suite',tools,'usr/sbin/nvidia-open-suite',0o755)
        for stage,name in ((main,NAME),(tools,'nvidia-open-suite-tools')):
            for f in ('README.md','README.zh-CN.md'):copy(ROOT/f,stage,'usr/share/doc/'+name+'/'+f)
            copy(ROOT/'vendor/cmpunlocker/LICENSE',stage,'usr/share/doc/'+name+'/cmpunlocker-LICENSE')
            copy(ROOT/'vendor/cmpunlocker/CREDITS.md',stage,'usr/share/doc/'+name+'/cmpunlocker-CREDITS.md')
            copy(ROOT/'LICENSE',stage,'usr/share/doc/'+name+'/suite-LICENSE')
            copy(source/'COPYING',stage,'usr/share/doc/'+name+'/copyright')
        if spec.get('cmp'):
            copy(ROOT/'packaging/modprobe.conf',main,'etc/modprobe.d/nvidia-open-suite.conf')
            from gen2_deployment import script as gen2_script
            hammer=main/'usr/lib/nvidia-open-suite/gen2-hammer';hammer.parent.mkdir(parents=True,exist_ok=True);hammer.write_text(gen2_script());hammer.chmod(0o755)
            copy(ROOT/'packaging/nvidia-open-suite-gen2.service',main,'usr/lib/systemd/system/nvidia-open-suite-gen2.service')
        else:
            copy(ROOT/'packaging/modprobe-nocmp.conf',main,'etc/modprobe.d/nvidia-open-suite.conf')
        feature='CMP/PCIe P2P'if spec.get('cmp')else'PCIe P2P'
        details=(' Includes default CMP/P2P options and the CMP Gen2 boot service.'
                 if spec.get('cmp')else' Includes default full-BAR1 and dynamic BAR1 PCIe P2P options.')
        control=f"""Source: nvidia-open-suite
Section: kernel
Priority: optional
Maintainer: IriKa Qiu <qiujie.jq@gmail.com>
Build-Depends: debhelper-compat (= 13), dh-sequence-dkms
Standards-Version: 4.7.0
Rules-Requires-Root: no
Homepage: https://github.com/ir1ka/nvidia-open-suite
Vcs-Git: https://github.com/ir1ka/nvidia-open-suite.git
Vcs-Browser: https://github.com/ir1ka/nvidia-open-suite

Package: {NAME}
Architecture: amd64
Depends: ${{misc:Depends}}, {firmware}, g++, bash, pciutils, coreutils, gawk | mawk
Provides: {', '.join(p+' (= '+versions[p]+')'for p in provided_packages(versions))}
Conflicts: {', '.join(package_conflicts)}
Replaces: {', '.join(replaces)}
Suggests: nvidia-open-suite-tools
Description: NVIDIA open {driver} {feature} DKMS source for {distro}
 Patched source for five NVIDIA kernel modules, built by standard DKMS.
 Kernel updates rebuild from installed source when matching headers are present.{details}
 No PF recovery, GRUB/IOMMU edits or passthrough configuration are included.

Package: nvidia-open-suite-tools
Architecture: all
Depends: ${{misc:Depends}}, python3, python3-yaml, git, kmod, make, gcc, g++, patch, dkms, debhelper, dh-sequence-dkms
Suggests: {NAME} (= {version})
Breaks: {NAME} (<< {version})
Replaces: {NAME} (<< {version})
Description: Optional preparation and test tools for NVIDIA Open Suite
 Source selection, patch preparation, Debian package building and tests.
 Can be installed on a build host without the NVIDIA driver package.
"""
        (debian/'control').write_text(control)
        from file_guard import text as ownership_guard
        for name,stage,allowed,modules in ((NAME,main,[NAME,*package_conflicts],['nvidia*']),('nvidia-open-suite-tools',tools,['nvidia-open-suite-tools'],[])):
            preinst=debian/(name+'.preinst');preinst.write_text('#!/bin/sh\nset -e\n'+ownership_guard(stage,allowed,modules,[(NAME,'lt',version)]if name=='nvidia-open-suite-tools'else[],['nvidia','nvidia-modeset','nvidia-drm','nvidia-uvm','nvidia-peermem']if name==NAME else[])+'#DEBHELPER#\n');preinst.chmod(0o755)
        shutil.copyfile(source/'dkms.conf',debian/(NAME+'.dkms'))
        (debian/'changelog').write_text(f"""nvidia-open-suite ({version}) unstable; urgency=medium

  * Build Suite {RELEASE} for NVIDIA open {driver} on {distro}.

 -- IriKa Qiu <qiujie.jq@gmail.com>  {changelog_date}
""")
        (debian/'rules').write_text("#!/usr/bin/make -f\n%:\n\tdh $@ --with dkms\n\noverride_dh_installsystemd:\n\tdh_installsystemd --no-start\n\noverride_dh_auto_configure:\noverride_dh_auto_build:\noverride_dh_auto_test:\noverride_dh_auto_install:\n\tcp -a payload/main/. debian/nvidia-open-suite-dkms/\n\tcp -a payload/tools/. debian/nvidia-open-suite-tools/\n")
        (debian/'rules').chmod(0o755)
        subprocess.run(['dpkg-buildpackage','-b','-us','-uc','-d'],cwd=root,check=True,
                       env=dict(os.environ,SOURCE_DATE_EPOCH=str(epoch)))
        for artifact in root.parent.glob('*.deb'):shutil.copy2(artifact,output/artifact.name)
        return output/(NAME+'_'+version.split(':',1)[-1]+'_amd64.deb')
