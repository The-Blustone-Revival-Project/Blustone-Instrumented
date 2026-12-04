const mcpMode=__MCP_MODE__,screen=document.querySelector('#fallback'),empty=document.querySelector('#empty'),statusEl=document.querySelector('#status'),errorEl=document.querySelector('#error');
const canvas=document.querySelector('#screen'),direct=new AndroidVideo(canvas),directSupported=!mcpMode&&typeof window.VideoDecoder==='function';
let token='__TOKEN__',state={},busy=false,down=null,seq=0,pending=new Map(),streaming=false,videoFallback=false;
function rpc(method,params){const id=++seq;return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error('Host did not respond. Reopen the viewer.'))},8000);pending.set(id,{resolve,reject,timer});parent.postMessage({jsonrpc:'2.0',id,method,params},'*')})}
window.addEventListener('message',event=>{if(event.source!==parent)return;const p=pending.get(event.data?.id);if(p){clearTimeout(p.timer);pending.delete(event.data.id);event.data.error?p.reject(Error(event.data.error.message)):p.resolve(event.data.result)}});
async function tool(name,args={}){const r=await rpc('tools/call',{name,arguments:args});if(r.isError)throw Error(r.content?.[0]?.text||'Android tool failed');return r}
async function session(){const r=await fetch('/api/session');if(!r.ok)throw Error('Viewer unavailable');token=(await r.json()).token}
async function input(args){
 if((busy||responseProbe?.scripted)&&args.action!=='pause')return;if(args.action==='pause')state.inputPaused=true;busy=true;errorEl.textContent='';
 try{if(mcpMode)await tool('android_input',args);else{const request=()=>fetch('/api/input',{method:'POST',headers:{'Content-Type':'application/json','X-Lab-Token':token},body:JSON.stringify(args)});let r=await request();if(r.status===403){await session();r=await request()}const j=await r.json();if(!r.ok)throw Error(j.error)}}catch(e){errorEl.textContent=e.message}finally{busy=false}
}
screen.onerror=()=>{streaming=false;errorEl.textContent='Reconnecting the Android stream…'};
async function refresh(){
 try{
  if(mcpMode)state=JSON.parse((await tool('android_status')).content[0].text);else{const r=await fetch('/api/status');if(!r.ok)throw Error('Viewer unavailable');state=await r.json()}
  if(streaming&&!state.video?.connected)streaming=false;
  if(canvas.dataset.codecUnsupported==='true'){videoFallback=true;direct.stopped=true;}
  if(!mcpMode&&(!directSupported||videoFallback)&&!streaming&&state.video?.connected){screen.src='/stream.mjpg?session='+Date.now();streaming=true}
  const directLive=directSupported&&direct.frames>0&&state.video?.connected;
  if(state.connected&&!streaming&&!directLive){if(mcpMode)screen.src='data:image/png;base64,'+(await tool('android_screen')).content[0].data;else{const r=await fetch('/frame.png?t='+Date.now());if(r.ok){const url=URL.createObjectURL(await r.blob());const old=screen.src;screen.src=url;if(old.startsWith('blob:'))URL.revokeObjectURL(old)}}}
  canvas.style.display=directLive?'block':'none';screen.style.display=state.connected&&!directLive?'block':'none';empty.style.display=state.connected?'none':'block';
  statusEl.textContent=state.connected?(state.inputPaused?'Input stopped':directLive?'Live · '+direct.fps+' fps':streaming?'Compatibility · '+Math.round(state.video.jpegFps)+' fps':state.width+' × '+state.height+' · Connecting video'):'Waiting for Android';
  document.querySelector('#stop').textContent=state.inputPaused?'Enable input':'Stop input';document.querySelectorAll('[data-key]').forEach(b=>b.disabled=!state.connected||state.inputPaused);document.querySelector('#launch').disabled=!state.connected||state.inputPaused||!state.ready;
  if(typeof refreshAccountsBar==='function')refreshAccountsBar(state);
  if(streaming||directLive&&!direct.error)errorEl.textContent='';
  else if(direct.error)errorEl.textContent='Video: '+direct.error;
 }catch(e){statusEl.textContent='Disconnected';errorEl.textContent=e.message;state.connected=false}setTimeout(refresh,1000);
}
function point(e){const r=e.currentTarget.getBoundingClientRect();return{x:Math.min(state.width-1,Math.max(0,Math.round((e.clientX-r.left)*state.width/r.width))),y:Math.min(state.height-1,Math.max(0,Math.round((e.clientY-r.top)*state.height/r.height)))}}
// Opt-in qualification observes already-captured CPU pixels, avoiding GPU readback.
let responseProbe=null,responseSamples=[];
if(new URLSearchParams(location.search).has('diagnostics')&&directSupported){
 const arm=document.createElement('button');arm.id='arm-response';arm.textContent='Arm response probe';
 const result=document.createElement('span');result.id='response-results';result.setAttribute('role','status');
 // Probe status must not resize the video or shift Android touch coordinates.
 result.style.cssText='position:absolute;left:12px;top:72px;max-width:190px;font-size:12px;color:#ccc;pointer-events:none';
 const runMarker=document.createElement('button');runMarker.id='run-marker';runMarker.textContent='Run marker probe';
 const runTap=document.createElement('button');runTap.id='run-tap-probe';runTap.textContent='Run tap probe';
 document.querySelector('footer').append(arm,runMarker,runTap);document.body.append(result);
 const params=new URLSearchParams(location.search),x=Number(params.get('probeX')||8),y=Number(params.get('probeY')||520);
 function finishProbe(){
  const probe=responseProbe;if(!probe?.started||!probe.change||window.WebSocket&&!probe.serverDown)return;
  const frame=probe.frames.find(f=>f.pts>=probe.change.pts-2);if(!frame)return;
  probe.finished=true;
  const sample={canvasMs:+(frame.at-probe.started).toFixed(2),releaseCanvasMs:probe.released===undefined?null:+(frame.at-probe.released).toFixed(2),moveCanvasMs:probe.firstMove===undefined?null:+(frame.at-probe.firstMove).toFixed(2),changedPixels:probe.change.changedPixels,roi:[x,y,32,32],frameTimestamp:frame.pts,pixel:probe.change.pixel,centerPixel:probe.change.centerPixel,baseline:probe.baseline,serverDown:probe.serverDown||null,serverCaptureMs:probe.serverDown?+((probe.change.pts-probe.serverDown.serverReceivedUs)/1000).toFixed(2):null,sourceToCanvasMs:+(frame.at+direct.clockOffset-frame.pts/1000).toFixed(2)};
  requestAnimationFrame(()=>requestAnimationFrame(()=>{
   sample.twoRafMs=+(performance.now()-probe.started).toFixed(2);sample.roi=probe.change.region||sample.roi;sample.mode=probe.marker?'touch-marker':probe.scripted?'game-tap':'manual';sample.contact=probe.contact;sample.holdMs=probe.holdMs??null;responseSamples.push(sample);
   canvas.dataset.responseSamples=JSON.stringify(responseSamples);
   result.textContent='Down '+sample.canvasMs+' ms; release '+sample.releaseCanvasMs+' ms; motion '+sample.moveCanvasMs+' ms';
   probe.resolveDone(sample);if(responseProbe===probe)responseProbe=null;
  }));
 }
 direct.onFrame=frame=>{
  const probe=responseProbe;if(!probe?.started||probe.finished)return;
  probe.frames.push({pts:frame.timestamp,at:performance.now()});if(probe.frames.length>240)probe.frames.shift();finishProbe();
 };
 arm.onclick=async(event,marker=false)=>{
  if(responseProbe)return;
  const probe={marker,frames:[],abort:new AbortController()};
  probe.ready=new Promise((resolve,reject)=>{probe.resolveReady=resolve;probe.rejectReady=reject;});
  probe.done=new Promise((resolve,reject)=>{probe.resolveDone=resolve;probe.rejectDone=reject;});
  probe.ready.catch(()=>{});probe.done.catch(()=>{});responseProbe=probe;result.textContent='Preparing pixel observer';
  try{
   const reply=await fetch('/api/response-probe?x='+x+'&y='+y+(marker?'&marker=touch':''),{signal:probe.abort.signal});if(!reply.ok)throw Error('Pixel observer unavailable');
   const reader=reply.body.getReader(),decoder=new TextDecoder();let pending='';
   while(responseProbe===probe){
    const part=await reader.read();if(part.done)break;pending+=decoder.decode(part.value,{stream:true});
    let newline;while((newline=pending.indexOf('\n'))>=0){
     const event=JSON.parse(pending.slice(0,newline));pending=pending.slice(newline+1);
     if(event.kind==='baseline'){probe.armed=true;probe.baseline=event;probe.resolveReady();result.textContent='Click or drag a static region';}
     if(event.kind==='changed'){
      if(probe.marker&&!event.inputActive){probe.rejectDone(Error('Contact ended before the marker; sample invalid'));responseProbe=null;continue;}
      if(!probe.started){result.textContent='Region moved before contact; choose a static region';probe.rejectDone(Error(result.textContent));responseProbe=null;}
      else{probe.change=event;finishProbe();}
     }
     if(event.kind==='timeout'){result.textContent='No matching change within 12 seconds';probe.rejectReady(Error(result.textContent));probe.rejectDone(Error(result.textContent));responseProbe=null;}
    }
   }
  }catch(error){probe.rejectReady(error);probe.rejectDone(error);if(error.name!=='AbortError')result.textContent=error.message;if(responseProbe===probe)responseProbe=null;}
 };
 runMarker.onclick=async()=>{
  if(responseProbe||busy||down||state.inputPaused)return;
  runMarker.disabled=true;let probe=null;
  try{
   const status=await fetch('/api/marker-status');
   const markerState=status.ok?await status.json():{};
   if(!markerState.enabled||!markerState.runtimeEnabled||!markerState.settled)throw Error('Wait for the Android touch indicator to be enabled in the input runtime before running this probe');
   arm.onclick(null,true);probe=responseProbe;probe.scripted=true;
   await probe.ready;
   if(responseProbe!==probe)throw Error('Pixel observer no longer active');
   const p={x:x+16,y:y+16};probe.started=performance.now();probe.contact=p;probe.armed=false;
   let pulse,pulseBusy=false;
   try{await touch('down',p);pulse=setInterval(()=>{if(pulseBusy)return;pulseBusy=true;touch('move',p).finally(()=>pulseBusy=false);},250);await probe.done;}finally{clearInterval(pulse);await touch('up',p);}
  }catch(error){result.textContent=error.message;probe?.abort.abort();if(responseProbe===probe)responseProbe=null;}
  finally{setTimeout(()=>runMarker.disabled=false,700);}
 };
 runTap.onclick=async()=>{
  if(responseProbe||busy||down||state.inputPaused||!state.connected)return;
  runTap.disabled=true;let probe=null,p=null,attempted=false;
  try{
   p={x:Number(params.get('tapX')),y:Number(params.get('tapY'))};
   const holdMs=Number(params.get('tapHoldMs')||40);
   const expected=(params.get('baselineRgb')||'').split(',').map(Number),tolerance=Number(params.get('baselineTolerance')||12);
   if(!params.has('tapX')||!params.has('tapY')||!Number.isInteger(p.x)||!Number.isInteger(p.y)||p.x<0||p.y<0||p.x>=state.width||p.y>=state.height||!Number.isInteger(holdMs)||holdMs<1||holdMs>250)throw Error('Provide valid tapX, tapY and a 1–250 ms tapHoldMs');
   if(expected.length!==3||expected.some(v=>!Number.isInteger(v)||v<0||v>255)||!Number.isInteger(tolerance)||tolerance<0||tolerance>80)throw Error('Provide baselineRgb and a 0–80 baselineTolerance');
   if(!window.WebSocket)throw Error('Tap timing requires the persistent control channel');
   const status=await fetch('/api/marker-status');
   const markerState=status.ok?await status.json():{};
   if(markerState.enabled||markerState.runtimeEnabled!==false||!markerState.settled)throw Error('Disable the Android touch indicator and wait for the input runtime before measuring game feedback');
   arm.onclick(null,false);probe=responseProbe;probe.scripted=true;probe.holdMs=holdMs;
   await probe.ready;
   if(responseProbe!==probe||!state.connected||state.inputPaused||busy||down)throw Error('Tap probe no longer ready; no input sent');
   const pixel=probe.baseline.pixel,rgb=probe.baseline.format==='bgra'?[pixel[2],pixel[1],pixel[0]]:pixel.slice(0,3);
   if(rgb.some((v,i)=>Math.abs(v-expected[i])>tolerance))throw Error('Tap baseline changed; no input sent');
   probe.started=performance.now();probe.contact=p;probe.armed=false;attempted=true;
   await socketTouch('down',p);
   await new Promise(resolve=>setTimeout(resolve,holdMs));
   probe.released=performance.now();await socketTouch('up',p);attempted=false;
   await probe.done;
  }catch(error){result.textContent=error.message;probe?.abort.abort();if(responseProbe===probe)responseProbe=null;}
  finally{if(attempted)await socketTouch('up',p).catch(()=>{});setTimeout(()=>runTap.disabled=false,700);}
 };
 canvas.addEventListener('pointerdown',e=>{
  if(!responseProbe?.armed||state.inputPaused||busy||down)return;
  responseProbe.started=performance.now();responseProbe.contact=point(e);responseProbe.armed=false;
 },true);
 canvas.addEventListener('pointermove',e=>{
  const probe=responseProbe;if(!probe?.started||probe.firstMove!==undefined)return;
  const p=point(e);if(Math.hypot(p.x-probe.contact.x,p.y-probe.contact.y)>2)probe.firstMove=performance.now();
 },true);
 canvas.addEventListener('pointerup',()=>{if(responseProbe?.started)responseProbe.released=performance.now();},true);
 window.addEventListener('pagehide',()=>responseProbe?.abort.abort());
}

