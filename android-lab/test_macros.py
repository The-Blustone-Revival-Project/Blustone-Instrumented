from contextlib import contextmanager
import io
import tempfile
import time
import unittest
from pathlib import Path
from PIL import Image
from macros import Macros,validate


class MacroTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.calls=[]
        self.state=dict(width=720,height=1280,connected=True,inputPaused=False)
        image=Image.new('RGB',(720,1280),(10,20,30));out=io.BytesIO();image.save(out,format='PNG')
        self.manager=Macros(lambda args,owner:self.calls.append((time.monotonic(),args,owner)),
            lambda:self.state,lambda:out.getvalue(),Path(self.temp.name))
    def tearDown(self):self.temp.cleanup()
    def finish(self):
        for _ in range(200):
            result=self.manager.snapshot()
            if result['state']!='running':
                for _ in range(100):
                    if (Path(self.temp.name)/result['id']/'result.json').exists():break
                    time.sleep(.001)
                return result
            time.sleep(.005)
        self.fail('Macro did not terminate')
    def test_rejects_invalid_entire_plan_before_input(self):
        for plan in [[{'op':'tap','x':1,'y':2},{'op':'shell'}],
                     [{'op':'tap','x':720,'y':2}],[{'op':'tap','x':1,'y':2,'repeat':501}],
                     [{'op':'capture','label':'../escape'}],
                     [{'op':'tap','x':True,'y':2}]]:
            with self.assertRaises(ValueError):self.manager.start(plan)
        self.assertEqual(self.calls,[])
    def test_timed_repeat_and_capture_persist(self):
        job=self.manager.start([{'op':'tap','x':1,'y':2,'repeat':3,'interval_ms':50},
                                {'op':'capture','label':'after'}])
        result=self.finish()
        self.assertEqual(result['state'],'completed');self.assertEqual(result['controls'],3)
        self.assertTrue(all(b[0]-a[0]>=.045 for a,b in zip(self.calls,self.calls[1:])))
        start=result['startedMonotonicUs']/1_000_000
        for (called, _, _), event in zip(self.calls,result['events']):
            self.assertGreaterEqual(called+.000002,start+event['atMs']/1000)
            self.assertLessEqual(called-.000002,start+event['doneMs']/1000)
        self.assertEqual(len(result['captures']),1)
        self.assertTrue((Path(self.temp.name)/job['id']/'002-after.png').is_file())
    def test_stream_guard_uses_new_frames_and_releases_subscription(self):
        initial = self.manager.capture()
        wrong_image = Image.new('RGB',(720,1280),(0,0,0))
        data = io.BytesIO()
        wrong_image.save(data,format='JPEG')
        wrong = data.getvalue()
        seen = []
        class Stream:
            @contextmanager
            def jpeg_subscription(self):
                seen.append('open')
                try:
                    yield
                finally:
                    seen.append('close')
            def next_jpeg(self,sequence,timeout):
                seen.append(sequence)
                return {-1:(2,initial),2:(3,wrong),3:(4,initial)}[sequence]
        self.manager.stream = Stream()
        self.manager.start([dict(op='tap',x=1,y=2,check_source='stream',timeout_ms=200,
                                 check=[dict(x=1,y=2,rgb=[10,20,30],tolerance=0)])])
        self.assertEqual(self.finish()['state'],'completed')
        self.assertEqual(seen,['open',-1,2,3,'close'])
        self.assertEqual(len(self.calls),1)

    def test_cancel_wait_does_not_send_following_tap(self):
        self.manager.start([{'op':'wait','ms':10000},{'op':'tap','x':1,'y':2}])
        with self.assertRaises(ValueError):self.manager.start([{'op':'wait','ms':0}])
        self.manager.cancel();result=self.finish()
        self.assertEqual(result['state'],'cancelled');self.assertEqual(self.calls,[])
    def test_pixel_checkpoint_stops_before_input(self):
        self.manager.start([{'op':'tap','x':1,'y':2,'check':[{'x':1,'y':1,'rgb':[255,255,255]}]}])
        self.assertEqual(self.finish()['state'],'cancelled');self.assertEqual(self.calls,[])

    def test_raw_checks_run_before_every_contact_without_png_capture(self):
        from unittest.mock import Mock
        self.manager.capture=Mock(side_effect=AssertionError('PNG capture on matching raw check'))
        self.manager.pixel_check=Mock(side_effect=[(True,None),(True,None),(False,lambda:b'exact failure')])
        self.manager.start([{'op':'tap','x':1,'y':2,'repeat':3,'interval_ms':40,'check':[{'x':1,'y':1,'rgb':[10,20,30]}]}])
        result=self.finish();self.assertEqual(result['state'],'cancelled');self.assertEqual(len(self.calls),2)
        self.assertEqual(self.manager.pixel_check.call_count,3)
        self.assertEqual((Path(self.temp.name)/result['id']/'001-checkpoint-failed.png').read_bytes(),b'exact failure')

    def test_raw_wait_for_retries_do_not_encode_intermediate_failures(self):
        from unittest.mock import Mock
        evidence=Mock(side_effect=AssertionError('Intermediate failure encoded'))
        self.manager.pixel_check=Mock(side_effect=[(False,evidence),(True,None)])
        self.manager.start([{'op':'wait_for','timeout_ms':500,'poll_ms':100,'check':[{'x':1,'y':1,'rgb':[10,20,30]}]}])
        self.assertEqual(self.finish()['state'],'completed');evidence.assert_not_called()

    def test_raw_freshness_failure_never_sends_input(self):
        from unittest.mock import Mock
        self.manager.pixel_check=Mock(side_effect=InterruptedError('No fresh video frame'))
        self.manager.start([{'op':'tap','x':1,'y':2,'check':[{'x':1,'y':1,'rgb':[10,20,30]}]}])
        self.assertEqual(self.finish()['state'],'cancelled');self.assertEqual(self.calls,[])

    def test_cancel_during_frame_wait_prevents_following_contact(self):
        def checkpoint(points):
            self.manager.cancel()
            return True,None
        self.manager.pixel_check=checkpoint
        self.manager.start([{'op':'tap','x':1,'y':2,'check':[{'x':1,'y':1,'rgb':[10,20,30]}]}])
        self.assertEqual(self.finish()['state'],'cancelled');self.assertEqual(self.calls,[])
    def test_resolution_change_stops_sequence(self):
        self.manager.start([{'op':'wait','ms':40},{'op':'tap','x':1,'y':2}])
        self.state['width']=1080
        self.assertEqual(self.finish()['state'],'cancelled');self.assertEqual(self.calls,[])
    def test_wait_for_checkpoint_then_runs(self):
        self.manager.start([{'op':'wait_for','timeout_ms':500,
            'check':[{'x':1,'y':1,'rgb':[10,20,30]}]},{'op':'tap','x':1,'y':2}])
        self.assertEqual(self.finish()['state'],'completed');self.assertEqual(len(self.calls),1)
    def test_wait_for_timeout_has_evidence_and_no_input(self):
        self.manager.start([{'op':'wait_for','timeout_ms':100,'poll_ms':100,
            'check':[{'x':1,'y':1,'rgb':[255,255,255]}]},{'op':'tap','x':1,'y':2}])
        result=self.finish();self.assertEqual(result['state'],'cancelled')
        self.assertEqual(len(result['captures']),1);self.assertEqual(self.calls,[])


if __name__=='__main__':unittest.main()
