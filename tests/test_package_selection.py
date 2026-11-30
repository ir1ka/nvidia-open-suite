"""Explicit-version packaging must not inspect/misrepresent the build host."""
import importlib.machinery,importlib.util,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call,patch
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
 def test_exact_target_revision_override(self):
  self.assertEqual(package.provide_versions(['nvidia-kernel-open-dkms=610.43.02-1']),{'nvidia-kernel-open-dkms':'610.43.02-1'})
 def test_installed_metadata_only_used_when_supplied(self):
  self.assertEqual(package.provide_versions(),{})
  self.assertEqual(package.provide_versions(installed={'nvidia-kernel-open-dkms':'610.43.02-1','unrelated':'1'}),{'nvidia-kernel-open-dkms':'610.43.02-1'})
 def test_cannot_advertise_another_driver_or_unrelated_package(self):
  for declaration in ['nvidia-kernel-open-dkms=610.43.03-1','cuda-toolkit=610.43.02-1','nvidia-kernel-open-dkms=610.43.02evil','nvidia-kernel-open-dkms=bad']:
   with self.subTest(declaration=declaration),self.assertRaises(ValueError):package.provide_versions([declaration])
 def test_epoch_version_supported(self):
  self.assertEqual(package.provide_versions(['nvidia-kernel-open-dkms=1:610.43.02-1'])['nvidia-kernel-open-dkms'],'1:610.43.02-1')
 def test_duplicate_declaration_refused(self):
  with self.assertRaises(ValueError):package.provide_versions(['nvidia-kernel-open-dkms=610.43.02-1']*2)
 def test_explicit_cli_never_queries_host_packages(self):
  loader=importlib.machinery.SourceFileLoader('selection_cli',str(ROOT/'bin/nvidia-open-suite'));spec=importlib.util.spec_from_loader(loader.name,loader);cli=importlib.util.module_from_spec(spec);loader.exec_module(cli)
  with tempfile.TemporaryDirectory()as tmp:
   work=Path(tmp)/'work';deb=Path(tmp)/'test.deb';deb.write_bytes(b'fixture')
   a=SimpleNamespace(driver_version='610.43.02',kernel=None,work=work,source=None,archive=None,provide_version=['nvidia-kernel-open-dkms=610.43.02-1'],firmware_package='firmware-nvidia-gsp=2:610.43.02-3')
   with patch('install.packages',side_effect=AssertionError('must not inspect build host packages')),patch.object(source,'detect',side_effect=AssertionError('must not inspect host DKMS')),patch.object(source,'prepare',return_value=Path(tmp)),patch.object(package,'build',return_value=deb)as build:
    cli.make_package(a)
   self.assertEqual(build.call_args.args[2],{'nvidia-kernel-open-dkms':'610.43.02-1'})

 def test_full_installed_source_without_copying_gets_pinned_license(self):
  with tempfile.TemporaryDirectory()as tmp:
   stage=Path(tmp);source.finalize(stage)
   self.assertEqual(source.digest(stage/'COPYING'),source.META['nvidia_copying_sha256'])

 def test_firmware_target_mapping(self):
  with self.assertRaises(ValueError):package.firmware_dependency()
  self.assertEqual(package.firmware_dependency('firmware-nvidia-gsp=1:610.43.02-2',driver='610.43.02',distro='debian'), 'firmware-nvidia-gsp (= 1:610.43.02-2)')
  for name,version in (('nvidia-firmware','620.70.06-1ubuntu1'),('nvidia-firmware-620-620.70.06','620.70.06-0ubuntu0.24.04.1')):
   self.assertEqual(package.firmware_dependency(name+'='+version,driver='620.70.06',distro='ubuntu'), name+' (= '+version+')')
  for value in ('bad', 'pkg=610.43.03-1', 'pkg=610.43.02;bad', 'pkg=610.43.02-1, evil', '../pkg=610.43.02'):
   with self.subTest(value=value), self.assertRaises(ValueError):package.firmware_dependency(value,distro='debian')
  for name in ('firmware-nvidia-gsp','nvidia-firmware'):
   with self.subTest(name=name),self.assertRaises(ValueError):package.firmware_dependency(name+'=610.43.02-1',driver='610.43.02',distro='ubuntu' if name=='firmware-nvidia-gsp'else'debian')

