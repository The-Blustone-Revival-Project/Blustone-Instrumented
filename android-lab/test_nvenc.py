import unittest
from unittest.mock import Mock,patch
from nvenc import NvencVideo

class NvencControlTests(unittest.TestCase):
    def setUp(self):
        self.video=NvencVideo();self.video.control=Mock();self.video.pb=Mock()
        self.video.pb.KeyboardEvent.keypress=2
        self.video.metadata=(('authorization','Bearer test-only'),)

    def test_touch_preserves_full_resolution_and_releases(self):
        self.video.touch(0,719,1279)
        self.video.pb.Touch.assert_called_with(x=719,y=1279,identifier=0,pressure=1000)
        self.video.control.sendTouch.assert_called_once()
        self.video.release_touches()
        self.video.pb.Touch.assert_called_with(x=719,y=1279,identifier=0,pressure=0)
        self.assertFalse(self.video.touches)

    def test_uncertain_press_is_retained_for_explicit_release(self):
        self.video.control.sendTouch.side_effect=RuntimeError('acknowledgement lost')
        with self.assertRaises(RuntimeError):self.video.touch(0,10,20)
        self.assertEqual(self.video.touches,{0:(10,20)})
        self.video.control.sendTouch.side_effect=None
        self.video.release_touches();self.assertFalse(self.video.touches)

    def test_navigation_uses_native_rpc_and_rejects_other_keys(self):
        for code,name in [(3,'GoHome'),(4,'GoBack'),(187,'AppSwitch')]:
            self.video.key(code)
            self.video.pb.KeyboardEvent.assert_called_with(key=name,eventType=2)
        with self.assertRaises(ValueError):self.video.key(26)
        self.assertEqual(self.video.control.sendKey.call_count,3)

    def test_full_resolution_required(self):
        with patch.dict('os.environ',{'LAB_WIDTH':'540','LAB_HEIGHT':'960'}):
            with self.assertRaises(ValueError):NvencVideo()

    def test_new_subscriber_requests_a_real_keyframe(self):
        self.video.reset_encoder();self.assertTrue(self.video.force_keyframe)

    def test_snapshot_is_full_resolution_and_avoids_control_rpc(self):
        import io
        from PIL import Image
        self.video.latest_rgba=bytes((10,20,30,255))*(720*1280)
        self.video.latest_source_at=123
        result=self.video.png_frame(since=123,timeout=0)
        image=Image.open(io.BytesIO(result))
        self.assertEqual(image.size,(720,1280))
        self.assertEqual(image.getpixel((400,500)),(10,20,30,255))
        self.assertFalse(self.video.control.method_calls)
    def test_snapshot_refuses_stale_capture(self):
        self.video.latest_rgba=b'x';self.video.latest_source_at=123
        self.assertIsNone(self.video.png_frame(since=124,timeout=0))

class SharedCaptureTests(unittest.TestCase):
    def test_full_frame_and_timestamp_follow_native_header(self):
        import struct
        video=NvencVideo()
        memory=struct.pack('<4IQ',720,1280,60,17,123456789)+b'pixels'
        frame=next(video.shared_frames(memory))
        self.assertEqual(frame.timestampUs,123456789)
        self.assertEqual(frame.raw,b'pixels')
        self.assertEqual((frame.format.width,frame.format.height),(720,1280))

    def test_stalled_shared_feed_checks_emulator_health(self):
        import struct
        video=NvencVideo();memory=struct.pack('<4IQ',720,1280,60,17,123)+bytes(8)
        health=Mock(side_effect=RuntimeError('Emulator unavailable'))
        with patch('nvenc.time.monotonic',side_effect=[0,3]):
            frames=video.shared_frames(memory,health);next(frames)
            with self.assertRaisesRegex(RuntimeError,'Emulator unavailable'):next(frames)
        health.assert_called_once()

    def test_unexpected_native_geometry_is_refused(self):
        import struct
        for width,height,fps in [(540,960,60),(720,1280,0),(720,1280,1000)]:
            with self.assertRaises(RuntimeError):
                next(NvencVideo().shared_frames(struct.pack('<4IQ',width,height,fps,1,1)))

    def test_shared_bgra_snapshot_keeps_original_colors(self):
        import io
        from PIL import Image
        video=NvencVideo();video.pixel_format='bgra'
        video.latest_rgba=bytes((30,20,10,255))*(720*1280)
        video.latest_source_at=123
        image=Image.open(io.BytesIO(video.png_frame(since=123,timeout=0)))
        self.assertEqual(image.getpixel((400,500)),(10,20,30,255))

