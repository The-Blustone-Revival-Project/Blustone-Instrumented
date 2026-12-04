"""Pinned scrcpy H.264/VP8 transport, shared by viewers; no host ADB access."""
from collections import deque
from contextlib import contextmanager
import socket
import os
import struct
import subprocess
import threading
import time

VERSION = '5.0.1'
SERIAL = 'emulator-5554'
PORT = 27184
CONFIG = 1 << 63
KEY = 1 << 62
PTS_MASK = KEY-1


def read_exact(sock, count):
    result = bytearray()
    while len(result) < count:
        part = sock.recv(count-len(result))
        if not part:
            raise EOFError('Android video socket closed')
        result.extend(part)
    return bytes(result)


class Video:
    def __init__(self):
        self.codec=os.environ.get('LAB_VIDEO_CODEC','h264')
        if self.codec not in ('h264','vp8'):raise ValueError('Unsupported lab video codec')
        self.max_size=int(os.environ.get('LAB_VIDEO_MAX_SIZE','960'))
        if self.max_size not in (640,960,1280):raise ValueError('Unsupported video size')
        self.condition = threading.Condition()
        self.packets = deque(maxlen=180)
        self.times = deque(maxlen=300)
        self.sequence = 0
        self.config = b''
        self.info = b''
        self.width = self.height = 0
        self.updated = 0
        self.error = 'Starting video'
        self.control = None
        self.control_lock = threading.Lock()
        self.frames = 0
        self.bytes = 0
        self.jpeg = b''
        self.jpeg_sequence = 0
        self.jpeg_times = deque(maxlen=300)
        self.touches = {}
        self.jpeg_clients = 0
        self.reset_at = 0

    def reset_encoder(self):
        with self.control_lock:
            if self.control and time.monotonic()-self.reset_at>.5:
                self.control.sendall(b'\x11')  # pinned scrcpy5 TYPE_RESET_VIDEO
                self.reset_at=time.monotonic()

    def start_compatibility_encoder(self):
        log=open('/tmp/lab-ffmpeg.log','ab',buffering=0)
        process=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error',
            '-fflags','nobuffer','-flags','low_delay','-probesize','32','-analyzeduration','0',
            '-threads','2','-r','60','-f','h264' if self.codec=='h264' else 'ivf','-i','pipe:0','-an',
            '-vf','setpts=N/(60*TB)','-fps_mode','passthrough','-threads','2','-q:v','5',
            '-f','image2pipe','-vcodec','mjpeg','pipe:1'],stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=log,bufsize=0)
        log.close()
        threading.Thread(target=self.jpeg_reader,args=(process,),daemon=True).start()
        return process

    def jpeg_reader(self, process):
        buffer = bytearray()
        while True:
            data = process.stdout.read(16384)
            if not data:
                return
            buffer.extend(data)
            while True:
                start = buffer.find(b'\xff\xd8')
                end = buffer.find(b'\xff\xd9',max(0,start))
                if start<0 or end<0:
                    if len(buffer)>8*1024*1024:
                        return
                    break
                jpeg = bytes(buffer[start:end+2])
                del buffer[:end+2]
                with self.condition:
                    self.jpeg = jpeg
                    self.jpeg_sequence += 1
                    self.jpeg_times.append(time.monotonic())
                    self.condition.notify_all()

    def status(self):
        with self.condition:
            now = time.monotonic()
            samples = [t for t in self.times if now-t < 10]
            fps = (len(samples)-1)/(samples[-1]-samples[0]) if len(samples)>1 else 0
            jpeg_samples = [t for t in self.jpeg_times if now-t<10]
            jpeg_fps = (len(jpeg_samples)-1)/(jpeg_samples[-1]-jpeg_samples[0]) if len(jpeg_samples)>1 else 0
            return dict(connected=bool(self.info) and self.control is not None,
                width=self.width, height=self.height, fps=round(fps,1),
                frames=self.frames, bytes=self.bytes,
                jpegFrames=self.jpeg_sequence, jpegFps=round(jpeg_fps,1),
                keyFrames=sum(1 for p in self.packets if p[1]&KEY),configBytes=len(self.config),
                compatibilityClients=self.jpeg_clients,
                frameAge=round(now-self.updated,3) if self.updated else None,
                error=self.error)

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        prefix = ['adb','-s',SERIAL]
        while True:
            process = None
            jpeg_process = None
            video = control = None
            try:
                with socket.create_connection(('127.0.0.1',5037),timeout=1):pass
                subprocess.run(prefix+['wait-for-device'],check=True,timeout=30,capture_output=True)
                subprocess.run(prefix+['push','/opt/lab/scrcpy-server','/data/local/tmp/lab-scrcpy.jar'],
                               check=True,timeout=15,capture_output=True)
                subprocess.run(prefix+['forward',f'tcp:{PORT}','localabstract:scrcpy_1ab0d001'],
                               check=True,timeout=5,capture_output=True)
                process = subprocess.Popen(prefix+['shell',
                    'CLASSPATH=/data/local/tmp/lab-scrcpy.jar','app_process','/',
                    'com.genymobile.scrcpy.Server',VERSION,'scid=1ab0d001',
                    'tunnel_forward=true','audio=false','control=true','clipboard_autosync=false',
                    'cleanup=false','max_size='+str(self.max_size),'max_fps=120','video_bit_rate=8000000',
                    'video_codec='+self.codec,
                    'video_codec_options=i-frame-interval=1,repeat-previous-frame-after:long=100000,complexity=0,max-bframes=0,latency=0,priority=0,operating-rate=120','send_device_meta=false',
                    'send_dummy_byte=false','log_level=warn'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                for attempt in range(50):
                    try:
                        video = socket.create_connection(('127.0.0.1',PORT),timeout=2)
                        control = socket.create_connection(('127.0.0.1',PORT),timeout=2)
                        video.settimeout(10)
                        codec,session,width,height = struct.unpack('>IIII',read_exact(video,16))
                        if codec!={'h264':0x68323634,'vp8':0x00767038}[self.codec] or not session & 0x80000000 or not (1<=width<=1280 and 1<=height<=1280):
                            raise ValueError(f'Unexpected video format {codec:x} {width}x{height}')
                        info = struct.pack('>III',codec,width,height)
                        video.settimeout(None)
                        break
                    except (OSError,EOFError):
                        if video: video.close()
                        if control: control.close()
                        video = control = None
                        if process.poll() is not None:
                            raise RuntimeError('Android encoder exited')
                        time.sleep(.2)
                else:
                    raise RuntimeError('Android video did not initialize')
                with self.condition:
                    self.info,self.width,self.height = info,width,height
                    self.config = b''
                    self.packets.clear()
                    self.times.clear()
                    self.control = control
                    self.error = ''
                while True:
                    header = read_exact(video,12)
                    pts,size = struct.unpack('>QI',header)
                    if pts & (1<<63):  # scrcpy 5 session metadata (resize/rotation)
                        width,height = pts & 0xffffffff,size
                        if not (1<=width<=1280 and 1<=height<=1280):
                            raise ValueError('Video dimensions outside bound')
                        with self.condition:
                            self.info = struct.pack('>III',codec,width,height)
                            self.width,self.height = width,height
                            self.config = b''
                            self.packets.clear()
                            self.condition.notify_all()
                        continue
                    # Normalize pinned v5 metadata to the small viewer protocol.
                    pts = CONFIG if pts & (1<<62) else (pts & ((1<<61)-1)) | (KEY if pts & (1<<61) else 0)
                    if not 0<size<=8*1024*1024:
                        raise ValueError('Encoded packet outside bound')
                    data = read_exact(video,size)
                    if self.jpeg_clients and jpeg_process is None and pts&KEY and (self.config or self.codec=='vp8'):
                        jpeg_process=self.start_compatibility_encoder()
                        if self.codec=='h264':jpeg_process.stdin.write(self.config)
                        else:jpeg_process.stdin.write(struct.pack('<4sHH4sHHIIII',b'DKIF',0,32,b'VP80',self.width,self.height,1000000,1,0,0))
                    if not self.jpeg_clients and jpeg_process:
                        jpeg_process.terminate()
                        try:jpeg_process.wait(timeout=2)
                        except subprocess.TimeoutExpired:jpeg_process.kill();jpeg_process.wait()
                        jpeg_process=None
                    if jpeg_process:
                        if self.codec=='vp8':jpeg_process.stdin.write(struct.pack('<IQ',len(data),pts&PTS_MASK))
                        remaining = memoryview(data)
                        while remaining:
                            count = jpeg_process.stdin.write(remaining)
                            if not count:raise EOFError('Compatibility encoder stopped')
                            remaining = remaining[count:]
                    with self.condition:
                        if pts & CONFIG:
                            self.config = data
                        else:
                            self.sequence += 1
                            self.frames += 1
                            self.bytes += size
                            self.updated = time.monotonic()
                            self.times.append(self.updated)
                            self.packets.append((self.sequence,pts,data))
                        self.condition.notify_all()
            except Exception as error:
                with self.condition:
                    self.error = str(error)[:180]
                    self.control = None
                    self.info = b''
                    self.condition.notify_all()
            finally:
                if video: video.close()
                if control: control.close()
                if process:
                    process.terminate()
                    try: process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                if jpeg_process:
                    jpeg_process.terminate()
                    try: jpeg_process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        jpeg_process.kill()
                        jpeg_process.wait()
            time.sleep(2)

    def stream(self, output):
        with self.condition:
            if not self.info:
                raise RuntimeError('Android video not ready')
            info = self.info
            sequence = self.sequence
        output.write(info)
        output.flush()
        self.reset_encoder()
        waiting_key = True
        while True:
            with self.condition:
                self.condition.wait_for(lambda:self.sequence>sequence or self.info!=info, timeout=5)
                if self.info!=info or self.control is None:
                    return
                packets = [p for p in self.packets if p[0]>sequence]
                if packets and packets[0][0]>sequence+1:
                    waiting_key = True  # slow viewer: recover at the next key frame
                config = self.config
            for seq,pts,data in packets:
                sequence = seq
                if waiting_key:
                    if not pts & KEY or (not config and self.codec=='h264'):
                        continue
                    output.write(struct.pack('>QI',CONFIG,len(config))+config)
                    waiting_key = False
                output.write(struct.pack('>QI',pts,len(data))+data)
            output.flush()

    def touch(self, action, x, y, pointer=0):
        # Control API coordinates always refer to the full Android screenshot.
        x=round(x*self.width/int(os.environ.get('LAB_WIDTH','720')))
        y=round(y*self.height/int(os.environ.get('LAB_HEIGHT','1280')))
        x=max(0,min(self.width-1,x));y=max(0,min(self.height-1,y))
        with self.control_lock:
            if not self.status()['connected'] or self.control is None:
                raise RuntimeError('Android control socket unavailable')
            if action==1 and pointer not in self.touches:return
            self.control.sendall(struct.pack('>BBQIIHHHII',2,action,pointer,x,y,
                self.width,self.height,0 if action==1 else 65535,0,0))
            if action==1:self.touches.pop(pointer,None)
            else:self.touches[pointer]=(x,y)

    def release_touches(self):
        with self.control_lock:
            for pointer,(x,y) in list(self.touches.items()):
                try:
                    if self.control:self.control.sendall(struct.pack('>BBQIIHHHII',2,1,pointer,x,y,
                        self.width,self.height,0,0,0))
                except OSError:pass
            self.touches.clear()

    @contextmanager
    def jpeg_subscription(self):
        with self.condition:
            self.jpeg_clients+=1
        try:
            self.reset_encoder()
            yield
        finally:
            with self.condition:
                self.jpeg_clients-=1

    def next_jpeg(self, sequence, timeout):
        with self.condition:
            self.condition.wait_for(lambda:self.jpeg_sequence>sequence,timeout)
            return self.jpeg_sequence,self.jpeg

    def mjpeg(self, output):
        with self.jpeg_subscription():
            self.mjpeg_frames(output)

    def mjpeg_frames(self, output):
        sequence = -1
        while True:
            with self.condition:
                self.condition.wait_for(lambda:self.jpeg_sequence!=sequence,timeout=5)
                if self.jpeg_sequence==sequence:
                    continue
                sequence = self.jpeg_sequence
                frame = self.jpeg
            if not frame:
                continue
            output.write(b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: '+
                         str(len(frame)).encode()+b'\r\n\r\n'+frame+b'\r\n')
            output.flush()

    def key(self, code):
        with self.control_lock:
            if self.control is None:
                raise RuntimeError('Android control socket unavailable')
            for action in (0,1):
                self.control.sendall(struct.pack('>BBIII',0,action,code,0,0))
