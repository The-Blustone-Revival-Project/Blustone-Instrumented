// Android AVC/VP8 packets are decoded by the browser. No server transcoding.
class AndroidVideo {
  constructor(canvas){
    this.canvas=canvas;this.context=canvas.getContext('2d',{alpha:false,desynchronized:true});
    this.clockOffset=null;this.clockAt=0;this.calibrating=false;this.captureAges=[];this.frames=0;this.dropped=0;this.times=[];this.error='';this.codec='';this.stopped=false;
    this.receivedFrames=0;this.receivedBytes=0;this.lastPublishedAt=-Infinity;
  }
  get fps(){const now=performance.now();this.times=this.times.filter(t=>now-t<5000);return this.times.length>1?Math.round(1000*(this.times.length-1)/(this.times.at(-1)-this.times[0])):0}
  avcCodec(data){
    for(let i=0;i+7<data.length;i++){
      const n=data[i]===0&&data[i+1]===0?(data[i+2]===1?i+3:(data[i+2]===0&&data[i+3]===1?i+4:-1)):-1;
      if(n>=0&&(data[n]&31)===7)return 'avc1.'+[data[n+1],data[n+2],data[n+3]].map(x=>x.toString(16).padStart(2,'0')).join('');
    }
    throw Error('Missing AVC configuration');
  }
  async calibrateClock(){
    if(this.calibrating)return;
    this.calibrating=true;
    let best=Infinity,offset;
    try{
    for(let i=0;i<4;i++){
      const begin=performance.now(),r=await fetch('/api/clock'),clock=await r.json(),end=performance.now();
      if(end-begin<best){best=end-begin;offset=clock.monotonicUs/1000-(begin+end)/2}
    }
    if(this.clockOffset===null||Math.abs(offset-this.clockOffset)>best)this.captureAges=[];
    this.clockOffset=offset;this.clockAt=performance.now();
    this.canvas.dataset.clockUncertaintyMs=(best/2).toFixed(2);
    }finally{this.calibrating=false}
  }
  async start(){

    const CONFIG=1n<<63n,KEY=1n<<62n,MASK=KEY-1n;
    while(!this.stopped){
      let reader,decoder,deadline;
      const abort=new AbortController();
      try{
        await this.calibrateClock();
        if(!window.VideoDecoder)throw Error('Browser video decoding unavailable');
        const response=await fetch('/video',{signal:abort.signal});
        if(!response.ok)throw Error('Android video is starting');
        reader=response.body.getReader();
        let buffer=new Uint8Array(),header=false,wireCodec,config,configured=false,needKey=true;
        deadline=setTimeout(()=>abort.abort(),8000);
        decoder=new VideoDecoder({output:frame=>{
          clearTimeout(deadline);
          if(this.canvas.width!==frame.displayWidth||this.canvas.height!==frame.displayHeight){this.canvas.width=frame.displayWidth;this.canvas.height=frame.displayHeight}
          this.context.drawImage(frame,0,0);
          if(this.onFrame)this.onFrame(frame);
          if(performance.now()-this.clockAt>10000)this.calibrateClock().catch(()=>{});
          if(this.clockOffset!==null){
            const age=performance.now()+this.clockOffset-frame.timestamp/1000;
            if(age>=0)this.captureAges.push(age);if(this.captureAges.length>600)this.captureAges.shift();
            this.canvas.dataset.sourceToCanvasMs=age>=0?age.toFixed(2):'uncalibrated';
            const ages=[...this.captureAges].sort((a,b)=>a-b);this.canvas.dataset.sourceToCanvasP95Ms=ages.length?ages[Math.floor((ages.length-1)*.95)].toFixed(2):'uncalibrated';
          }
          frame.close();this.frames++;this.times.push(performance.now());
          if(this.times.length>600)this.times.splice(0,this.times.length-600);
          this.canvas.dataset.decodedFrames=this.frames;this.canvas.dataset.decodedAtMs=this.times.at(-1).toFixed(3);this.error='';
          const now=this.times.at(-1);
          if(now-this.lastPublishedAt>=500){this.lastPublishedAt=now;this.canvas.dataset.videoStats=JSON.stringify({receivedFrames:this.receivedFrames,receivedBytes:this.receivedBytes,decodedFrames:this.frames,decoderDropped:this.dropped,atMs:now,epochMs:performance.timeOrigin+now,pageOrigin:performance.timeOrigin});}
        },error:e=>{this.error=e.message;this.canvas.dataset.decoderError=e.message;if(/unsupported/i.test(e.message))this.canvas.dataset.codecUnsupported='true';abort.abort()}});
        while(!this.stopped){
          const part=await reader.read();if(part.done)break;
          this.receivedBytes+=part.value.length;
          const joined=new Uint8Array(buffer.length+part.value.length);joined.set(buffer);joined.set(part.value,buffer.length);buffer=joined;
          if(!header){if(buffer.length<12)continue;wireCodec=new DataView(buffer.buffer,buffer.byteOffset,12).getUint32(0);buffer=buffer.slice(12);header=true}
          while(buffer.length>=12){
            const view=new DataView(buffer.buffer,buffer.byteOffset,buffer.byteLength),flags=view.getBigUint64(0),size=view.getUint32(8);
            if(size>8388608)throw Error('Invalid video packet');if(buffer.length<12+size)break;
            let data=buffer.slice(12,12+size);buffer=buffer.slice(12+size);
            if(flags&CONFIG){
              config=data;this.codec=wireCodec===0x00767038?'vp8':this.avcCodec(config);
              const options={codec:this.codec,optimizeForLatency:true,hardwareAcceleration:'no-preference'};
              if(VideoDecoder.isConfigSupported&&!(await VideoDecoder.isConfigSupported(options)).supported){this.canvas.dataset.codecUnsupported='true';throw Error('Browser does not support '+this.codec);}
              decoder.configure(options);configured=true;needKey=true;continue;
            }
            this.receivedFrames++;
            if(!configured)continue;
            if(decoder.decodeQueueSize>4){this.dropped+=decoder.decodeQueueSize;throw Error('Decoder behind live edge; reconnecting')}
            const key=!!(flags&KEY);if(needKey&&!key)continue;
            if(key){const joined=new Uint8Array(config.length+data.length);joined.set(config);joined.set(data,config.length);data=joined;needKey=false}
            decoder.decode(new EncodedVideoChunk({type:key?'key':'delta',timestamp:Number(flags&MASK),data}));
          }
        }
      }catch(e){this.error=e.message;this.canvas.dataset.videoError=e.message}
      finally{clearTimeout(deadline);if(reader)await reader.cancel().catch(()=>{});if(decoder&&decoder.state!=='closed')decoder.close()}
      await new Promise(resolve=>setTimeout(resolve,500));
    }
  }
}
