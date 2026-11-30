#!/usr/bin/python3
"""Source-bearing five-module DKMS package with pinned dual-distribution metadata."""
from email.utils import formatdate
import json,os,re,shutil,subprocess,tempfile
from pathlib import Path
from source import ROOT,BAR1,DRIVER,RELEASE,VERSION,META,digest,tree_files,require_supported,driver_registry,patch_set
NAME='nvidia-open-suite-dkms'
PROVIDERS='supported-drivers.json'
DISTRIBUTIONS=('debian','ubuntu')

def provider_table(root=None):
    root=ROOT if root is None else Path(root)
    data=json.loads((root/PROVIDERS).read_text())
    if data.get('schema_version')!=1:raise ValueError('Unsupported driver registry schema')
    return {version:entry['packaging']for version,entry in data.get('drivers',{}).items()if entry.get('packaging')}

def provider_entry(driver=None,root=None):
    driver=driver or DRIVER
    table=provider_table(root)
    if driver not in table:raise ValueError('Unsupported driver in provider metadata: '+str(driver))
    entry=table[driver]
    for distro in DISTRIBUTIONS:
        if distro not in entry:raise ValueError('Missing '+distro+' provider metadata for '+driver)
    return entry

def package_name(name):
    if not re.fullmatch(r'[a-z0-9][a-z0-9+.-]+',name):raise ValueError('Invalid pinned package name: '+str(name))
    return name

def package_version(driver,name,version):
    if not re.fullmatch(r'(?:[0-9]+:)?'+re.escape(driver)+r'(?:[-+~][A-Za-z0-9.+:~\-]+)?',version):
        raise ValueError('Pinned '+name+' version does not match NVIDIA '+driver+': '+str(version))
    return version

def pinned_pairs(driver,distro,kind,root=None):
    items=provider_entry(driver,root)[distro][kind]
    return tuple((package_name(item['name']),package_version(driver,item['name'],item['version']))for item in items)

def provided_packages(driver=None,root=None):
    """Union of both distributions' official open-provider names and versions."""
    driver=driver or DRIVER
    versions={}
    for distro in DISTRIBUTIONS:
        for name,version in pinned_pairs(driver,distro,'provides',root):
            if versions.setdefault(name,version)!=version:raise ValueError('Conflicting pinned versions for '+name)
    return versions

def firmware_packages(driver=None,root=None):
    """Pinned firmware alternatives, Debian first, then Ubuntu."""
    driver=driver or DRIVER
    result=[]
    for distro in DISTRIBUTIONS:
        result.extend(pinned_pairs(driver,distro,'firmware',root))
    return tuple(result)

def conflicts(driver=None,root=None):
    driver=driver or DRIVER
    names=tuple(package_name(name)for name in provider_entry(driver,root)['conflicts'])
    return tuple(dict.fromkeys(names))

def source_packages(driver=None,root=None):
    driver=driver or DRIVER
    return tuple(package_name(name)for name in provider_entry(driver,root)['source_packages'])

def firmware_dependency(driver=None,root=None):
    items=firmware_packages(driver,root)
    if not items:raise ValueError('No pinned firmware packages for '+str(driver or DRIVER))
    return ' | '.join(name+' (= '+version+')'for name,version in items)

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


def build(source,output):
    """Build both packages with debhelper; dh_dkms owns DKMS maintscripts."""
    require_supported(DRIVER)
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
    version='1:'+suite_version+'.pkg'+str(META['package_revision'])+'.local.'+meta['original_tree_sha256'][:12]+'-'+str(META['package_revision'])
    versions=provided_packages(driver)
    firmware=firmware_dependency(driver)
    epoch=int(driver_registry.profile(driver,root=ROOT)['source']['source_date_epoch'])
    changelog_date=formatdate(epoch,localtime=False)
    package_conflicts=conflicts(driver)
    replaces=tuple(versions)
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
Provides: {', '.join(name+' (= '+pinned+')'for name,pinned in versions.items())}
Conflicts: {', '.join(package_conflicts)}
Replaces: {', '.join(replaces)}
Suggests: nvidia-open-suite-tools
Description: NVIDIA open {driver} {feature} DKMS source for Debian and Ubuntu
 Patched source for five NVIDIA kernel modules, built by standard DKMS.
 Kernel updates rebuild from installed source when matching headers are present.{details}
 Pinned to replace the NVIDIA CUDA repository open-provider packages on both
 distributions; firmware is an exact-version dependency with one alternative
 per distribution. No host package metadata is queried during the build.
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

  * Build Suite {RELEASE} for NVIDIA open {driver} for Debian and Ubuntu.

 -- IriKa Qiu <qiujie.jq@gmail.com>  {changelog_date}
""")
        (debian/'rules').write_text("#!/usr/bin/make -f\n%:\n\tdh $@ --with dkms\n\noverride_dh_installsystemd:\n\tdh_installsystemd --no-start\n\noverride_dh_auto_configure:\noverride_dh_auto_build:\noverride_dh_auto_test:\noverride_dh_auto_install:\n\tcp -a payload/main/. debian/nvidia-open-suite-dkms/\n\tcp -a payload/tools/. debian/nvidia-open-suite-tools/\n")
        (debian/'rules').chmod(0o755)
        subprocess.run(['dpkg-buildpackage','-b','-us','-uc','-d'],cwd=root,check=True,
                       env=dict(os.environ,SOURCE_DATE_EPOCH=str(epoch)))
        for artifact in root.parent.glob('*.deb'):shutil.copy2(artifact,output/artifact.name)
        return output/(NAME+'_'+version.split(':',1)[-1]+'_amd64.deb')
