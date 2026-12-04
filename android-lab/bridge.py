"""Private Android lab viewer and bounded MCP tools. Never targets host ADB.

Runs in the Android container's network namespace using the SAME adb binary.
The only selectable Android serial is emulator-5554; no shell passthrough.
"""
import base64
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import struct
import statistics
import subprocess
import threading
import time
from urllib.request import urlopen
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
from video import Video
from macros import Macros,STEP_SCHEMA,number
from accounts import Accounts,LabReplica

SERIAL = os.environ.get('ANDROID_SERIAL', 'emulator-5554')
if SERIAL != 'emulator-5554':
    raise RuntimeError('This bridge only supports its isolated emulator-5554')
TOKEN = secrets.token_urlsafe(32)
ROOT = Path(__file__).resolve().parent
INPUT_LOCK = threading.Lock()
FRAME_LOCK = threading.Lock()
FRAME = b''
FRAME_AT = 0.0
FRAME_ERROR = 'Waiting for Android'
PAUSED = False
MANUAL_TOUCH_AT = 0.0
MANUAL_TOUCH_OWNER = None
APP_RUNNING = None
APP_PID = None
GRAPHICS_MODE = 'unknown'
NATIVE_DIAGNOSTICS = {'mode':'waiting','pid':None}
if os.environ.get('LAB_VIDEO_BACKEND')=='nvenc':
    from nvenc import NvencVideo
    VIDEO = NvencVideo()
else:
    VIDEO = Video()
READY = threading.Event()
STARTUP_ERROR = 'Waiting for Android and replica'
DISPLAY_WIDTH=int(os.environ.get('LAB_WIDTH','720'))
DISPLAY_HEIGHT=int(os.environ.get('LAB_HEIGHT','1280'))
DISPLAY_DENSITY=int(os.environ.get('LAB_DENSITY','320'))
if (DISPLAY_WIDTH,DISPLAY_HEIGHT,DISPLAY_DENSITY) not in ((360,640,160),(540,960,240),(720,1280,320)):
    raise RuntimeError('Unsupported lab display profile')
RENDER_FPS = None
RENDER_SAMPLE_AT = 0


def viewer(mcp=False):
    html=(ROOT/'viewer.html').read_text(encoding='utf-8')
    scripts='\n'.join((ROOT/name).read_text(encoding='utf-8') for name in ('stream.js','viewer.js','accounts-viewer.js'))
    return html.replace('__UI_SCRIPTS__',scripts).replace('__TOKEN__','' if mcp else TOKEN).replace('__MCP_MODE__','true' if mcp else 'false')


def marker_state(setting,runtime_dump):
    enabled=setting.strip()==b'1'
    values={line.strip().split(':',1)[1].strip().lower() for line in runtime_dump.decode(errors='replace').splitlines() if line.strip().startswith('Show Touches:')}
    live=next(iter(values))=='true' if len(values)==1 and values<= {'true','false'} else None
    return {'enabled':enabled,'runtimeEnabled':live,'settled':live is not None and enabled==live}


def render_metrics():
    global RENDER_FPS,RENDER_SAMPLE_AT
    layer='SurfaceView - com.vshower.prd_sr.instrumented/com.vshower.instrumented.InstrumentedActivity#0'
    while True:
        try:
            raw=adb('shell',"dumpsys SurfaceFlinger --latency '"+layer+"'; cat /proc/uptime",timeout=4).decode()
            lines=raw.splitlines()
            uptime=float(lines[-1].split()[0])
            stamps=sorted({int(row.split()[1]) for row in lines[1:-1]
                if len(row.split())==3 and 0<int(row.split()[1])<2**62})
            intervals=[(b-a)/1e9 for a,b in zip(stamps,stamps[1:]) if b>a]
            RENDER_FPS=round(1/statistics.mean(intervals),1) if intervals and uptime-stamps[-1]/1e9<3 else None
            RENDER_SAMPLE_AT=time.monotonic()
        except Exception:
            RENDER_FPS=None
        time.sleep(5)