class PixelObserverTests(unittest.TestCase):
    def test_shared_feed_reuses_matching_rate_and_switches_back_reversibly(self):
        import tempfile,struct
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'video';path.write_bytes(struct.pack('<4IQ',720,1280,60,1,123))
            console=Mock()
            def write(command):
                if command.startswith(b'screenrecord webrtc start '):path.write_bytes(struct.pack('<4IQ',720,1280,int(command.split()[-1]),1,123))
            console.write.side_effect=write;reply=Mock()
            self.assertEqual(NvencVideo.configure_shared_feed(console,reply,path,60),60);console.write.assert_not_called()
            self.assertEqual(NvencVideo.configure_shared_feed(console,reply,path,120),120)
            self.assertEqual(NvencVideo.configure_shared_feed(console,reply,path,60),60)
            self.assertEqual([c.args[0] for c in console.write.call_args_list],[b'screenrecord webrtc stop\n',b'screenrecord webrtc start 120\n',b'screenrecord webrtc stop\n',b'screenrecord webrtc start 60\n'])

    def test_unknown_shared_feed_is_not_stopped_or_overwritten(self):
        import tempfile,struct
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'video';path.write_bytes(struct.pack('<4IQ',540,960,60,1,123))
            console=Mock()
            with self.assertRaisesRegex(RuntimeError,'refused restart'):NvencVideo.configure_shared_feed(console,Mock(),path,120)
            console.write.assert_not_called()

    def test_larger_touch_disc_requires_surround_outside_the_disc(self):
        for size,expected in [(32,False),(64,True)]:
            baseline=bytes((30,60,90,255))*(size*size);marked=bytearray(baseline)
            for y in range(size):
                for x in range(size):
                    if (x-size//2)**2+(y-size//2)**2<=24**2:
                        offset=(y*size+x)*4
                        marked[offset:offset+3]=bytes(round(v+(255-v)*.57) for v in (30,60,90))
            self.assertEqual(NvencVideo.marker_center_matches(baseline,marked,size),expected)
            uniform=bytes((158,171,184,255))*(size*size)
            self.assertFalse(NvencVideo.marker_center_matches(baseline,uniform,size))

    def test_raw_checkpoint_preserves_rgb_bgra_and_avoids_png_on_match(self):
        for fmt,channels in [('rgba',(10,20,30,255)),('bgra',(30,20,10,255))]:
            video=NvencVideo();video.pixel_format=fmt
            video.latest_rgba=bytes(channels)*(720*1280);video.latest_source_at=123
            with patch.object(video,'encode_png',side_effect=AssertionError('PNG on matching check')):
                self.assertEqual(video.pixel_checkpoint([{'x':719,'y':1279,'rgb':[10,20,30],'tolerance':0}],since=123,timeout=0),(True,None))

    def test_raw_checkpoint_failure_evidence_is_exact_failing_frame(self):
        import io
        from PIL import Image
        video=NvencVideo();video.latest_rgba=bytes((10,20,30,255))*(720*1280);video.latest_source_at=123
        matched,evidence=video.pixel_checkpoint([{'x':1,'y':1,'rgb':[255,255,255]}],since=123,timeout=0)
        self.assertFalse(matched)
        video.latest_rgba=bytes((255,255,255,255))*(720*1280)
        self.assertEqual(Image.open(io.BytesIO(evidence())).getpixel((1,1)),(10,20,30,255))

    def test_stale_raw_checkpoint_refuses_without_control_or_gpu_fallback(self):
        video=NvencVideo();video.latest_rgba=b'x';video.latest_source_at=123
        with self.assertRaisesRegex(InterruptedError,'No fresh video frame'):
            video.pixel_checkpoint([{'x':1,'y':1,'rgb':[0,0,0]}],since=124,timeout=0)

    def test_change_reports_actual_source_timestamp_and_strided_region(self):
        video=NvencVideo();video.latest_rgba=bytes((0,0,0,255))*(720*1280);video.latest_source_at=1
        observer=video.observe_pixels(8,520,timeout=1)
        self.assertEqual(next(observer)['pts'],1000000)
        raw=bytearray(video.latest_rgba)
        for y in range(520,552):raw[(y*720+8)*4:(y*720+40)*4]=bytes((255,0,0,255))*32
        with video.condition:
            video.latest_rgba=bytes(raw);video.latest_source_at=2;video.condition.notify_all()
        event=next(observer)
        self.assertEqual(event['pts'],2000000)
        self.assertEqual(event['changedPixels'],1024)
        self.assertEqual(event['pixel'],[255,0,0,255])

    def test_marker_center_rejects_unrelated_sky_changes(self):
        baseline=bytearray(4096);baseline[2112:2115]=bytes((171,140,85))
        unrelated=bytearray(baseline);unrelated[2112:2115]=bytes((190,140,85))
        marker=bytearray(baseline);marker[2112:2115]=bytes((219,205,182))
        self.assertFalse(NvencVideo.marker_center_matches(baseline,unrelated))
        self.assertTrue(NvencVideo.marker_center_matches(baseline,marker))

    def test_marker_onset_accepts_partial_opacity_and_rejects_uniform_cloud(self):
        baseline=bytes((171,140,85,255))*1024
        early=bytearray(baseline);early[2112:2115]=bytes((179,152,102))
        cloud=bytes((179,152,102,255))*1024
        self.assertTrue(NvencVideo.marker_center_matches(baseline,early))
        self.assertFalse(NvencVideo.marker_center_matches(baseline,cloud))

    def test_observer_rejects_coordinates_outside_full_resolution(self):
        for x,y in [(-1,0),(689,0),(0,1249)]:
            with self.assertRaises(ValueError):next(NvencVideo().observe_pixels(x,y))

if __name__=='__main__':unittest.main()
