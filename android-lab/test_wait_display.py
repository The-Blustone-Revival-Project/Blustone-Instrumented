import subprocess
import unittest
from unittest.mock import patch
import wait_display as display

class DisplayReadinessTests(unittest.TestCase):
    def test_server_starting_is_retried_until_handshake_succeeds(self):
        with patch.object(display.subprocess,'run',side_effect=[subprocess.CompletedProcess([],1),subprocess.CompletedProcess([],0)]) as run, patch.object(display.time,'sleep'):
            display.wait_display()
        self.assertEqual(run.call_count,2)

    def test_stalled_handshake_is_bounded_and_retried(self):
        with patch.object(display.subprocess,'run',side_effect=[subprocess.TimeoutExpired('XOpenDisplay',2),subprocess.CompletedProcess([],0)]), patch.object(display.time,'sleep'):
            display.wait_display()

    def test_unavailable_server_does_not_launch_qemu_after_deadline(self):
        with patch.object(display.subprocess,'run',return_value=subprocess.CompletedProcess([],1)), patch.object(display.time,'sleep'), patch.object(display.time,'monotonic',side_effect=[0,0,31]):
            with self.assertRaisesRegex(RuntimeError,'emulator was not started'):display.wait_display()

if __name__=='__main__':unittest.main()