def initialize_device():
    global STARTUP_ERROR, GRAPHICS_MODE
    while not READY.is_set():
        try:
            if adb('shell','getprop','sys.boot_completed',timeout=4).strip()!=b'1':
                time.sleep(2)
                continue
            target=f'{DISPLAY_WIDTH}x{DISPLAY_HEIGHT}'
            if ('Override size: '+target).encode() not in adb('shell','wm','size'):
                adb('shell','wm','size',target)
            if ('Override density: '+str(DISPLAY_DENSITY)).encode() not in adb('shell','wm','density'):
                adb('shell','wm','density',str(DISPLAY_DENSITY))
            # Build the immutable resource snapshot before native curl timeouts
            # and login/reference calls begin competing with inventory creation.
            with urlopen('http://127.0.0.1:8080/reslist_'+os.environ.get('LAB_RESOURCE_STAMP','1634683')+'.list',timeout=30) as response:
                manifest = response.read()
            if not manifest.startswith((os.environ.get('LAB_RESOURCE_STAMP','1634683')+'\n'+os.environ.get('LAB_RESOURCE_PACKAGES','139')+'\n').encode()):
                raise RuntimeError('Unexpected lab resource profile')
            from graphics_mode import HASHES
            driver_sha=adb('shell','sha256sum','/vendor/lib/libGLESv2_enc.so').decode().split()[0]
            GRAPHICS_MODE=next((mode for mode,sha in HASHES.items() if sha==driver_sha),'unknown')
            STARTUP_ERROR = ''
            READY.set()
            VIDEO.start()
        except Exception as error:
            STARTUP_ERROR = str(error)[:180]
            time.sleep(2)


def adb(*args, timeout=8):
    # Never let a bridge client become the owner of the shared ADB daemon.
    # Android starts it before QEMU; a bridge restart must not kill discovery.
    with socket.create_connection(('127.0.0.1',5037),timeout=1):pass
    return subprocess.run(['adb', '-s', SERIAL, *args], capture_output=True,
                          check=True, timeout=timeout).stdout


def fresh_frame():
    global FRAME, FRAME_AT, FRAME_ERROR
    data=VIDEO.png_frame() if hasattr(VIDEO,'png_frame') and VIDEO.status()['connected'] else None
    if data is None:data = adb('exec-out','screencap','-p',timeout=5)
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('Android has not returned a PNG frame')
    with FRAME_LOCK:
        FRAME,FRAME_AT,FRAME_ERROR=data,time.monotonic(),''
    return data


def capture():
    global FRAME_ERROR, APP_RUNNING, APP_PID
    next_app_check = 0
    while True:
        try:
            # Video already provides screen delivery; screenshots are on demand.
            # Repeated PNG readbacks synchronously stall the same graphics path.
            if not VIDEO.status()['connected']:
                fresh_frame()
            if time.monotonic() >= next_app_check:
                try:
                    pids=adb('shell','pidof','com.vshower.prd_sr.instrumented',timeout=3).decode().split()
                    APP_PID=pids[0] if len(pids)==1 and pids[0].isdigit() else None
                    APP_RUNNING=bool(APP_PID)
                except Exception:
                    APP_RUNNING = False
                    APP_PID = None
                next_app_check = time.monotonic()+1
        except Exception as error:
            with FRAME_LOCK:
                FRAME_ERROR = str(error)[:220]
        time.sleep(1 if VIDEO.status()['connected'] else .5)


