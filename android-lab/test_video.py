import unittest
import struct
from unittest.mock import Mock,patch
from video import Video

class VideoControlTests(unittest.TestCase):
    def test_scaled_stream_preserves_screenshot_coordinates_and_release(self):
        video=Video();video.width=540;video.height=960;video.info=b'x';video.control=Mock()
        with patch.dict('os.environ',{'LAB_WIDTH':'720','LAB_HEIGHT':'1280'}):
            video.touch(0,360,640);video.release_touches()
        packets=[struct.unpack('>BBQIIHHHII',call.args[0]) for call in video.control.sendall.call_args_list]
        self.assertEqual(packets[0][1:8],(0,0,270,480,540,960,65535))
        self.assertEqual(packets[1][1:8],(1,0,270,480,540,960,0))
        self.assertFalse(video.touches)

if __name__=='__main__':unittest.main()