// Live pointer events are delivered immediately, not replayed on release.
let touchQueue=Promise.resolve(),touchBusy=false,lastPoint=null,lastSentPoint=null,lastSentAt=0;
let controlSocket=null,controlReady=null,controlSeq=0,controlPending=new Map();
function recordControl(phase,queuedAt,sentAt,completed,server={}){
 const timing={phase,queueMs:+(sentAt-queuedAt).toFixed(2),roundTripMs:+(completed-sentAt).toFixed(2)};
 if(server.receivedUs){timing.serverReceivedUs=server.receivedUs;timing.serverWorkMs=+( (server.completedUs-server.receivedUs)/1000).toFixed(2);timing.clientSentHostUs=Math.round((sentAt+direct.clockOffset)*1000);if(phase==='down'&&responseProbe?.started)responseProbe.serverDown=timing;}
 canvas.dataset.inputTiming=JSON.stringify(timing);
 const samples=JSON.parse(canvas.dataset.inputTimings||'[]');samples.push(timing);canvas.dataset.inputTimings=JSON.stringify(samples.slice(-20));
}
function connectControl(){
 if(controlReady)return controlReady;
 controlReady=(async()=>{
  await session();
  return await new Promise((resolve,reject)=>{
   const ws=new WebSocket('ws://'+location.host+'/control');controlSocket=ws;
   const timeout=setTimeout(()=>{ws.close();reject(Error('Live control connection timed out'));},5000);
   ws.onopen=()=>ws.send(JSON.stringify({type:'auth',token}));
   ws.onmessage=event=>{
    const message=JSON.parse(event.data);
    if(message.type==='ready'){canvas.dataset.controlTransport='websocket';clearTimeout(timeout);resolve(ws);return;}
    if(message.type==='unauthorized'){ws.close();reject(Error('Live control authentication expired'));return;}
    const pending=controlPending.get(message.id);if(!pending)return;controlPending.delete(message.id);clearTimeout(pending.timeout);
    recordControl(pending.phase,pending.queuedAt,pending.sentAt,performance.now(),message);
    message.error?pending.reject(Error(message.error)):pending.resolve();
   };
   ws.onclose=()=>{
    clearTimeout(timeout);if(controlSocket===ws){controlSocket=null;controlReady=null;}
    reject(Error('Live control disconnected'));
    for(const pending of controlPending.values()){clearTimeout(pending.timeout);pending.reject(Error('Live control disconnected; input was not retried'));}controlPending.clear();
   };
   ws.onerror=()=>ws.close();
  });
 })();
 controlReady.catch(()=>{controlReady=null;});return controlReady;
}
async function socketTouch(phase,p){
 const queuedAt=performance.now(),ws=await connectControl(),id=++controlSeq,sentAt=performance.now();
 return await new Promise((resolve,reject)=>{
  const timeout=setTimeout(()=>{controlPending.delete(id);ws.close();reject(Error('Live control acknowledgement timed out; input was not retried'));},3000);
  controlPending.set(id,{resolve,reject,timeout,phase,queuedAt,sentAt});
  ws.send(JSON.stringify({id,args:{action:'touch',phase,x:p.x,y:p.y}}));
  lastSentPoint=phase==='up'?null:{...p};lastSentAt=sentAt;
 });
}
function touch(phase,p){
 if(!mcpMode&&window.WebSocket)return socketTouch(phase,p).catch(e=>{errorEl.textContent=e.message;down=null;lastPoint=null;});
 const queuedAt=performance.now();
 touchQueue=touchQueue.then(async()=>{
  const sentAt=performance.now();
  const args={action:'touch',phase,x:p.x,y:p.y};
  if(mcpMode){await tool('android_input',args)}else{
  const send=()=>fetch('/api/input',{method:'POST',keepalive:phase==='up',headers:{'Content-Type':'application/json','X-Lab-Token':token},body:JSON.stringify(args)});
  let r=await send();if(r.status===403){await session();r=await send()}
  if(!r.ok)throw Error((await r.json()).error);
  }
  const completed=performance.now();
  recordControl(phase,queuedAt,sentAt,completed);
  lastSentPoint=phase==='up'?null:{...p};lastSentAt=completed;
 }).catch(e=>{errorEl.textContent=e.message;down=null;lastPoint=null});
 return touchQueue;
}
function endTouch(){if(!down)return;const p=lastPoint||down;down=null;lastPoint=null;touch('up',p)}
for(const surface of [screen,canvas]){
 surface.addEventListener('pointerdown',e=>{
  if(down||responseProbe?.scripted||!state.connected||state.inputPaused||busy||e.button!==0)return;
  surface.setPointerCapture(e.pointerId);down={...point(e),id:e.pointerId};lastPoint=down;touch('down',down);
 });
 surface.addEventListener('pointermove',e=>{if(down?.id===e.pointerId)lastPoint=point(e)});
 surface.addEventListener('pointerup',e=>{if(down?.id===e.pointerId){lastPoint=point(e);endTouch()}});
 surface.addEventListener('pointercancel',endTouch);
 surface.addEventListener('lostpointercapture',endTouch);
}
// Coalesce motion under backpressure; heartbeat releases abandoned sessions.
setInterval(()=>{if(!down||touchBusy)return;const p=lastPoint||down;if(lastSentPoint&&p.x===lastSentPoint.x&&p.y===lastSentPoint.y&&performance.now()-lastSentAt<250)return;touchBusy=true;touch('move',p).finally(()=>touchBusy=false)},8);
window.addEventListener('blur',endTouch);window.addEventListener('pagehide',endTouch);

document.querySelectorAll('[data-key]').forEach(b=>b.onclick=()=>input({action:'key',key:b.dataset.key}));document.querySelector('#stop').onclick=()=>input({action:state.inputPaused?'resume':'pause'});document.querySelector('#launch').onclick=()=>input({action:'launch'});
if(mcpMode)rpc('ui/initialize',{appInfo:{name:'Blustone Android',version:'0.2.0'},appCapabilities:{},protocolVersion:'2026-01-26'}).then(()=>{parent.postMessage({jsonrpc:'2.0',method:'ui/notifications/initialized'},'*');refresh()}).catch(e=>errorEl.textContent=e.message);else{refresh();if(directSupported)direct.start()}

if(!mcpMode&&window.WebSocket){connectControl().catch(()=>{});setInterval(()=>{if(controlSocket?.readyState===1)controlSocket.send(JSON.stringify({type:'ping'}));},20000);}