def configure_native_playback():
    global NATIVE_DIAGNOSTICS
    configured=None
    retry_at=0
    while True:
        pid,mode=APP_PID,GRAPHICS_MODE
        if not pid or not READY.is_set():
            NATIVE_DIAGNOSTICS={'mode':'waiting','pid':pid}
            time.sleep(1);continue
        if mode!='fast':
            NATIVE_DIAGNOSTICS={'mode':'strict','pid':pid,'backgroundTelemetry':'default'}
            configured=(pid,mode)
        elif configured!=(pid,mode) and time.monotonic()>=retry_at:
            NATIVE_DIAGNOSTICS={'mode':'configuring-fast','pid':pid}
            try:
                use_jdwp=os.environ.get('LAB_USE_JDWP_QUIET','1')=='1'
                if use_jdwp:
                    adb('forward','tcp:18701','jdwp:'+pid,timeout=5)
                    result=subprocess.run(['java','-Xmx64m','--add-modules','jdk.jdi','-cp','/opt/lab',
                        'NativeLogLevel','2','quiet'],capture_output=True,timeout=30)
                    if result.returncode:raise RuntimeError((result.stdout+result.stderr).decode(errors='replace')[-500:])
                from native_logging import configure
                def write_diagnostic_byte(target,address,data):
                    command=['adb','-s',SERIAL,'exec-in','su','0','dd',f'of=/proc/{target}/mem',
                             'bs=1',f'seek={address}','count=1','conv=notrunc']
                    subprocess.run(command,input=data,capture_output=True,check=True,timeout=5)
                configure(adb,write_diagnostic_byte,pid,2)
                adb('shell','setprop','log.tag.RANN','W')
                NATIVE_DIAGNOSTICS={'mode':'fast','pid':pid,'backgroundTelemetry':False if use_jdwp else 'default-no-debugger','jdwpUsed':use_jdwp,'nativeLogLevel':2}
                configured=(pid,mode)
            except Exception as error:
                NATIVE_DIAGNOSTICS={'mode':'fast-pending','pid':pid,'error':str(error)[:500]}
                retry_at=time.monotonic()+10
        time.sleep(1)


def status():
    with FRAME_LOCK:
        width, height = struct.unpack('>II', FRAME[16:24]) if FRAME else (0, 0)
        video = VIDEO.status()
        if video['connected']:width,height=DISPLAY_WIDTH,DISPLAY_HEIGHT
        return dict(serial=SERIAL, width=width, height=height, inputPaused=PAUSED, manualTouchActive=bool(MANUAL_TOUCH_AT),
                    appRunning=APP_RUNNING, appPid=APP_PID, graphicsMode=GRAPHICS_MODE,
                    accountManager=ACCOUNT_MANAGER.brief() if ACCOUNT_MANAGER else None,
                    nativeDiagnostics=NATIVE_DIAGNOSTICS,
                    video=video,
                    ready=READY.is_set(), startupError=STARTUP_ERROR,
                    renderFps=RENDER_FPS, renderSampleAge=round(time.monotonic()-RENDER_SAMPLE_AT,1) if RENDER_SAMPLE_AT else None,
                    frameAge=video.get('frameAge') if video['connected'] else round(time.monotonic()-FRAME_AT,2) if FRAME else None,
                    screenshotAge=round(time.monotonic()-FRAME_AT,2) if FRAME else None,
                    error=FRAME_ERROR, connected=video['connected'] or bool(FRAME) and time.monotonic()-FRAME_AT < 5)


def integer(args, key, lo, hi):
    value = args.get(key)
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f'{key} must be an integer from {lo} to {hi}')
    return str(value)


