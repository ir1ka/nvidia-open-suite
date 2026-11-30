#!/usr/bin/env python3
"""Read-only delivery checks for the split debhelper packages."""
import io,re,subprocess,sys,tarfile
from pathlib import Path

def archive(path,flag):
    return tarfile.open(fileobj=io.BytesIO(subprocess.check_output(['dpkg-deb',flag,str(path)])))

main,tools=map(Path,sys.argv[1:3])
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from source import RELEASE,patch_set
import package

control=subprocess.check_output(['dpkg-deb','-f',str(main)],text=True)
driver=re.search(r'^Description: NVIDIA open ([0-9]+\.[0-9.]+)',control,re.M)[1]
assert re.search(r'DKMS source for Debian and Ubuntu$',control,re.M)
cmp=patch_set(driver).get('cmp',False)

with archive(main,'--ctrl-tarfile')as t:
    post=t.extractfile('./postinst').read().decode();pre=t.extractfile('./prerm').read().decode()
    assert 'Automatically added by dh_dkms/'in post and 'common.postinst'in post
    assert 'Automatically added by dh_dkms/'in pre and 'dkms remove'in pre
    if cmp:assert 'nvidia-open-suite-gen2.service'in post
    assert 'deb-systemd-invoke start'not in post
    preinst=t.extractfile('./preinst').read().decode();assert 'project payload ownership guard'in preinst
    assert '--force'not in post and 'nvidia-open-suite refresh'not in post
    assert '/etc/modprobe.d/nvidia-open-suite.conf'in t.extractfile('./conffiles').read().decode()
with archive(main,'--fsys-tarfile')as t:
    files=[m.name for m in t if m.isfile()]
    allowed=('./usr/src/','./usr/share/doc/','./etc/modprobe.d/','./usr/lib/nvidia-open-suite/','./usr/lib/systemd/system/')
    assert all(p.startswith(allowed)for p in files)
    assert not any('/toolkit/'in p or '/tests/hardware/'in p for p in files)
    if cmp:
        from gen2_deployment import script
        assert t.extractfile('./usr/lib/nvidia-open-suite/gen2-hammer').read()==script().encode()
    else:
        assert not any('/gen2-hammer'in p for p in files)
    assert not any('/initramfs-tools/'in p or '/initramfs-runtime'in p for p in files)
assert subprocess.check_output(['dpkg-deb','-f',str(main),'Version'],text=True).strip().startswith('1:'+RELEASE+'+nvidia.'+driver+'.')
assert 'dkms (>='in control
provides=re.search(r'^Provides: (.+)$',control,re.M)[1]
provided={name:version for name,version in re.findall(r'([a-z0-9][a-z0-9+.-]+) \(= ([^)]+)\)',provides)}
pinned=package.provided_packages(driver)
assert provided==pinned,(provided,pinned)
assert set(provided)=={'nvidia-kernel-open-dkms','nvidia-dkms-open'},provided
replaces=re.search(r'^Replaces: (.+)$',control,re.M)[1]
assert {item.strip()for item in replaces.split(',')}==set(provided),replaces
deps=next(l for l in control.splitlines()if l.startswith('Depends:'))
assert package.firmware_dependency(driver)in deps,deps
for name,version in package.firmware_packages(driver):
    assert name+' (= '+version+')'in deps,deps
assert 'liblzma5'not in deps and 'libzstd1'not in deps and 'findutils'not in deps
with archive(tools,'--fsys-tarfile')as t:
    names=t.getnames()
    assert './usr/sbin/nvidia-open-suite'in names
    assert not any('/tests/hardware/'in p for p in names)
    assert './usr/share/nvidia-open-suite/toolkit/nvidia-open-suite/supported-drivers.json'in names
    assert any('/tests/check_cmp.py'in p for p in names)
    assert not any(p.startswith('./usr/src/')or '/initramfs-tools/hooks/'in p for p in names)
with archive(tools,'--ctrl-tarfile')as t:
    assert './postinst'not in t.getnames() and './prerm'not in t.getnames()
tools_control=subprocess.check_output(['dpkg-deb','-f',str(tools)],text=True)
tools_deps=next(x for x in tools_control.splitlines()if x.startswith('Depends:'))
assert not any(name in tools_deps for name,_ in package.firmware_packages(driver))
assert 'nvidia-open-suite-dkms'not in tools_deps
assert 'Suggests: nvidia-open-suite-dkms'in tools_control
print('PASS: split payloads, generated dh_dkms scripts/dependency, dual-distribution provider and conffile relationships ('+driver+')')
