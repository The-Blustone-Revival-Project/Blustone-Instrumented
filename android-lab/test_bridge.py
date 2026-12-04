import importlib.util
from pathlib import Path
import struct
import time
import unittest
import threading
import socket
import base64
from test_control_socket import client_frame
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('bridge', Path(__file__).with_name('bridge.py'))
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class InputBoundaryTests(unittest.TestCase):
    def test_marker_requires_runtime_and_setting_to_agree(self):
        self.assertEqual(bridge.marker_state(b'1\n',b'  Show Touches: false\n'),dict(enabled=True,runtimeEnabled=False,settled=False))
        self.assertEqual(bridge.marker_state(b'1\n',b'  Show Touches: true\n'),dict(enabled=True,runtimeEnabled=True,settled=True))
        self.assertEqual(bridge.marker_state(b'null\n',b'  Show Touches: false\n'),dict(enabled=False,runtimeEnabled=False,settled=True))
        self.assertFalse(bridge.marker_state(b'1\n',b'unknown')['settled'])

    def setUp(self):
        bridge.PAUSED = False
        bridge.FRAME = b'\x89PNG\r\n\x1a\n'+bytes(8)+struct.pack('>II', 1080, 1920)
        bridge.FRAME_AT = time.monotonic()
        bridge.FRAME_ERROR = ''

    @patch.object(bridge,'status',side_effect=AssertionError('Screenshot status lock must not gate live input'))
    @patch.object(bridge.VIDEO,'touch')
    @patch.object(bridge.VIDEO,'status',return_value={'connected':True})
    def test_live_pointer_does_not_wait_for_png_status(self,video_status,touch,status):
        bridge.MANUAL_TOUCH_AT=0;bridge.MANUAL_TOUCH_OWNER=None
        try:
            bridge.action(dict(action='touch',phase='down',x=719,y=1279))
            bridge.action(dict(action='touch',phase='up',x=719,y=1279))
            self.assertEqual(touch.call_count,2);status.assert_not_called()
        finally:bridge.MANUAL_TOUCH_AT=0;bridge.MANUAL_TOUCH_OWNER=None

    @patch.object(bridge.VIDEO,'release_touches')
    @patch.object(bridge.VIDEO,'touch')
    @patch.object(bridge.VIDEO,'status',return_value={'connected':True,'width':720,'height':1280})
    def test_live_pointer_owner_cannot_be_stolen(self,video_status,touch,release):
        bridge.MANUAL_TOUCH_AT=0;bridge.MANUAL_TOUCH_OWNER=None
        first,second=object(),object()
        try:
            bridge.action(dict(action='touch',phase='down',x=10,y=20),owner=first)
            for phase in ['move','up']:
                with self.assertRaises(ValueError):bridge.action(dict(action='touch',phase=phase,x=10,y=20),owner=second)
            self.assertEqual(touch.call_count,1)
            bridge.action(dict(action='touch',phase='up',x=10,y=20),owner=first)
            self.assertIsNone(bridge.MANUAL_TOUCH_OWNER)
        finally:bridge.MANUAL_TOUCH_AT=0;bridge.MANUAL_TOUCH_OWNER=None

    def test_no_debugger_trial_never_attaches_jdwp(self):
        old=bridge.NATIVE_DIAGNOSTICS
        try:
            with patch.dict(bridge.os.environ,{'LAB_USE_JDWP_QUIET':'0'}),patch.object(bridge,'APP_PID','123'),patch.object(bridge,'GRAPHICS_MODE','fast'),patch.object(bridge,'READY') as ready,patch('native_logging.configure') as configure,patch.object(bridge,'adb') as adb,patch.object(bridge.subprocess,'run') as run,patch.object(bridge.time,'sleep',side_effect=SystemExit):
                ready.is_set.return_value=True
                with self.assertRaises(SystemExit):bridge.configure_native_playback()
                configure.assert_called_once();run.assert_not_called()
                self.assertFalse(any(c.args[0]=='forward' for c in adb.call_args_list))
                self.assertEqual(bridge.NATIVE_DIAGNOSTICS['backgroundTelemetry'],'default-no-debugger')
                self.assertFalse(bridge.NATIVE_DIAGNOSTICS['jdwpUsed'])
        finally:bridge.NATIVE_DIAGNOSTICS=old

    @patch.object(bridge, 'adb')
    def test_invalid_inputs_never_reach_android(self, adb):
        for args in [dict(action='shell', command='anything'), dict(action='key',key='power'),
                     dict(action='tap',x=-1,y=1),dict(action='tap',x=1080,y=1),
                     dict(action='tap',x=True,y=1),dict(action='tap',x='1;id',y=1),
                     dict(action='swipe',x=1,y=1,x2=1,y2=1,duration=999999)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                bridge.action(args)
        adb.assert_not_called()

    @patch.object(bridge, 'adb')
    def test_stale_frames_and_stop_refuse_input(self, adb):
        bridge.FRAME_AT -= 10
        with self.assertRaises(ValueError):
            bridge.action(dict(action='tap',x=1,y=1))
        bridge.FRAME_AT = time.monotonic()
        bridge.action(dict(action='pause'))
        with self.assertRaises(ValueError):
            bridge.action(dict(action='tap',x=1,y=1))
        adb.assert_not_called()
        bridge.action(dict(action='resume'))
        bridge.action(dict(action='tap',x=23,y=42))
        adb.assert_called_once_with('shell','input','tap','23','42')

    @patch.object(bridge.socket, 'create_connection')
    @patch.object(bridge.subprocess, 'run')
    def test_adb_is_always_explicit_and_local(self, run, connection):
        bridge.adb('get-state')
        self.assertEqual(run.call_args.args[0], ['adb','-s','emulator-5554','get-state'])
        self.assertNotIn('shell',run.call_args.kwargs)
        connection.assert_called_once_with(('127.0.0.1',5037),timeout=1)

    @patch.object(bridge.subprocess,'run')
    @patch.object(bridge.socket,'create_connection',side_effect=ConnectionRefusedError)
    def test_bridge_does_not_start_an_adb_daemon(self, connection, run):
        with self.assertRaises(ConnectionRefusedError):bridge.adb('get-state')
        run.assert_not_called()

    @patch.object(bridge.VIDEO,'touch')
    @patch.object(bridge.VIDEO,'status',return_value={'connected':True,'width':540,'height':960})
    def test_live_touch_order_and_stopped_guard(self, video_status, touch):
        bridge.MANUAL_TOUCH_AT=0
        try:
            bridge.action(dict(action='touch',phase='down',x=23,y=42))
            self.assertTrue(bridge.status()['manualTouchActive'])
            with self.assertRaises(ValueError):bridge.action(dict(action='tap',x=23,y=42))
            bridge.action(dict(action='touch',phase='move',x=24,y=43))
            bridge.action(dict(action='touch',phase='up',x=24,y=43))
            self.assertEqual([call.args for call in touch.call_args_list],[(0,23,42),(2,24,43),(1,24,43)])
            self.assertFalse(bridge.status()['manualTouchActive'])
            with self.assertRaises(ValueError):bridge.action(dict(action='touch',phase='move',x=1,y=1))
            with self.assertRaises(ValueError):bridge.action(dict(action='touch',phase='invalid',x=1,y=1))
        finally:bridge.MANUAL_TOUCH_AT=0

    @patch.object(bridge,'fresh_frame',return_value=b'fresh-png')
    @patch.object(bridge,'status',return_value={'connected':True})
    def test_agent_screenshot_is_on_demand(self, status, fresh):
        import base64
        result=bridge.tool_result('android_screen',{})
        self.assertEqual(base64.b64decode(result['content'][0]['data']),b'fresh-png')
        fresh.assert_called_once_with()

    @patch.object(bridge.VIDEO,'status',return_value={'connected':True,'width':720,'height':1280})
    def test_swipe_deadline_absorbs_control_round_trip(self, video_status):
        class Clock:
            now=time.monotonic()
            def monotonic(self):return self.now
            def sleep(self,seconds):self.now+=seconds
        for hold_ms in (0, 800):
            with self.subTest(hold_ms=hold_ms):
                clock=Clock()
                sent=[]
                def touch(*args):
                    sent.append((clock.now,args))
                    clock.now+=.003
                started=clock.now
                with patch.object(bridge,'time',clock),patch.object(bridge.VIDEO,'touch',side_effect=touch):
                    bridge.action(dict(action='swipe',x=10,y=100,x2=600,y2=100,
                                       duration=1000,hold_ms=hold_ms))
                self.assertGreaterEqual(clock.now-started,1.0+hold_ms/1000)
                self.assertLess(clock.now-started,1.025+hold_ms/1000)
                self.assertEqual(sent[0][1],(0,10,100))
                self.assertEqual(sent[-2][1],(2,600,100))
                self.assertEqual(sent[-1][1],(1,600,100))
                self.assertGreaterEqual(sent[-1][0]-sent[-2][0],hold_ms/1000)


class HttpBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = bridge.ThreadingHTTPServer(('127.0.0.1', 0), bridge.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = 'http://127.0.0.1:'+str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    @patch.object(bridge, 'action')
    def test_post_without_viewer_token_is_refused(self, action):
        request = Request(self.base+'/api/input',data=b'{"action":"tap","x":1,"y":1}',
                          headers={'Content-Type':'application/json'})
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code,403)
        action.assert_not_called()

    def websocket(self,origin=None):
        connection=socket.create_connection(('127.0.0.1',self.server.server_port),timeout=2)
        stream=connection.makefile('rwb',buffering=0)
        host='127.0.0.1:'+str(self.server.server_port)
        request=('GET /control HTTP/1.1\r\nHost: '+host+'\r\nOrigin: '+(origin or self.base)+'\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n')
        stream.write(request.encode());status=stream.readline()
        while stream.readline()!=b'\r\n':pass
        return connection,stream,status

    @staticmethod
    def websocket_reply(stream):
        first,size=stream.read(2)
        if size==126:size=struct.unpack('>H',stream.read(2))[0]
        return json.loads(stream.read(size))

    @patch.object(bridge,'action')
    def test_websocket_authentication_and_ordered_touch_delivery(self,action):
        connection,stream,status=self.websocket()
        try:
            self.assertIn(b'101',status)
            stream.write(client_frame({'type':'auth','token':bridge.TOKEN}));self.assertEqual(self.websocket_reply(stream)['type'],'ready')
            for i,phase in enumerate(['down','move','up']):stream.write(client_frame({'id':i,'args':{'action':'touch','phase':phase,'x':10,'y':20}}))
            self.assertEqual([self.websocket_reply(stream)['id'] for _ in range(3)],[0,1,2])
            self.assertEqual([call.args[0]['phase'] for call in action.call_args_list],['down','move','up'])
        finally:stream.close();connection.close()

    @patch.object(bridge,'action')
    def test_websocket_wrong_token_and_origin_cannot_control_android(self,action):
        connection,stream,status=self.websocket()
        try:
            stream.write(client_frame({'type':'auth','token':'wrong'}));self.assertEqual(self.websocket_reply(stream)['type'],'unauthorized')
        finally:stream.close();connection.close()
        connection,stream,status=self.websocket(origin='http://untrusted.example')
        try:self.assertIn(b'400',status)
        finally:stream.close();connection.close()
        action.assert_not_called()

    @patch.object(bridge.VIDEO,'touch')
    @patch.object(bridge.VIDEO,'status',return_value={'connected':True,'width':720,'height':1280})
    def test_websocket_disconnect_releases_its_held_pointer(self,video_status,touch):
        bridge.PAUSED=False;bridge.MANUAL_TOUCH_AT=0;bridge.MANUAL_TOUCH_OWNER=None
        released=threading.Event()
        with patch.object(bridge.VIDEO,'release_touches',side_effect=released.set):
            connection,stream,status=self.websocket()
            try:
                stream.write(client_frame({'type':'auth','token':bridge.TOKEN}));self.websocket_reply(stream)
                stream.write(client_frame({'id':1,'args':{'action':'touch','phase':'down','x':10,'y':20}}));self.assertTrue(self.websocket_reply(stream)['ok'])
                self.assertTrue(bridge.MANUAL_TOUCH_AT)
                stream.write(client_frame(b'',opcode=8));self.assertEqual(stream.read(2),b'\x88\x00')
                self.assertTrue(released.wait(1));self.assertFalse(bridge.MANUAL_TOUCH_AT)
            finally:
                stream.close();connection.close();bridge.MANUAL_TOUCH_AT=0;bridge.MANUAL_TOUCH_OWNER=None

    def test_mcp_resource_stays_on_host_bridge(self):
        reply = bridge.rpc({'method':'resources/read','params':{'uri':'ui://blustone/android.html'}})
        html = reply['contents'][0]['text']
        self.assertIn('mcpMode=true',html)
        self.assertNotIn(bridge.TOKEN,html)
        self.assertIn("tool('android_screen')",html)

    def test_rebound_host_cannot_read_session(self):
        request = Request(self.base+'/',headers={'Host':'untrusted.example'})
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code,403)


if __name__ == '__main__':
    unittest.main()
