"""Pinned dual-distribution packaging must not inspect/misrepresent the build host."""
import importlib.machinery,importlib.util,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
import source,package
class Selection(unittest.TestCase):
 def test_explicit_version_needs_no_installed_driver(self):
  with patch.object(source,'detect',side_effect=AssertionError('must not inspect host')):
   plan=source.build_plan('610.43.02')
  self.assertEqual(plan['mode'],'explicit-version');self.assertEqual(plan['nvidia_records'],[])
 def test_default_still_validates_installed_open_dkms(self):
  with patch.object(source,'detect',return_value={'driver_version':'610.43.02'})as detect:
   self.assertEqual(source.build_plan(kernel='target')['mode'],'installed-driver')
  detect.assert_called_once_with('target')
 def test_install_never_skips_host_validation(self):
  with patch.object(source,'detect',return_value={'driver_version':'610.43.02'})as detect:
   self.assertEqual(source.build_plan('610.43.02',require_installed=True)['mode'],'installed-driver')
  detect.assert_called_once()
 def test_unknown_version_fails_without_host_detection(self):
  with patch.object(source,'detect')as detect:
   with self.assertRaisesRegex(ValueError,'Unsupported NVIDIA open'):source.build_plan('610.43.03')
  detect.assert_not_called()
 def test_offline_kernel_inspection_is_rejected(self):
  with self.assertRaisesRegex(ValueError,'--kernel'):source.build_plan('610.43.02','target')

class PinnedProviders(unittest.TestCase):
 EXPECTED={
  '610.43.02':(
   {'nvidia-kernel-open-dkms':'610.43.02-1','nvidia-dkms-open':'610.43.02-1ubuntu1'},
   (('firmware-nvidia-gsp','610.43.02-1'),('nvidia-firmware','610.43.02-1ubuntu1'))),
  '620.70.06':(
   {'nvidia-kernel-open-dkms':'620.70.06-1','nvidia-dkms-open':'620.70.06-1ubuntu1'},
   (('firmware-nvidia-gsp','620.70.06-1'),('nvidia-firmware','620.70.06-1ubuntu1'))),
  '620.70.10':(
   {'nvidia-kernel-open-dkms':'620.70.10-1','nvidia-dkms-open':'620.70.10-1ubuntu1'},
   (('firmware-nvidia-gsp','620.70.10-1'),('nvidia-firmware','620.70.10-1ubuntu1')))}
 def test_all_distribution_combinations_are_pinned(self):
  for driver,(provides,firmware)in self.EXPECTED.items():
   with self.subTest(driver=driver):
    self.assertEqual(package.provided_packages(driver),provides)
    self.assertEqual(package.firmware_packages(driver),firmware)
 def test_both_distribution_entries_exist(self):
  for driver in self.EXPECTED:
   self.assertTrue({'debian','ubuntu'}<=set(package.provider_entry(driver)))
 def test_firmware_dependency_is_one_alternative_per_distribution(self):
  for driver,(_,firmware)in self.EXPECTED.items():
   self.assertEqual(package.firmware_dependency(driver),' | '.join(name+' (= '+version+')'for name,version in firmware))
 def test_conflicts_cover_both_distributions_but_never_firmware(self):
  for driver,major in (('610.43.02','610'),('620.70.06','620'),('620.70.10','620')):
   with self.subTest(driver=driver):
    names=package.conflicts(driver)
    for name in ('nvidia-kernel-open-dkms','nvidia-dkms-open','nvidia-kernel-dkms','nvidia-dkms','nvidia-dkms-'+major,'nvidia-dkms-'+major+'-open'):
     self.assertIn(name,names)
    self.assertNotIn('firmware-nvidia-gsp',names)
    self.assertNotIn('nvidia-firmware',names)
 def test_source_owners_cover_both_distributions(self):
  for driver in ('620.70.06','620.70.10'):
   names=package.source_packages(driver)
   for name in ('nvidia-kernel-source','nvidia-kernel-source-open','nvidia-kernel-source-620','nvidia-kernel-source-620-open'):
    self.assertIn(name,names)
 def test_packaging_never_queries_host_packages(self):
  with patch.object(package.subprocess,'run',side_effect=AssertionError('host query')):
   for driver in self.EXPECTED:
    package.provided_packages(driver);package.firmware_packages(driver)
    package.firmware_dependency(driver);package.conflicts(driver);package.source_packages(driver)
 def test_unknown_driver_is_refused(self):
  with self.assertRaisesRegex(ValueError,'Unsupported driver'):package.provided_packages('610.43.03')
 def test_pinned_version_must_match_driver(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp)
   data=json.loads((ROOT/'supported-drivers.json').read_text())
   data['drivers']['610.43.02']['packaging']['debian']['provides'][0]['version']='610.43.03-1'
   (root/'supported-drivers.json').write_text(json.dumps(data))
   with self.assertRaisesRegex(ValueError,'does not match'):package.provided_packages('610.43.02',root=root)
 def test_release_version_omits_local_identity(self):
  identity='a'*64;revision=str(package.META['package_revision']);suite='2.2.1+nvidia.610.43.02'
  local=package.deb_version(suite,identity,release=False);release=package.deb_version(suite,identity,release=True)
  self.assertEqual(release,'1:'+suite+'.pkg'+revision+'-'+revision)
  self.assertIn('.local.'+identity[:12]+'-'+revision,local)
  self.assertNotIn('.local.',release)
  subprocess.run(['dpkg','--compare-versions',release,'lt',local],check=True)
 def test_local_version_still_requires_identity(self):
  with self.assertRaisesRegex(ValueError,'source_identity'):package.deb_version('2.2.1+nvidia.610.43.02')
 def test_explicit_cli_never_queries_host_packages(self):
  loader=importlib.machinery.SourceFileLoader('selection_cli',str(ROOT/'bin/nvidia-open-suite'));spec=importlib.util.spec_from_loader(loader.name,loader);cli=importlib.util.module_from_spec(spec);loader.exec_module(cli)
  with tempfile.TemporaryDirectory()as tmp:
   work=Path(tmp)/'work';deb=Path(tmp)/'test.deb';deb.write_bytes(b'fixture')
   a=SimpleNamespace(driver_version='610.43.02',kernel=None,work=work,source=None,archive=None,release=True)
   with patch.object(source,'detect',side_effect=AssertionError('must not inspect host DKMS')),patch.object(source,'prepare',return_value=Path(tmp))as prepare,patch.object(package,'build',return_value=deb)as build:
    cli.make_package(a)
   self.assertEqual(build.call_args.args,(Path(tmp),work/'packages'))
   self.assertTrue(prepare.call_args.args[0]['release'])

 def test_full_installed_source_without_copying_gets_pinned_license(self):
  with tempfile.TemporaryDirectory()as tmp:
   stage=Path(tmp);source.finalize(stage)
   self.assertEqual(source.digest(stage/'COPYING'),source.META['nvidia_copying_sha256'])
