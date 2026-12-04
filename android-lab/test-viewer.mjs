import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const phases=[],intervals=[];let clock=0;
function element(){return {style:{},dataset:{},handlers:{},textContent:'',src:'',disabled:false,
 addEventListener(name,fn){this.handlers[name]=fn},setPointerCapture(){},
 getBoundingClientRect(){return {left:0,top:0,width:360,height:640}}}}
const elements=Object.fromEntries(['#fallback','#empty','#status','#error','#screen','#stop','#launch'].map(k=>[k,element()]));
const state={connected:true,inputPaused:false,ready:true,width:720,height:1280,video:{connected:true}};
const context={document:{querySelector:k=>elements[k],querySelectorAll:()=>[]},
 window:{VideoDecoder:function(){},addEventListener(){}},
 AndroidVideo:class{frames=1;fps=45;start(){}},
 fetch:async(url,opts)=>{if(opts)phases.push(JSON.parse(opts.body));return {ok:true,status:200,json:async()=>url==='/api/status'?state:{accepted:true}}},
 setInterval:fn=>intervals.push(fn),setTimeout(){},clearTimeout(){},URL,URLSearchParams,location:{search:''},performance:{now:()=>clock},Date,Math,Promise,Map};
vm.runInNewContext(readFileSync(new URL('viewer.js',import.meta.url),'utf8').replace('__MCP_MODE__','false'),context);
const flush=async()=>{for(let i=0;i<15;i++)await Promise.resolve()};await flush();
const canvas=elements['#screen'];
canvas.handlers.pointerdown({currentTarget:canvas,pointerId:1,button:0,clientX:100,clientY:200});await flush();
for(let i=0;i<20;i++){intervals[0]();await flush();}
assert.deepEqual(phases.map(x=>x.phase),['down']); // Reaches Android before release.
assert.equal(phases[0].x,200);assert.equal(phases[0].y,400);
canvas.handlers.pointermove({currentTarget:canvas,pointerId:1,clientX:110,clientY:210});intervals[0]();await flush();
clock=251;intervals[0]();await flush();
assert.deepEqual(phases.map(x=>x.phase),['down','move','move']); // One held-contact heartbeat.
canvas.handlers.pointerup({currentTarget:canvas,pointerId:1,clientX:120,clientY:220});await flush();
assert.deepEqual(phases.map(x=>x.phase),['down','move','move','up']);
assert.equal(phases[3].x,240);assert.equal(phases[3].y,440);
console.log('Viewer live pointer timing/coordinates passed');

// The persistent channel preserves wire order without awaiting the preceding ACK.
const wire=[],wsElements=Object.fromEntries(Object.keys(elements).map(k=>[k,element()]));
class FakeWebSocket{
 static instance;
 constructor(){this.readyState=1;FakeWebSocket.instance=this;queueMicrotask(()=>this.onopen());}
 send(raw){const message=JSON.parse(raw);if(message.type==='auth')queueMicrotask(()=>this.onmessage({data:JSON.stringify({type:'ready'})}));else if(message.id)wire.push(message);}
 close(){this.readyState=3;this.onclose?.();}
}
const wsContext={...context,document:{querySelector:k=>wsElements[k],querySelectorAll:()=>[]},window:{VideoDecoder:function(){},WebSocket:FakeWebSocket,addEventListener(){}},WebSocket:FakeWebSocket,location:{search:'',host:'127.0.0.1:18081'},setInterval(){}};
vm.runInNewContext(readFileSync(new URL('viewer.js',import.meta.url),'utf8').replace('__MCP_MODE__','false'),wsContext);await flush();
const wsCanvas=wsElements['#screen'];
wsCanvas.handlers.pointerdown({currentTarget:wsCanvas,pointerId:1,button:0,clientX:100,clientY:200});await flush();
assert.deepEqual(wire.map(m=>m.args.phase),['down']);
wsCanvas.handlers.pointerup({currentTarget:wsCanvas,pointerId:1,clientX:100,clientY:200});await flush();
assert.deepEqual(wire.map(m=>m.args.phase),['down','up']);
for(const message of wire)FakeWebSocket.instance.onmessage({data:JSON.stringify({id:message.id,ok:true})});await flush();
console.log('Persistent pointer release does not wait for the down ACK');