def action(args, owner=None):
    global PAUSED, MANUAL_TOUCH_AT, MANUAL_TOUCH_OWNER
    kind = args.get('action')
    if kind=='pause':
        PAUSED=True
        MANUAL_TOUCH_AT=0
        MANUAL_TOUCH_OWNER=None
        MACROS.cancel()
        VIDEO.release_touches()
        return status()
    active=MACROS.active()
    if active and owner!=active and kind!='resume':
        raise ValueError('A sequence owns Android input. Cancel it or stop inputs first.')
    with INPUT_LOCK:
        if ACCOUNT_MANAGER and ACCOUNT_MANAGER.busy and kind not in ('pause','resume'):
            raise ValueError('An account is reloading. Wait for the account operation to finish.')
        if kind == 'pause':
            PAUSED = True
            return status()
        if kind == 'resume':
            PAUSED = False
            return status()
        if PAUSED:
            raise ValueError('Input is stopped. Enable controls to continue.')
        # Live control must not wait for PNG encoding under FRAME_LOCK.
        state = dict(connected=VIDEO.status()['connected'],width=DISPLAY_WIDTH,height=DISPLAY_HEIGHT) if kind=='touch' else status()
        if not state['connected']:
            raise ValueError('No fresh Android screen. Wait for reconnection.')
        if MANUAL_TOUCH_AT and kind!='touch':raise ValueError('Release the live pointer first')
        if kind == 'touch':
            phase=args.get('phase')
            if phase not in ('down','move','up'):raise ValueError('Unsupported touch phase')
            x=int(integer(args,'x',0,state['width']-1))
            y=int(integer(args,'y',0,state['height']-1))
            if not VIDEO.status()['connected']:raise ValueError('Live touch requires Android video control')
            if MANUAL_TOUCH_AT and MANUAL_TOUCH_OWNER!=owner:raise ValueError('Another viewer owns the live pointer')
            if phase=='down' and MANUAL_TOUCH_AT:raise ValueError('A pointer is already held')
            if phase=='move' and not MANUAL_TOUCH_AT:raise ValueError('No pointer is held')
            if phase!='up':MANUAL_TOUCH_AT=time.monotonic();MANUAL_TOUCH_OWNER=owner
            VIDEO.touch({'down':0,'move':2,'up':1}[phase],x,y)
            if phase=='up':MANUAL_TOUCH_AT=0;MANUAL_TOUCH_OWNER=None
        elif kind in ('tap', 'swipe'):
            x = integer(args, 'x', 0, state['width']-1)
            y = integer(args, 'y', 0, state['height']-1)
            if kind == 'tap':
                if VIDEO.status()['connected']:
                    VIDEO.touch(0,int(x),int(y))
                    try:time.sleep(.035)
                    finally:VIDEO.touch(1,int(x),int(y))
                else:
                    adb('shell', 'input', 'tap', x, y)
            else:
                x2 = integer(args, 'x2', 0, state['width']-1)
                y2 = integer(args, 'y2', 0, state['height']-1)
                duration = integer(args, 'duration', 50, 1500)
                hold_ms = number(args.get('hold_ms',0),0,1500,'hold_ms')
                if VIDEO.status()['connected']:
                    VIDEO.touch(0,int(x),int(y))
                    started=time.monotonic()
                    seconds=int(duration)/1000
                    while True:
                        if PAUSED or owner and MACROS.cancel_event.is_set():
                            VIDEO.touch(1,int(x),int(y))
                            raise InterruptedError('Gesture cancelled')
                        now=time.monotonic()
                        fraction=min(1,(now-started)/seconds)
                        VIDEO.touch(2,round(int(x)+(int(x2)-int(x))*fraction),
                                    round(int(y)+(int(y2)-int(y))*fraction))
                        if fraction>=1:break
                        now=time.monotonic()
                        next_tick=started+(int((now-started)/.008)+1)*.008
                        time.sleep(max(0,min(started+seconds,next_tick)-now))
                    if hold_ms:
                        deadline=time.monotonic()+hold_ms/1000
                        while time.monotonic()<deadline:
                            if PAUSED or owner and MACROS.cancel_event.is_set():
                                VIDEO.touch(1,int(x2),int(y2))
                                raise InterruptedError('Gesture cancelled')
                            time.sleep(max(0,min(.008,deadline-time.monotonic())))
                    VIDEO.touch(1,int(x2),int(y2))
                else:
                    if hold_ms:
                        raise ValueError('Swipe hold requires Android video control')
                    adb('shell', 'input', 'swipe', x, y, x2, y2, duration)
        elif kind == 'key':
            keys = {'back': '4', 'home': '3', 'overview': '187'}
            if args.get('key') not in keys:
                raise ValueError('Unsupported key')
            if VIDEO.status()['connected']:
                VIDEO.key(int(keys[args['key']]))
            else:
                adb('shell', 'input', 'keyevent', keys[args['key']])
        elif kind == 'launch':
            if not READY.is_set():
                raise ValueError('Android or replica is still preparing. Please wait.')
            adb('shell', 'am', 'start', '-n',
                'com.vshower.prd_sr.instrumented/com.vshower.instrumented.InstrumentedActivity')
        else:
            raise ValueError('Unsupported action')
        return {'accepted': True, 'serial': SERIAL}


MACRO_DIR=Path(os.environ.get('MACRO_DIR',str(ROOT.parent/'local/android-lab/macro-data')))
MACROS=Macros(action,status,fresh_frame,MACRO_DIR,pixel_check=getattr(VIDEO,'pixel_checkpoint',None) if os.environ.get('LAB_RAW_PIXEL_CHECKPOINTS','1')=='1' else None,
              stream=VIDEO if type(VIDEO) is Video else None)