class OpenProviderAliases(unittest.TestCase):
 def test_defaults_do_not_conflict_with_open_meta_package(self):
  names=package.provided_packages({'nvidia-kernel-open-dkms':'610.43.02-1'})
  self.assertIn('nvidia-kernel-open-dkms',names)
  self.assertNotIn('nvidia-kernel-dkms',names)
  self.assertNotIn('nvidia-dkms-610',names)
 def test_only_allowed_provider_names_are_advertised(self):
  self.assertEqual(package.provided_packages({'nvidia-kernel-open-dkms':'610.43.02-1'}),('nvidia-kernel-open-dkms',))
  with self.assertRaises(ValueError):package.provide_versions(['nvidia-kernel-dkms=610.43.02-1'],distro='debian')
  self.assertIn('nvidia-kernel-open-dkms',package.conflicts('610.43.02','debian'))
  self.assertIn('nvidia-dkms-open',package.conflicts('620.70.06','ubuntu'))
  self.assertIn('nvidia-dkms-620-open',package.conflicts('620.70.06','ubuntu'))
  self.assertNotIn('firmware-nvidia-gsp',package.conflicts('610.43.02','debian'))

class UbuntuProviders(unittest.TestCase):
 def test_vendor_and_archive_open_provider_names(self):
  self.assertEqual(package.open_providers('620.70.06','ubuntu'),('nvidia-dkms-open','nvidia-dkms-620-open'))
  self.assertEqual(package.provide_versions(['nvidia-dkms-open=620.70.06-1ubuntu1'],driver='620.70.06',distro='ubuntu'),{'nvidia-dkms-open':'620.70.06-1ubuntu1'})
  self.assertEqual(package.provide_versions(['nvidia-dkms-620-open=620.70.06-0ubuntu0.24.04.1'],driver='620.70.06',distro='ubuntu'),{'nvidia-dkms-620-open':'620.70.06-0ubuntu0.24.04.1'})
  with self.assertRaises(ValueError):package.provide_versions(['nvidia-kernel-open-dkms=620.70.06-1'],driver='620.70.06',distro='ubuntu')
  with self.assertRaises(ValueError):package.provide_versions(['nvidia-dkms-open=620.70.06-1'],driver='620.70.06',distro='debian')
 def test_firmware_candidates_follow_distribution(self):
  self.assertEqual(package.firmware_candidates('610.43.02','debian'),('firmware-nvidia-gsp',))
  self.assertEqual(package.firmware_candidates('620.70.06','ubuntu'),('nvidia-firmware','nvidia-firmware-620-620.70.06'))
  self.assertIn('nvidia-kernel-source-620-open',package.source_packages('620.70.06','ubuntu'))

