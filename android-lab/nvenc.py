"""Full-resolution emulator framebuffer -> NVIDIA NVENC; no guest video encoder."""
from pathlib import Path
import mmap
import io
import os
import re
import zlib
import struct
import sys
import socket
from types import SimpleNamespace
import time

from video import Video, KEY



class NvencVideo(Video):
    def __init__(self):
        super().__init__()
        if (os.environ.get("LAB_WIDTH","720"),os.environ.get("LAB_HEIGHT","1280"))!=("720","1280"):
            raise ValueError("NVENC requires full720x1280 Android geometry")
        self.max_size=1280
        self.capture_events=0
        self.duplicate_captures=0
        self.metadata=()
        self.raw_frames=0
        self.encode_delays=[]
        self.force_keyframe=False
        self.source_ages=[]
        self.pixel_format='rgba'
        self.requested_encoder_format=os.environ.get('LAB_NVENC_PIXEL_FORMAT','nv12')
        if self.requested_encoder_format not in ('nv12','native'):
            raise ValueError('NVENC pixel format must be nv12 or native')
        self.encoder_pixel_format=None
        self.latest_rgba=None
        self.latest_source_at=0
        self.latest_received_at=0
        requested=os.environ.get('LAB_SHARED_CAPTURE_FPS','60')
        if requested not in ('60','120'):raise ValueError('Shared capture FPS must be60 or120')
        self.requested_capture_fps=int(requested)
        self.shared_capture_fps=None

    def reset_encoder(self):
        self.force_keyframe=True

    def status(self):
        result=super().status()
        result.update(encoderPixelFormat=self.encoder_pixel_format,captureBackend=os.environ.get('LAB_CAPTURE_BACKEND','grpc'),backend='nvenc',encoder='h264_nvenc',rawFrames=self.raw_frames,
                      captureEvents=self.capture_events,duplicateCaptures=self.duplicate_captures,requestedCaptureFps=self.requested_capture_fps,sharedCaptureFps=self.shared_capture_fps,
                      captureToPacketMs=round(self.encode_delays[-1],2) if self.encode_delays else None,
                      sourceAgeMs=round(self.source_ages[-1],2) if self.source_ages else None,
                      captureFrameAge=round(time.monotonic()-self.latest_source_at,3) if self.latest_source_at else None)
        return result

    def png_frame(self,timeout=1,since=None):
        requested=time.monotonic() if since is None else since
        with self.condition:
            if not self.condition.wait_for(lambda:self.latest_rgba is not None and self.latest_source_at>=requested,timeout=timeout):
                return None
            raw=self.latest_rgba
        return self.encode_png(raw,self.pixel_format)

    @staticmethod
    def encode_png(raw,pixel_format):
        from PIL import Image
        image=Image.frombytes('RGBA',(720,1280),raw,'raw',pixel_format.upper())
        output=io.BytesIO();image.save(output,format='PNG',compress_level=1)
        return output.getvalue()

    def pixel_checkpoint(self,checks,timeout=1,since=None):
        requested=time.monotonic() if since is None else since
        with self.condition:
            if not self.condition.wait_for(lambda:self.latest_rgba is not None and self.latest_source_at>=requested,timeout=timeout):
                raise InterruptedError('No fresh video frame; checkpoint sent no input')
            raw=self.latest_rgba;fmt=self.pixel_format
        for point in checks:
            if not (0<=point['x']<720 and 0<=point['y']<1280):raise ValueError('Checkpoint outside full-resolution frame')
            offset=(point['y']*720+point['x'])*4
            rgb=raw[offset:offset+3]
            if fmt=='bgra':rgb=rgb[::-1]
            if len(rgb)!=3:raise ValueError('Incomplete checkpoint frame')
            if any(abs(a-b)>point.get('tolerance',20) for a,b in zip(rgb,point['rgb'])):
                # Preserve this exact failing frame, but encode evidence only if
                # the caller terminates; wait_for retries need no PNG conversion.
                return False,lambda:self.encode_png(raw,fmt)
        return True,None

    @staticmethod
    def configure_shared_feed(console,reply,path,requested):
        if requested not in (60,120):raise ValueError('Unsupported shared capture rate')
        actual=None
        if path.exists():
            with path.open('rb') as source:header=source.read(24)
            if len(header)!=24:raise RuntimeError('Incomplete existing shared-video header')
            width,height,actual,_,_=struct.unpack('<4IQ',header)
            if (width,height)!=(720,1280) or actual not in (60,120):raise RuntimeError('Unknown existing video feed; refused restart')
        if actual!=requested:
            if actual is not None:console.write(b'screenrecord webrtc stop\n');reply()
            console.write(f'screenrecord webrtc start {requested}\n'.encode());reply()
        for _ in range(100):
            if path.exists():
                with path.open('rb') as source:header=source.read(24)
                if len(header)==24:
                    width,height,fps,_,_=struct.unpack('<4IQ',header)
                    if (width,height,fps)==(720,1280,requested):return fps
            time.sleep(.01)
        raise RuntimeError('Shared-video rate did not match the requested full-resolution feed')

    def shared_frames(self,shared,health=None):
        previous=None;last_check=time.monotonic()
        while True:
            before=struct.unpack_from('<4IQ',shared)
            width,height,fps,number,stamp=before
            if (width,height)!=(720,1280) or not 1<=fps<=240:
                raise RuntimeError('Unexpected shared-video geometry/header')
            if number==previous:
                if health and time.monotonic()-last_check>2:
                    health();last_check=time.monotonic()
                time.sleep(.001)
                continue
            raw=shared[24:]
            after=struct.unpack_from('<4IQ',shared)
            if before!=after:continue
            previous=number
            yield SimpleNamespace(format=SimpleNamespace(width=width,height=height),timestampUs=stamp,raw=raw)

    @staticmethod
    def pixel_region(raw,x,y,size=32):
        return b''.join(raw[((y+row)*720+x)*4:((y+row)*720+x+size)*4] for row in range(size))

    @staticmethod
    def marker_center_matches(baseline,pixels,size=32,center=None):
        # Detect onset, not full brightness: a light circular center with darker
        # corners. Uniform cloud/scene brightening must not count as a touch.
        def alpha_at(index):
            before=baseline[index:index+3];after=pixels[index:index+3]
            if any(old>220 for old in before):return None
            return [(new-old)/(255-old) for old,new in zip(before,after)]
        cx,cy=center or (size//2,size//2)
        center_alpha=alpha_at((cy*size+cx)*4)
        if center_alpha is None or min(center_alpha)<.025 or max(center_alpha)-min(center_alpha)>.12:return False
        strength=sum(center_alpha)/3
        if strength<.07:return False
        corners=[alpha_at(index) for index in (0,(size-1)*4,(size-1)*size*4,(size*size-1)*4)]
        return all(values is not None and sum(values)/3<strength*.8 for values in corners)

    def observe_pixels(self,x,y,timeout=12,marker=False):
        if not 0<=x<=688 or not 0<=y<=1248:raise ValueError('Invalid 32x32 region')
        # Density320 touch spots can fill the old32px corner samples. Preserve
        # the requested center but check a64px surround outside the actual disc.
        size=64 if marker else 32
        left=max(0,min(720-size,x+16-size//2));top=max(0,min(1280-size,y+16-size//2))
        center=(x+16-left,y+16-top);center_index=(center[1]*size+center[0])*4
        deadline=time.monotonic()+timeout
        with self.condition:
            if not self.condition.wait_for(lambda:self.latest_rgba is not None,timeout=2):
                raise RuntimeError('No captured pixels available')
            baseline=self.pixel_region(self.latest_rgba,left,top,size);last=self.latest_source_at
        yield {'kind':'baseline','pts':round(last*1e6),'pixel':list(baseline[:4]),'centerPixel':list(baseline[center_index:center_index+4]),'format':self.pixel_format,'region':[left,top,size,size]}
        while time.monotonic()<deadline:
            with self.condition:
                self.condition.wait_for(lambda:self.latest_source_at>last,timeout=min(.5,max(0,deadline-time.monotonic())))
                if self.latest_source_at<=last:continue
                raw=self.latest_rgba;last=self.latest_source_at
            pixels=self.pixel_region(raw,left,top,size)
            if marker and not self.marker_center_matches(baseline,pixels,size,center):continue
            changed=sum(max(abs(pixels[i+c]-baseline[i+c]) for c in range(3))>8 for i in range(0,len(pixels),4))
            if changed>=128:
                yield {'kind':'changed','pts':round(last*1e6),'changedPixels':changed,'pixel':list(pixels[:4]),'centerPixel':list(pixels[center_index:center_index+4]),'region':[left,top,size,size]}
                return
        yield {'kind':'timeout'}

    def run(self):
        sys.path.insert(0,'/opt/lab/grpc')
        import grpc
        import emulator_controller_pb2 as pb
        import emulator_controller_pb2_grpc as rpc
        self.pb=pb
        while True:
            channel=frames=shared=shared_file=None
            try:
                discoveries=sorted(Path('/lab-runtime').glob('boot.*/avd/running/pid_*.ini'),key=lambda p:p.stat().st_mtime,reverse=True)
                if not discoveries:raise RuntimeError('Waiting for private emulator gRPC discovery')
                values=dict(line.split('=',1) for line in discoveries[0].read_text().splitlines() if '=' in line)
                token=values.get('grpc.token','').strip()
                if not token:raise RuntimeError('Emulator gRPC token absent')
                self.metadata=(('authorization','Bearer '+token),)
                channel=grpc.insecure_channel('127.0.0.1:8554',options=[('grpc.max_receive_message_length',16*1024*1024)])
                grpc.channel_ready_future(channel).result(timeout=10)
                stub=rpc.EmulatorControllerStub(channel)
                stub.sendTouch(pb.TouchEvent(touches=[pb.Touch(identifier=i,pressure=0) for i in range(10)]),metadata=self.metadata,timeout=1)
                if os.environ.get('LAB_CAPTURE_BACKEND')=='shared-video':
                    token_path=discoveries[0].parents[2]/'.emulator_console_auth_token'
                    console_token=token_path.read_text().strip()
                    with socket.create_connection(('127.0.0.1',5554),timeout=3) as connection:
                        with connection.makefile('rwb',buffering=0) as console:
                            def reply():
                                total=0
                                while True:
                                    line=console.readline(2048);total+=len(line)
                                    if not line or total>8192:raise RuntimeError('Private console reply incomplete')
                                    if line.strip()==b'OK':return
                                    if line.startswith(b'KO:'):raise RuntimeError('Private console rejected video feed')
                            reply()
                            console.write(('auth '+console_token+'\n').encode());reply()
                            # The feed belongs to this single lab runtime and survives bridge restart.
                            self.shared_capture_fps=self.configure_shared_feed(console,reply,Path('/dev/shm/videmulator5554'),self.requested_capture_fps)
                    shared_file=Path('/dev/shm/videmulator5554').open('rb')
                    shared=mmap.mmap(shared_file.fileno(),0,access=mmap.ACCESS_READ)
                    if len(shared)!=720*1280*4+24:raise RuntimeError('Unexpected shared-video size')
                    self.pixel_format='bgra'
                    from google.protobuf.empty_pb2 import Empty
                    frames=self.shared_frames(shared,lambda:stub.getStatus(Empty(),metadata=self.metadata,timeout=1))
                else:
                    frame_path=discoveries[0].parents[2]/'framebuffer.rgba'
                    shared_file=frame_path.open('rb')
                    shared=mmap.mmap(shared_file.fileno(),720*1280*4,access=mmap.ACCESS_READ)
                    self.pixel_format='rgba'
                    frames=stub.streamScreenshot(pb.ImageFormat(format=pb.ImageFormat.RGBA8888,width=720,height=1280,transport=pb.ImageTransport(channel=pb.ImageTransport.MMAP,handle=frame_path.as_uri())),metadata=self.metadata)
                import av
                from fractions import Fraction
                codec=av.CodecContext.create('h264_nvenc','w')
                codec.width,codec.height=720,1280
                self.encoder_pixel_format=self.pixel_format if self.requested_encoder_format=='native' else 'nv12'
                codec.pix_fmt=self.encoder_pixel_format
                # NVENC packed-RGB conversion signals BT.601 (matrix5); the
                # NV12 path is explicitly converted to BT.709 by swscale.
                codec.colorspace=5 if self.requested_encoder_format=='native' else 1
                codec.color_primaries=1
                codec.color_trc=1
                codec.color_range=1
                codec.time_base=Fraction(1,1000000)
                codec.framerate=Fraction(60,1)
                codec.bit_rate=12000000
                codec.gop_size=30
                codec.max_b_frames=0
                codec.options={'preset':'p1','tune':'ull','delay':'0','surfaces':'1',
                    'bf':'0','rc-lookahead':'0','aud':'1','zerolatency':'1','profile':'high'}
                codec.open()
                self.encoder=codec
                with self.condition:
                    self.width,self.height=720,1280
                    self.info=struct.pack('>III',0x68323634,720,1280)
                    self.control=stub
                    self.config=b''
                    self.packets.clear();self.times.clear();self.error=''
                reformatter=av.video.reformatter.VideoReformatter()
                parameters={}
                previous_crc=None
                for frame in frames:
                    if frame.format.width!=720 or frame.format.height!=1280:continue
                    captured=time.monotonic()
                    received_wall=time.time()
                    self.capture_events+=1
                    raw=frame.raw if hasattr(frame,'raw') else shared[:]
                    source_age=(received_wall*1e6-frame.timestampUs)/1000 if frame.timestampUs else 0
                    source_pts=int(captured*1e6-source_age*1000)
                    with self.condition:
                        self.latest_rgba=raw
                        self.latest_source_at=source_pts/1e6
                        self.latest_received_at=captured
                        self.condition.notify_all()
                    crc=zlib.crc32(raw)
                    if crc==previous_crc and not self.force_keyframe:
                        self.duplicate_captures+=1
                        continue
                    previous_crc=crc
                    image=av.VideoFrame(720,1280,self.pixel_format)
                    image.planes[0].update(raw)
                    if self.encoder_pixel_format=='nv12':
                        image=reformatter.reformat(image,format='nv12',dst_colorspace='ITU709')
                    image.pts=source_pts
                    if self.force_keyframe:
                        self.force_keyframe=False
                        image.pict_type=av.video.frame.PictureType.I
                    if frame.timestampUs:self.source_ages=(self.source_ages+[source_age])[-300:]
                    # The observed framebuffer is top-down: no vertical flip.
                    packets=codec.encode(image)
                    self.raw_frames+=1
                    for packet in packets:
                        payload=bytes(packet)
                        starts=list(re.finditer(b'\x00\x00(?:\x00)?\x01',payload))
                        for i,match in enumerate(starts):
                            kind=payload[match.end()] & 31
                            if kind in (7,8):parameters[kind]=payload[match.start():starts[i+1].start() if i+1<len(starts) else len(payload)]
                        now=time.monotonic()
                        with self.condition:
                            if len(parameters)==2:self.config=parameters[7]+parameters[8]
                            self.sequence+=1;self.frames+=1;self.bytes+=len(payload)
                            self.updated=now;self.times.append(now)
                            self.encode_delays.append((now-captured)*1000)
                            self.encode_delays=self.encode_delays[-300:]
                            self.packets.append((self.sequence,int(packet.pts)|(KEY if packet.is_keyframe else 0),payload))
                            self.condition.notify_all()
            except Exception as error:
                with self.condition:
                    self.error=str(error)[:180];self.control=None;self.info=b'';self.condition.notify_all()
            finally:
                if frames and hasattr(frames,'cancel'):frames.cancel()
                if channel:channel.close()
                if shared:shared.close()
                if shared_file:shared_file.close()
            time.sleep(2)

    def touch(self,action,x,y,pointer=0):
        with self.control_lock:
            if self.control is None:raise RuntimeError('Emulator control unavailable')
            if action==1 and pointer not in self.touches:return
            # Track a possibly delivered press even if the acknowledgement fails.
            if action!=1:self.touches[pointer]=(x,y)
            self.control.sendTouch(self.pb.TouchEvent(touches=[self.pb.Touch(x=x,y=y,identifier=pointer,pressure=0 if action==1 else 1000)]),metadata=self.metadata,timeout=1)
            if action==1:self.touches.pop(pointer,None)

    def release_touches(self):
        for pointer,(x,y) in list(self.touches.items()):
            try:self.touch(1,x,y,pointer)
            except Exception:self.touches.pop(pointer,None)

    def key(self,code):
        names={4:'GoBack',3:'GoHome',187:'AppSwitch'}
        if code not in names:raise ValueError('Unsupported Android key')
        with self.control_lock:
            if self.control is None:raise RuntimeError('Emulator control unavailable')
            self.control.sendKey(self.pb.KeyboardEvent(key=names[code],eventType=self.pb.KeyboardEvent.keypress),metadata=self.metadata,timeout=1)
