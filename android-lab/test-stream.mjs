import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const KEY=1n<<62n,CONFIG=1n<<63n;
function packet(flags,data){const out=Buffer.alloc(12+data.length);out.writeBigUInt64BE(flags);out.writeUInt32BE(data.length,8);out.set(data,12);return out;}
const bytes=Buffer.concat([Buffer.alloc(12),packet(CONFIG,Buffer.from([0,0,0,1,0x67,0x64,0,0x20])),packet(KEY|100000n,Buffer.from([0,0,1,0x65])),packet(200000n,Buffer.from([0,0,1,0x41]))]);
let video,clock=0,reads=0,closed=0;
const canvas={dataset:{},width:720,height:1280,getContext:()=>({drawImage(){}})};
const chunks=[bytes.subarray(0,9),bytes.subarray(9,31),bytes.subarray(31)];
const context={performance:{timeOrigin:1000000,now:()=>clock+=600},window:{VideoDecoder:true},
 fetch:async url=>url==='/api/clock'?{json:async()=>({monotonicUs:0})}:{ok:true,body:{getReader:()=>({read:async()=>reads<chunks.length?{done:false,value:chunks[reads++]}:{done:true},cancel:async()=>{}})}},
 VideoDecoder:class{constructor(callbacks){this.callbacks=callbacks;this.state='configured';this.decodeQueueSize=0;}configure(){}decode(chunk){this.callbacks.output({displayWidth:720,displayHeight:1280,timestamp:chunk.timestamp,close(){closed++;}});if(video.frames===2)video.stopped=true;}close(){this.state='closed';}},
 EncodedVideoChunk:class{constructor(args){Object.assign(this,args);}},
 AbortController,setTimeout:fn=>{queueMicrotask(fn);return 1;},clearTimeout(){},Uint8Array,DataView,BigInt,Error,Infinity,JSON,Math,Promise};
vm.runInNewContext(readFileSync(new URL('stream.js',import.meta.url),'utf8')+'\nglobalThis.ProbeVideo=AndroidVideo;',context);
video=new context.ProbeVideo(canvas);await video.start();
assert.equal(video.frames,2);assert.equal(video.receivedFrames,2,'Configuration packets must not count as frames');
assert.equal(video.receivedBytes,bytes.length,'Count raw delivered bytes once across chunk boundaries');
assert.equal(closed,2);assert.equal(canvas.dataset.decodedFrames,2);
const stats=JSON.parse(canvas.dataset.videoStats);
assert.equal(stats.receivedFrames,2);assert.equal(stats.decodedFrames,2);assert.equal(stats.decoderDropped,0);
assert.equal(stats.epochMs,stats.pageOrigin+stats.atMs);
console.log('Video delivery counters exclude configuration, preserve chunk accounting and publish coherent clocks');
reads=0;canvas.dataset={};
context.VideoDecoder.isConfigSupported=async()=>({supported:false});
context.VideoDecoder.prototype.configure=()=>assert.fail('Unsupported codec must not be configured');
context.setTimeout=(fn,ms)=>{queueMicrotask(()=>{if(ms===500)video.stopped=true;fn();});return 1;};
video=new context.ProbeVideo(canvas);await video.start();
assert.equal(canvas.dataset.codecUnsupported,'true');assert.equal(video.frames,0);
console.log('WebCodecs present with unsupported AVC configuration is detected for compatibility fallback');
const vp8Header=Buffer.alloc(12);vp8Header.writeUInt32BE(0x00767038);
const vp8=Buffer.concat([vp8Header,packet(CONFIG,Buffer.alloc(0)),packet(KEY|100000n,Buffer.from([1])),packet(200000n,Buffer.from([2]))]);
chunks.splice(0,chunks.length,vp8);reads=0;canvas.dataset={};
context.VideoDecoder.isConfigSupported=async options=>({supported:options.codec==='vp8'});
context.VideoDecoder.prototype.configure=options=>assert.equal(options.codec,'vp8');
video=new context.ProbeVideo(canvas);await video.start();
assert.equal(video.frames,2);assert.equal(video.codec,'vp8');
console.log('Pinned scrcpy VP8 codec ID and empty configuration decode through the direct browser path');
