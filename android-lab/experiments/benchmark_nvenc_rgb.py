"""Synthetic encoder-only timing/color check; never a game-FPS qualification."""
import av,time,json,statistics
from fractions import Fraction
colors=[(255,0,0),(0,255,0),(0,0,255),(255,255,255),(128,128,128),(255,255,0),(0,255,255),(255,0,255)]
row=b"".join(bytes((b,g,r,255))*90 for r,g,b in colors);raw=row*1280
results=[]
for fmt,space in [('nv12',1),('bgra',1),('bgra',6)]:
 c=av.CodecContext.create('h264_nvenc','w');c.width=720;c.height=1280;c.pix_fmt=fmt
 c.colorspace=space;c.color_primaries=1;c.color_trc=1;c.color_range=1;c.time_base=Fraction(1,1000000)
 c.framerate=Fraction(60,1);c.bit_rate=12000000;c.gop_size=30;c.max_b_frames=0
 c.options={'preset':'p1','tune':'ull','delay':'0','surfaces':'1','bf':'0','rc-lookahead':'0','aud':'1','zerolatency':'1','profile':'high'}
 c.open();samples=[];first=None;convert=av.video.reformatter.VideoReformatter()
 for i in range(80):
  start=time.perf_counter();f=av.VideoFrame(720,1280,'bgra');f.planes[0].update(raw)
  if fmt=='nv12':f=convert.reformat(f,format='nv12',dst_colorspace='ITU709')
  f.pts=i*16667;packets=c.encode(f)
  if i>=10:samples.append((time.perf_counter()-start)*1000)
  if packets and first is None:first=bytes(packets[0])
 decoder=av.CodecContext.create('h264','r');decoded=decoder.decode(av.Packet(first))+decoder.decode(None)
 image=decoded[0].to_image();observed=[image.getpixel((45+90*i,640)) for i in range(8)]
 error=max(abs(a-b) for expected,actual in zip(colors,observed) for a,b in zip(expected,actual))
 results.append({'format':fmt,'matrix':space,'medianMs':statistics.median(samples),'p95Ms':sorted(samples)[int(.95*len(samples))], 'maxBarError':error,'decodedMatrix':decoded[0].colorspace,'observed':observed})
print(json.dumps({'scope':'Synthetic encoding-only; not game FPS or interaction latency','results':results},indent=2))
