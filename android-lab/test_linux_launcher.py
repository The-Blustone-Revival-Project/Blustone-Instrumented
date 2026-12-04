from io import BytesIO
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import linux


class LinuxLauncherTests(unittest.TestCase):
    def test_selection_coupon_shortcut_refuses_missing_live_references_before_stopping(self):
        response = BytesIO(b'{"result_code":1,"ret_data":{"item":[{"id":"GC9"}]}}')
        with patch.object(linux.sys, 'argv', ['linux.py', 'shortcut', 'selection-coupons', '--pvid', '42']), (
            patch.object(linux, 'urlopen', return_value=response)
        ), patch.object(linux, 'podman') as podman, patch.object(linux.subprocess, 'run') as run:
            with self.assertRaisesRegex(RuntimeError, 'must publish GC9 and GC12'):
                linux.main()
            podman.assert_not_called()
            run.assert_not_called()

    def test_selection_coupon_preflight_accepts_live_coupon_references(self):
        response = BytesIO(b'{"result_code":1,"ret_data":{"item":[{"id":"GC9"},{"id":"GC12"}]}}')
        with patch.object(linux, 'urlopen', return_value=response) as open_reference:
            linux.require_selection_coupon_references()
        self.assertEqual(open_reference.call_args.args[0].get_method(), 'POST')

    def test_missing_save_refuses_before_starting_any_container(self):
        with tempfile.TemporaryDirectory() as root:
            with patch.object(linux, 'SERVER', Path(root)), patch.object(linux, 'podman') as run:
                with self.assertRaisesRegex(RuntimeError, 'Recovered Server save is missing'):
                    linux.start()
                run.assert_not_called()

    def test_owned_lab_fixtures_refuse_recovered_owner_before_container_start(self):
        with tempfile.TemporaryDirectory() as root:
            server = Path(root)
            (server/'var').mkdir()
            (server/'var/state.json').write_text('{"accounts":[{"pvid":42}],"gameStates":[]}')
            for setting in ('LAB_TIMED_DISPATCH_PVID', 'LAB_SELECTION_PVID'):
                with self.subTest(setting=setting), patch.object(linux, 'SERVER', server), (
                    patch.dict(linux.os.environ, {setting: '42'}, clear=True)
                ), patch.object(linux, 'podman') as run:
                    with self.assertRaisesRegex(ValueError, 'cannot target a recovered account'):
                        linux.start()
                    run.assert_not_called()

    def test_ordinary_fishing_without_owner_refuses_before_container_start(self):
        with tempfile.TemporaryDirectory() as root:
            server = Path(root)
            (server/'var').mkdir()
            (server/'var/state.json').write_text('{"accounts":[],"gameStates":[]}')
            with patch.object(linux, 'SERVER', server), patch.dict(linux.os.environ, {'LAB_FISHING_CASTS': '1'}, clear=True), patch.object(linux, 'podman') as run:
                with self.assertRaisesRegex(ValueError, 'development Fishing tutorial owner'):
                    linux.start()
                run.assert_not_called()

    def test_existing_containers_keep_volumes_and_copy_save_only_if_absent(self):
        with tempfile.TemporaryDirectory() as root:
            server = Path(root)
            (server/'var').mkdir()
            (server/'var/state.json').write_text('{}')
            (server/'config').mkdir(parents=True)
            (server/'config/game-data.json').write_text('{"resourceStamp":1634696,"expectedPackages":280}')
            with patch.object(linux, 'SERVER', server), patch.object(linux, 'exists', return_value=True), patch.object(linux, 'podman') as run:
                linux.start()
            commands = [call.args for call in run.call_args_list]
            self.assertEqual([c for c in commands if c[0] == 'start'],
                             [('start', linux.NAMES[2]), ('start', linux.NAMES[1]), ('start', linux.NAMES[0])])
            initializer = next(c for c in commands if c[0] == 'run')
            self.assertIn('COPYFILE_EXCL', initializer[-1])
            self.assertIn("!fs.existsSync('/data/state.json')", initializer[-1])
            self.assertFalse(any('rm' == part or 'prune' == part for c in commands for part in c))


if __name__ == '__main__':
    unittest.main()