ACCOUNT_MANAGER=Accounts(MACRO_DIR/'accounts',LabReplica('/lab-server/state.json'),allow_launch=lambda:not PAUSED) if os.environ.get('LAB_ACCOUNTS')=='1' else None


def account_request(action_name,args):
    if not ACCOUNT_MANAGER:raise ValueError('Account management is not enabled in this lab')
    if action_name=='list':return ACCOUNT_MANAGER.public()
    with INPUT_LOCK:
        if PAUSED:raise ValueError('Input is stopped. Enable controls before changing accounts.')
        if MACROS.active() or MANUAL_TOUCH_AT:raise ValueError('Finish or cancel the sequence and release the pointer before changing accounts')
        return ACCOUNT_MANAGER.start(action_name,args)


def tool_result(name, args):
    account_tools={'android_accounts':'list','android_account_create':'create','android_account_switch':'switch','android_account_logout':'logout'}
    if name in account_tools:
        return {'content':[{'type':'text','text':json.dumps(account_request(account_tools[name],args))}]}
    if name=='android_sequence':
        with INPUT_LOCK:
            if ACCOUNT_MANAGER and ACCOUNT_MANAGER.busy:raise ValueError('Wait for the account operation to finish')
            return {'content':[{'type':'text','text':json.dumps(MACROS.start(args['steps']))}]}
    if name=='android_sequence_status':
        return {'content':[{'type':'text','text':json.dumps(MACROS.snapshot(args.get('id')))}]}
    if name=='android_cancel_sequence':
        return {'content':[{'type':'text','text':json.dumps(MACROS.cancel())}]}
    if name == 'android_status':
        return {'content': [{'type': 'text', 'text': json.dumps(status())}]}
    if name == 'android_screen':
        if not status()['connected']:
            raise ValueError('No fresh Android screen')
        data = base64.b64encode(fresh_frame()).decode()
        return {'content': [{'type': 'image', 'mimeType': 'image/png', 'data': data}]}
    if name == 'android_input':
        return {'content': [{'type': 'text', 'text': json.dumps(action(args))}]}
    if name == 'open_android':
        return {'content': [{'type': 'text', 'text': 'Open http://127.0.0.1:18081/ in the Codex browser sidebar.'}],
                'structuredContent': status(), '_meta': {'ui': {'resourceUri': 'ui://blustone/android.html'}}}
    raise ValueError('Unknown tool')


