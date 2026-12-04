import unittest
import subprocess
from unittest.mock import patch
from qualify_memory import timing_discontinuity, verify_workload


class QualificationTimingTests(unittest.TestCase):
    def test_normal_cadence_and_bounded_observation_delay_remain_valid(self):
        for elapsed in (29.9, 30, 40, 60):
            self.assertFalse(timing_discontinuity(1000, 1000 + elapsed, 30))
        self.assertFalse(timing_discontinuity(None, 1000, 30))

    def test_observed_suspend_gaps_cannot_qualify_continuous_playback(self):
        for elapsed in (60.01, 705.8, 3526.8):
            self.assertTrue(timing_discontinuity(1000, 1000 + elapsed, 30))

    def test_clock_rollback_or_invalid_clock_cannot_qualify(self):
        for epoch in (999, 1000, float('nan'), float('inf')):
            self.assertTrue(timing_discontinuity(1000, epoch, 30))

    def test_short_sampling_has_a_bounded_observation_allowance(self):
        self.assertFalse(timing_discontinuity(1000, 1030, 1))
        self.assertTrue(timing_discontinuity(1000, 1031, 1))


class WorkloadConfirmationTests(unittest.TestCase):
    def test_bridge_restart_does_not_kill_a_running_game(self):
        row={'appPid':None}
        with patch('qualify_memory.subprocess.run',return_value=subprocess.CompletedProcess([],0,b'3913\n',b'')) as call:
            verify_workload(row)
        self.assertEqual(row['appPid'],'3913')
        self.assertNotIn('workloadMissing',row)
        self.assertIn('emulator-5554',call.call_args.args[0])

    def test_confirmed_absence_still_triggers_the_guard(self):
        row={'appPid':None}
        with patch('qualify_memory.subprocess.run',return_value=subprocess.CompletedProcess([],1,b'',b'')):
            verify_workload(row)
        self.assertTrue(row['workloadMissing'])

    def test_offline_or_timed_out_observation_is_not_terminal(self):
        for response in (subprocess.CompletedProcess([],1,b'',b'device offline'),subprocess.TimeoutExpired('adb',5)):
            row={'appPid':None}
            with patch('qualify_memory.subprocess.run',**({'side_effect':response} if isinstance(response,Exception) else {'return_value':response})):
                verify_workload(row)
            self.assertTrue(row['workloadUncertain'])
            self.assertNotIn('workloadMissing',row)


if __name__ == '__main__':
    unittest.main()
