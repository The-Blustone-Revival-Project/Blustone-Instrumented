import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('linux_graphics',Path(__file__).with_name('linux-graphics.py'))
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class LinuxGraphicsScopeTests(unittest.TestCase):
    def test_adb_and_copy_are_scoped_to_exact_lab_container(self):
        with patch.object(module.subprocess,'run') as run:
            module.run(['linux-lab','exec','-T','android','adb','-s','emulator-5554','shell','true'])
            self.assertEqual(run.call_args.args[0],['podman','exec','blustone-linux-android','adb','-s','emulator-5554','shell','true'])
            module.run(['linux-lab','cp','/local/driver.so','android:/tmp/lab-graphics-driver.so'])
            self.assertEqual(run.call_args.args[0],['podman','cp','/local/driver.so','blustone-linux-android:/tmp/lab-graphics-driver.so'])

    def test_unknown_operations_refuse(self):
        with patch.object(module.subprocess,'run') as run:
            with self.assertRaisesRegex(RuntimeError,'Unexpected graphics operation'):
                module.run(['linux-lab','rm','-v'])
            run.assert_not_called()

if __name__=='__main__':unittest.main()