def rpc(message):
    method = message.get('method')
    params = message.get('params', {})
    if method == 'initialize':
        return {'protocolVersion': '2024-11-05', 'capabilities': {'tools': {}, 'resources': {}},
                'serverInfo': {'name': 'blustone-android-lab', 'version': '0.2.0'}}
    if method == 'ping':
        return {}
    if method == 'tools/list':
        empty = {'type': 'object', 'properties': {}, 'additionalProperties': False}
        tools = [dict(name=n, description=d, inputSchema=empty, annotations={'readOnlyHint': True}) for n,d in [
            ('android_status', 'Read isolated Docker Android connection and frame status.'),
            ('android_screen', 'Capture the isolated Docker Android screen. Never captures the Windows desktop.'),
            ('open_android', 'Show the isolated Android viewer. Prefer the browser sidebar URL in local Codex.')]]
        tools[-1]['_meta'] = {'ui': {'resourceUri': 'ui://blustone/android.html'}}
        tools.append(dict(name='android_input', description='Tap, swipe, Back/Home/Overview, open Blustone, or stop/enable inputs in isolated Docker Android only.',
            inputSchema={'type': 'object', 'required': ['action'], 'properties': {
                'action': {'enum': ['tap','swipe','key','pause','resume','launch','touch']},
                **{k: {'type': 'integer'} for k in ('x','y','x2','y2','duration','hold_ms')},
                'phase': {'enum':['down','move','up']},
                'key': {'enum': ['back','home','overview']}}, 'additionalProperties': False},
            annotations={'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}))
        tools.extend([
            dict(name='android_sequence',description='Run an asynchronous Android-only macro. Steps: tap(x,y,repeat,interval_ms), swipe(x,y,x2,y2,duration,hold_ms optional), key(key), wait(ms), wait_for(check,timeout_ms,poll_ms), capture(label). Optional check:[{x,y,rgb:[r,g,b],tolerance}] is evaluated before every repeated action. One owner, up to100 steps/500 controls/120seconds. Returns an ID; inspect status or cancel.',
                 inputSchema={'type':'object','required':['steps'],'properties':{'steps':{'type':'array','minItems':1,'maxItems':100,'items':STEP_SCHEMA}},'additionalProperties':False},annotations={'readOnlyHint':False,'destructiveHint':False,'openWorldHint':False}),
            dict(name='android_sequence_status',description='Read macro progress, result and private capture URLs. Poll by ID; completed jobs persist.',inputSchema={'type':'object','properties':{'id':{'type':'string','pattern':'^[0-9a-f]{32}$'}},'additionalProperties':False},annotations={'readOnlyHint':True}),
            dict(name='android_cancel_sequence',description='Cancel the active macro; no further steps will run. Does not pause gameplay.',inputSchema=empty,annotations={'readOnlyHint':False,'destructiveHint':False,'openWorldHint':False})])
        if ACCOUNT_MANAGER:
            for name,description,properties,required in [
                ('android_accounts','List saved lab accounts, their independent progress and the latest asynchronous account operation. No credentials are returned.',{},[]),
                ('android_account_create','Register a fresh named local guest account and reload the game into it. Returns an operation ID; poll android_accounts until busy=false. Existing accounts and downloaded art are preserved.',{'name':{'type':'string','minLength':1,'maxLength':40}},['name']),
                ('android_account_switch','Save the current account client state, restore another saved account and reload the game. Refuses active battles. Poll android_accounts for completion.',{'account_id':{'type':'string','pattern':'^[0-9a-f]{32}$'}},['account_id']),
                ('android_account_logout','Save the current account and reload the local login screen. Does not delete, unregister or unbind the account. Poll android_accounts for completion.',{},[])]:
                tools.append(dict(name=name,description=description,inputSchema={'type':'object','properties':properties,'required':required,'additionalProperties':False},
                    annotations={'readOnlyHint':name=='android_accounts','destructiveHint':False,'openWorldHint':False}))
        return {'tools': tools}
    if method == 'tools/call':
        try:
            return tool_result(params['name'], params.get('arguments', {}))
        except Exception as error:
            return {'isError': True, 'content': [{'type': 'text', 'text': str(error)}]}
    if method == 'resources/list':
        return {'resources': [{'uri': 'ui://blustone/android.html', 'name': 'Android viewer', 'mimeType': 'text/html;profile=mcp-app'}]}
    if method == 'resources/read' and params.get('uri') == 'ui://blustone/android.html':
        return {'contents': [{'uri': params['uri'], 'mimeType': 'text/html;profile=mcp-app',
            'text': viewer(mcp=True),
            '_meta': {'ui': {'prefersBorder': True},
                      'openai/widgetDescription': 'Live isolated Docker Android screen and touch controls.',
                      'openai/ui': {'availableDisplayModes': ['inline', 'fullscreen', 'pip']}}}]}
    raise ValueError('Unsupported MCP method')


class Handler(BaseHTTPRequestHandler):
    disable_nagle_algorithm = True
    def log_message(self, *_):
        pass

    def send(self, code, data, content_type='application/json'):
        if isinstance(data, (dict, list)):
            data = json.dumps(data).encode()
        if isinstance(data, str):
            data = data.encode()
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def websocket_control(self):
        global MANUAL_TOUCH_AT,MANUAL_TOUCH_OWNER
        from control_socket import accept_key,receive,send
        try:
            if self.headers.get('Origin')!='http://'+self.headers.get('Host',''):raise ValueError('Same-origin control only')
            if self.headers.get('Upgrade','').lower()!='websocket':raise ValueError('WebSocket upgrade required')
            if self.headers.get('Sec-WebSocket-Version')!='13':raise ValueError('Unsupported WebSocket version')
            accepted=accept_key(self.headers.get('Sec-WebSocket-Key',''))
        except ValueError as error:
            self.send(400,{'error':str(error)});return
        self.protocol_version='HTTP/1.1'
        self.send_response(101);self.send_header('Upgrade','websocket');self.send_header('Connection','Upgrade')
        self.send_header('Sec-WebSocket-Accept',accepted);self.end_headers();self.wfile.flush()
        self.close_connection=True;owner=object()
        try:
            self.connection.settimeout(5)
            opcode,payload=receive(self.rfile);auth=json.loads(payload)
            if opcode!=1 or not isinstance(auth,dict) or auth.get('type')!='auth' or not secrets.compare_digest(str(auth.get('token','')),TOKEN):
                send(self.wfile,{'type':'unauthorized'});return
            self.connection.settimeout(60);send(self.wfile,{'type':'ready'})
            while True:
                opcode,payload=receive(self.rfile)
                if opcode==8:send(self.wfile,b'',8);return
                if opcode==9:send(self.wfile,payload,10);continue
                if opcode!=1:raise ValueError('Text control messages required')
                message=json.loads(payload)
                if not isinstance(message,dict):raise ValueError('Object control message required')
                if message.get('type')=='ping':send(self.wfile,{'type':'pong'});continue
                identifier=message.get('id')
                if type(identifier) is not int or not 0<=identifier<2**31:raise ValueError('Invalid control identifier')
                try:
                    arguments=message.get('args',{})
                    if not isinstance(arguments,dict):raise ValueError('Object touch arguments required')
                    if arguments.get('action')!='touch':raise ValueError('Only live touches use this connection')
                    received_us=round(time.monotonic()*1e6)
                    action(arguments,owner=owner)
                    send(self.wfile,{'id':identifier,'ok':True,'receivedUs':received_us,'completedUs':round(time.monotonic()*1e6)})
                except Exception as error:
                    with INPUT_LOCK:
                        if MANUAL_TOUCH_OWNER is owner:
                            VIDEO.release_touches();MANUAL_TOUCH_AT=0;MANUAL_TOUCH_OWNER=None
                    send(self.wfile,{'id':identifier,'error':str(error)[:220]})
        except (OSError,EOFError,ValueError,TypeError):pass
        finally:
            with INPUT_LOCK:
                if MANUAL_TOUCH_AT and MANUAL_TOUCH_OWNER is owner:
                    VIDEO.release_touches();MANUAL_TOUCH_AT=0;MANUAL_TOUCH_OWNER=None

    def do_GET(self):
        if urlparse('http://'+self.headers.get('Host','')).hostname not in ('127.0.0.1','localhost'):
            self.send(403, {'error': 'Loopback viewer only'})
            return
        route = urlparse(self.path).path
        if route == '/':
            self.send(200,viewer(),'text/html; charset=utf-8')
        elif route == '/api/status':
            self.send(200, status())
        elif route == '/control':
            self.websocket_control()
        elif route == '/api/marker-status':
            try:self.send(200,marker_state(adb('shell','settings','get','system','show_touches',timeout=4),adb('shell','dumpsys','input',timeout=4)))
            except Exception as error:self.send(503,{'error':str(error)[:150]})
        elif route == '/api/response-probe':
            try:
                query=parse_qs(urlparse(self.path).query)
                x=int(query['x'][0]);y=int(query['y'][0]);marker=query.get('marker',[''])[0]
                if marker not in ('','touch'):raise ValueError('Unknown pixel probe')
                if not 0<=x<=688 or not 0<=y<=1248:raise ValueError('Invalid probe region')
                if not hasattr(VIDEO,'observe_pixels'):raise ValueError('Probe requires framebuffer capture')
            except (KeyError,ValueError) as error:
                self.send(400,{'error':str(error)});return
            self.send_response(200)
            self.send_header('Content-Type','application/x-ndjson')
            self.send_header('Cache-Control','no-store')
            self.send_header('Connection','close');self.end_headers()
            try:
                for event in VIDEO.observe_pixels(x,y,marker=marker=='touch'):
                    event['inputActive']=bool(MANUAL_TOUCH_AT)
                    self.wfile.write((json.dumps(event)+'\n').encode());self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError):pass
            except Exception:pass
        elif route == '/api/clock':
            self.send(200,{'monotonicUs':int(time.monotonic()*1000000)})
        elif route == '/api/session':
            self.send(200, {'token': TOKEN})
        elif route == '/frame.png':
            try:
                self.send(200,fresh_frame(),'image/png')
            except Exception as error:
                self.send(503,{'error':str(error)[:180]})
        elif route == '/video':
            if not VIDEO.status()['connected']:
                self.send(503, {'error': 'Video is starting'})
                return
            self.send_response(200)
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Cache-Control','no-store')
            self.send_header('Connection','close')
            self.end_headers()
            try:
                VIDEO.stream(self.wfile)
            except (OSError,RuntimeError):
                pass
        elif route == '/stream.mjpg':
            self.send_response(200)
            self.send_header('Content-Type','multipart/x-mixed-replace; boundary=frame')
            self.send_header('Cache-Control','no-store')
            self.send_header('Connection','close')
            self.end_headers()
            try:
                VIDEO.mjpeg(self.wfile)
            except OSError:
                pass
        elif route == '/direct':
            self.send(200,(ROOT/'direct.html').read_text(),'text/html; charset=utf-8')
        elif route.startswith('/captures/'):
            import re
            match=re.fullmatch(r'/captures/([0-9a-f]{32})/([0-9]{3}-[a-zA-Z0-9_-]{1,40}\.png)',route)
            path=MACRO_DIR/match[1]/match[2] if match else None
            if path and path.is_file():self.send(200,path.read_bytes(),'image/png')
            else:self.send(404,{'error':'Capture not found'})
        else:
            self.send(404, {'error': 'Not found'})

    def do_POST(self):
        # No CORS, only same-origin UI and explicitly authenticated local clients.
        if urlparse('http://'+self.headers.get('Host','')).hostname not in ('127.0.0.1','localhost'):
            self.send(403, {'error': 'Loopback viewer only'})
            return
        if self.headers.get('X-Lab-Token') != TOKEN:
            self.send(403, {'error': 'Invalid viewer session'})
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 16384:
                raise ValueError('Invalid request length')
            data = json.loads(self.rfile.read(size))
            if self.path == '/api/input':
                self.send(200, action(data))
            elif self.path == '/api/accounts':
                if set(data)-{'action','name','account_id'}:raise ValueError('Unexpected account fields')
                self.send(200,account_request(data.get('action'),data))
            elif self.path == '/mcp':
                if 'id' not in data:
                    self.send(202, {})
                else:
                    self.send(200, {'jsonrpc': '2.0', 'id': data['id'], 'result': rpc(data)})
            else:
                self.send(404, {'error': 'Not found'})
        except Exception as error:
            self.send(400, {'error': str(error)[:300]})


def pointer_watchdog():
    global MANUAL_TOUCH_AT,MANUAL_TOUCH_OWNER
    while True:
        with INPUT_LOCK:
            if MANUAL_TOUCH_AT and time.monotonic()-MANUAL_TOUCH_AT>2:
                VIDEO.release_touches()
                MANUAL_TOUCH_AT=0
                MANUAL_TOUCH_OWNER=None
        time.sleep(.1)


if __name__ == '__main__':
    if not any(Path(p).is_file() for p in ('/.dockerenv','/run/.containerenv')) or ROOT!=Path('/lab'):
        raise RuntimeError('Run this bridge only inside the isolated Android lab container')
    def terminate(*_):
        MACROS.cancel()
        VIDEO.release_touches()
        raise SystemExit(0)
    signal.signal(signal.SIGTERM,terminate)
    signal.signal(signal.SIGINT,terminate)
    threading.Thread(target=initialize_device, daemon=True).start()
    threading.Thread(target=render_metrics, daemon=True).start()
    threading.Thread(target=capture, daemon=True).start()
    threading.Thread(target=pointer_watchdog, daemon=True).start()
    threading.Thread(target=configure_native_playback, daemon=True).start()
    print('Android lab viewer on :8081; isolated serial', SERIAL, flush=True)
    ThreadingHTTPServer(('0.0.0.0', 8081), Handler).serve_forever()
