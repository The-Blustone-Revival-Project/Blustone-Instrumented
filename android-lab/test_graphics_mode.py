import unittest
from pathlib import Path
from graphics_mode import convert,mode_of,HASHES,LEGACY_PATCHES,PATCHES

DRIVER=Path(__file__).resolve().parent.parent/'local/android-lab/qualification/original-libGLESv2_enc.so'

class GraphicsRefusalTests(unittest.TestCase):
    def test_unknown_driver_is_refused(self):
        with self.assertRaises(ValueError):convert(b'unrecognized binary','fast')
    def test_unknown_mode_is_refused(self):
        with self.assertRaises(ValueError):convert(b'','turbo')

@unittest.skipUnless(DRIVER.is_file(),'Requires retained hash-pinned Android11 driver')
class PinnedGraphicsTests(unittest.TestCase):
    def setUp(self):self.original=DRIVER.read_bytes()
    def test_fast_changes_only_checked_driver_regions(self):
        fast=convert(self.original,'fast')
        self.assertEqual(len(fast),len(self.original))
        allowed={offset+i for offset,old,new in PATCHES for i in range(len(old))}
        changed={i for i,(a,b) in enumerate(zip(fast,self.original)) if a!=b}
        self.assertTrue(changed<=allowed)
        self.assertEqual(fast[0x336b0:0x336b5],bytes.fromhex('e92bd50000'))
        self.assertEqual(mode_of(fast),'fast')
    def test_strict_restores_every_original_byte(self):
        self.assertEqual(convert(convert(self.original,'fast'),'strict'),self.original)
    def test_old_trial_upgrades_without_retaining_other_changes(self):
        old=bytearray(self.original)
        for offset,strict,fast in LEGACY_PATCHES:old[offset:offset+len(fast)]=fast
        self.assertEqual(convert(bytes(old),'fast'),convert(self.original,'fast'))
        self.assertEqual(convert(bytes(old),'strict'),self.original)
    def test_modified_driver_is_refused(self):
        data=bytearray(self.original);data[-1]^=1
        with self.assertRaises(ValueError):convert(bytes(data),'fast')

    def test_cold_restart_cannot_report_strict_when_fast_driver_returned(self):
        import graphics_mode as mode
        import subprocess
        from unittest.mock import patch
        common=DRIVER.with_name('original-libOpenglSystemCommon.so')
        if not common.is_file():self.skipTest('Requires retained common driver')
        answers=[subprocess.CompletedProcess([],0,convert(self.original,'fast')),
                 subprocess.CompletedProcess([],0,common.read_bytes())]
        with patch.object(mode,'adb',side_effect=answers):
            with self.assertRaisesRegex(RuntimeError,'did not survive'):mode.verify_driver_mode('strict')

    def test_cold_restart_verifies_both_installed_drivers(self):
        import graphics_mode as mode
        import subprocess
        from unittest.mock import patch
        common=DRIVER.with_name('original-libOpenglSystemCommon.so')
        if not common.is_file():self.skipTest('Requires retained common driver')
        for common_bytes,accepted in ((common.read_bytes(),True),(b'unknown common driver',False)):
            answers=[subprocess.CompletedProcess([],0,self.original),subprocess.CompletedProcess([],0,common_bytes)]
            with patch.object(mode,'adb',side_effect=answers):
                if accepted:mode.verify_driver_mode('strict')
                else:
                    with self.assertRaisesRegex(RuntimeError,'did not survive'):mode.verify_driver_mode('strict')


class RuntimePreservationTests(unittest.TestCase):
    def test_kvm_initialization_targets_current_docker_vm_after_engine_readiness(self):
        import subprocess
        from unittest.mock import patch
        import graphics_mode as mode
        with patch.object(mode.os,'name','nt'),patch.object(mode.subprocess,'run',side_effect=[subprocess.CompletedProcess([],0,b'29.6.2\n'),subprocess.CompletedProcess([],0,b'')]) as run:
            mode.ensure_kvm()
        commands=[c.args[0] for c in run.call_args_list]
        self.assertEqual(commands[0][:2],['docker','info'])
        self.assertEqual(commands[1][:7],['wsl','-d','docker-desktop','-u','root','--','sh'])

    def test_unavailable_engine_does_not_load_modules_or_restart_wsl(self):
        import subprocess
        from unittest.mock import patch
        import graphics_mode as mode
        with patch.object(mode.os,'name','nt'),patch.object(mode.subprocess,'run',return_value=subprocess.CompletedProcess([],1,b'')) as run:
            with self.assertRaisesRegex(RuntimeError,'not ready'):mode.ensure_kvm()
        self.assertEqual(run.call_count,1)

    def test_boot_observation_timeout_is_retried(self):
        import subprocess
        from unittest.mock import patch
        import graphics_mode as mode
        with patch.object(mode,'adb',side_effect=[subprocess.TimeoutExpired('adb',5),subprocess.CompletedProcess('adb',0,b'1\n',b''),subprocess.CompletedProcess('adb',0,b'Physical size: 720x1280\n',b'')]) as adb, patch.object(mode.time,'sleep'):
            mode.wait_boot()
        self.assertEqual(adb.call_count,3)

    def test_current_experimental_overlays_are_retained(self):
        import graphics_mode as mode
        files=[mode.ROOT/'compose.yaml',mode.ROOT/'experiments/compose-sdk36.yaml',mode.ROOT/'experiments/compose-mesa262.yaml']
        command=mode.compose_from_labels({'com.docker.compose.project.config_files':','.join(map(str,files))})
        self.assertEqual(command,['docker','compose']+[part for path in files for part in ('-f',str(path.resolve()))])

    def test_restart_refuses_missing_or_foreign_provenance(self):
        import graphics_mode as mode
        for labels in ({},{'com.docker.compose.project.config_files':str(mode.ROOT/'../compose.yaml')}):
            with self.assertRaises(ValueError):mode.compose_from_labels(labels)

if __name__=='__main__':unittest.main()