class ProviderDetection(unittest.TestCase):
 def test_source_owner_from_dpkg_query(self):
  with patch.object(package.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='nvidia-dkms-open: /usr/src/nvidia-620.70.06/header-presence-tests.mk\n')):
   self.assertEqual(package.source_owner('/usr/src/nvidia-620.70.06/header-presence-tests.mk'),{'nvidia-dkms-open'})
 def test_vendor_owner_is_provider(self):
  with patch.object(package,'source_owner',return_value={'nvidia-dkms-open'}),patch.object(package,'query_installed',return_value='620.70.06-1ubuntu1')as query:
   self.assertEqual(package.detect_provider('/usr/src/nvidia-620.70.06',driver='620.70.06',distro='ubuntu'),{'nvidia-dkms-open':'620.70.06-1ubuntu1'})
  query.assert_called_once_with('nvidia-dkms-open')
 def test_archive_source_owner_maps_to_dkms_provider(self):
  with patch.object(package,'source_owner',return_value={'nvidia-kernel-source-615-open'}),patch.object(package,'query_installed',return_value='615.71.09-0ubuntu0.24.04.2'):
   self.assertEqual(package.detect_provider('/usr/src/nvidia-615.71.09',driver='615.71.09',distro='ubuntu'),{'nvidia-dkms-615-open':'615.71.09-0ubuntu0.24.04.2'})
 def test_debian_owner_is_provider(self):
  with patch.object(package,'source_owner',return_value={'nvidia-kernel-open-dkms'}),patch.object(package,'query_installed',return_value='610.43.02-1'):
   self.assertEqual(package.detect_provider('/usr/src/nvidia-610.43.02',driver='610.43.02',distro='debian'),{'nvidia-kernel-open-dkms':'610.43.02-1'})
 def test_installed_scan_used_without_source_owner(self):
  values={'nvidia-dkms-open':'620.70.06-1ubuntu1'}
  with patch.object(package,'source_owner',return_value=set()),patch.object(package,'query_installed',side_effect=values.get):
   self.assertEqual(package.detect_provider(None,driver='620.70.06',distro='ubuntu'),values)
 def test_unknown_or_missing_provider_is_refused(self):
  with patch.object(package,'source_owner',return_value={'nvidia-kernel-dkms'}),patch.object(package,'query_installed',return_value=None):
   for distro in ('debian','ubuntu'):
    with self.subTest(distro=distro),self.assertRaisesRegex(ValueError,'specify --provide-version'):package.detect_provider('/usr/src/nvidia-610.43.02',driver='610.43.02',distro=distro)
 def test_ambiguous_installed_providers_are_refused(self):
  with patch.object(package,'source_owner',return_value=set()),patch.object(package,'query_installed',return_value='620.70.06-1ubuntu1'):
   with self.assertRaisesRegex(ValueError,'Multiple'):package.detect_provider(None,driver='620.70.06',distro='ubuntu')
 def test_explicit_target_without_host(self):
  with patch.object(package,'detect_provider',side_effect=AssertionError('host detection')):
   versions,firmware=package.target_metadata(['nvidia-dkms-open=620.70.06-1ubuntu1'],'nvidia-firmware=620.70.06-1ubuntu1',driver='620.70.06',distro='ubuntu')
  self.assertEqual(versions,{'nvidia-dkms-open':'620.70.06-1ubuntu1'})

class HostDistribution(unittest.TestCase):
 def test_supported_names_and_auto(self):
  for name in ('debian','ubuntu'):self.assertEqual(package.distribution(name),name)
  with self.assertRaises(ValueError):package.distribution('rhel')
  with patch.object(package,'host_distribution',return_value='ubuntu'):
   self.assertEqual(package.distribution('auto'),'ubuntu')
   self.assertEqual(package.distribution(None),'ubuntu')

class TargetMetadata(unittest.TestCase):
 def test_independent_epochs_and_revisions(self):
  with patch.object(package,'query_installed',side_effect=lambda name:{'nvidia-kernel-open-dkms':'1:610.43.02-2','firmware-nvidia-gsp':'3:610.43.02-7'}.get(name))as query:
   versions,firmware=package.target_metadata(distro='debian')
  self.assertEqual(versions,{'nvidia-kernel-open-dkms':'1:610.43.02-2'})
  self.assertEqual(firmware,'firmware-nvidia-gsp=3:610.43.02-7')
  self.assertIn(call('nvidia-kernel-open-dkms'),query.call_args_list)
  self.assertIn(call('firmware-nvidia-gsp'),query.call_args_list)
 def test_explicit_versions_never_query_host(self):
  with patch.object(package,'query_installed',side_effect=AssertionError('host query')):
   for detect in (False,True):
    package.target_metadata(['nvidia-kernel-open-dkms=1:610.43.02-2'],'firmware-nvidia-gsp=3:610.43.02-7',detect,distro='debian')
 def test_partial_override_queries_only_missing_package(self):
  with patch.object(package,'query_installed',return_value='2:610.43.02-4')as query:
   package.target_metadata(['nvidia-kernel-open-dkms=1:610.43.02-2'],distro='debian')
  query.assert_called_once_with('firmware-nvidia-gsp')
 def test_cross_build_requires_both_versions(self):
  with patch.object(package,'query_installed',side_effect=AssertionError('host query')):
   for args in ([],['nvidia-kernel-open-dkms=610.43.02-1']):
    with self.assertRaises(ValueError):package.target_metadata(args,detect=False,distro='debian')
 def test_missing_package_is_not_guessed(self):
  for output in ('config-files\t610.43.02-1',''):
   with patch.object(package.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=output)):
    with self.assertRaises(ValueError):package.installed_version(package.TARGET_PROVIDER)
 def test_dpkg_epoch_preserved(self):
  with patch.object(package.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='installed\t2:610.43.02-7')):
   self.assertEqual(package.installed_version(package.TARGET_PROVIDER),'2:610.43.02-7')
