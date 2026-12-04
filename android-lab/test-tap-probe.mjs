import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

async function harness(search,{marker=false,failDown=false}={}){
 const nodes={},wire=[];let clock=100,hold,change,video;
 function element(){return {style:{},dataset:{},handlers:{},disabled:false,textContent:'',src:'',
  setAttribute(){},append(...children){for(const e of children)if(e.id)nodes['#'+e.id]=e;},
  addEventListener(k,fn){this.handlers[k]=fn;},setPointerCapture(){},getBoundingClientRect(){return {left:0,top:0,width:360,height:640};}};}
 for(const key of ['#fallback','#empty','#status','#error','#screen','#stop','#launch','footer'])nodes[key]=element();
 class Socket{
  constructor(){this.readyState=1;queueMicrotask(()=>this.onopen());}
  send(raw){const m=JSON.parse(raw);if(m.type==='auth')queueMicrotask(()=>this.onmessage({data:JSON.stringify({type:'ready'})}));
   else if(m.id){wire.push(m);queueMicrotask(()=>{clock++;this.onmessage({data:JSON.stringify({id:m.id,receivedUs:clock*1000,completedUs:clock*1000,error:failDown&&m.args.phase==='down'?'DOWN rejected':undefined})});});}}
  close(){this.readyState=3;this.onclose?.();}
 }
 const encode=value=>new TextEncoder().encode(JSON.stringify(value)+'\n');
 const ctx={document:{querySelector:k=>nodes[k],querySelectorAll:()=>[],createElement:element,body:element()},
  window:{VideoDecoder:function(){},WebSocket:Socket,addEventListener(){}},WebSocket:Socket,
  AndroidVideo:class{constructor(){video=this;}frames=1;fps=40;clockOffset=0;start(){}},
  fetch:async(url)=>{
   if(url.startsWith('/api/response-probe')){let first=true;return {ok:true,body:{getReader:()=>({read:async()=>{
    if(first){first=false;return {value:encode({kind:'baseline',pts:100000,pixel:[10,20,30,255],format:'bgra'}),done:false};}
    return new Promise(resolve=>{change=value=>resolve({value:encode(value),done:false});});}})}};}
   return {ok:true,status:200,json:async()=>url==='/api/status'?{connected:true,ready:true,width:720,height:1280,video:{connected:true}}:url==='/api/marker-status'?{enabled:marker,runtimeEnabled:marker,settled:true}:{token:'local-test'}};
  },
  setTimeout(fn,ms){if(ms===40)hold=fn;return ms;},clearTimeout(){},setInterval(){},clearInterval(){},
  requestAnimationFrame:fn=>fn(),performance:{now:()=>clock},location:{search,host:'127.0.0.1:18081'},
  URL,URLSearchParams,TextDecoder,AbortController,Date,Math,Promise,Map};
 vm.runInNewContext(readFileSync(new URL('viewer.js',import.meta.url),'utf8').replace('__MCP_MODE__','false'),ctx);
 const flush=async()=>{for(let i=0;i<40;i++)await Promise.resolve();};await flush();
 return {nodes,wire,flush,get video(){return video;},release(){clock+=40;hold();},emit(){clock=160;video.onFrame({timestamp:150000});change({kind:'changed',pts:150000,changedPixels:1024,inputActive:false});}};
}

for(const search of ['?diagnostics=1','?diagnostics=1&tapX=9999&tapY=20']){
 const h=await harness(search);await h.nodes['#run-tap-probe'].onclick();assert.equal(h.wire.length,0);
}
{
 const h=await harness('?diagnostics=1&tapX=60&tapY=275&baselineRgb=30,20,10',{marker:true});
 await h.nodes['#run-tap-probe'].onclick();assert.equal(h.wire.length,0);
 assert.match(h.nodes['#response-results'].textContent,/Disable the Android touch indicator/);
}
{
 const h=await harness('?diagnostics=1&probeX=500&probeY=970&tapX=60&tapY=275&baselineRgb=30,20,10');
 const running=h.nodes['#run-tap-probe'].onclick();await h.flush();
 assert.deepEqual(h.wire.map(m=>m.args.phase),['down']);
 h.nodes['#screen'].handlers.pointerdown({pointerId:3,button:0,clientX:10,clientY:10});await h.flush();
 assert.equal(h.wire.length,1,'Manual canvas input must not overlap the scripted tap');
 h.release();await h.flush();assert.deepEqual(h.wire.map(m=>m.args.phase),['down','up']);
 assert.ok(h.wire.every(m=>m.args.x===60&&m.args.y===275),'Tap target must be independent of observed ROI');
 h.emit();await h.flush();await running;
 const [sample]=JSON.parse(h.nodes['#screen'].dataset.responseSamples);
 assert.equal(sample.mode,'game-tap');assert.equal(sample.holdMs,40);
 assert.equal(sample.canvasMs,60);assert.equal(sample.releaseCanvasMs,19);
 assert.equal(sample.frameTimestamp,150000);assert.deepEqual(sample.roi,[500,970,32,32]);
}
{
 const h=await harness('?diagnostics=1&tapX=60&tapY=275&baselineRgb=30,20,10',{failDown:true});
 await h.nodes['#run-tap-probe'].onclick();await h.flush();
 assert.deepEqual(h.wire.map(m=>m.args.phase),['down','up'],'Release attempted after rejected DOWN; never retry DOWN');
 assert.match(h.nodes['#response-results'].textContent,/DOWN rejected/);
}
{
 const h=await harness('?diagnostics=1&tapX=60&tapY=275&baselineRgb=255,255,255');
 await h.nodes['#run-tap-probe'].onclick();assert.equal(h.wire.length,0);
 assert.match(h.nodes['#response-results'].textContent,/Tap baseline changed; no input sent/);
}
console.log('Tap probe target/ROI separation, timestamps, ownership and refusal/release checks passed');
