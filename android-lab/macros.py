"""Bounded, cancellable Android-only sequences with private checkpoints."""
from contextlib import ExitStack
import io
import json
from pathlib import Path
import re
import threading
import time
import uuid
from PIL import Image

STEP_SCHEMA={'type':'object','required':['op'],'additionalProperties':False,'properties':{
    'op':{'enum':['tap','swipe','key','wait','wait_for','capture']},
    **{k:{'type':'integer','minimum':0} for k in ['x','y','x2','y2']},
    'duration':{'type':'integer','minimum':50,'maximum':1500},
    'hold_ms':{'type':'integer','minimum':0,'maximum':1500},
    'key':{'enum':['back','home','overview']},
    'ms':{'type':'integer','minimum':0,'maximum':10000},
    'timeout_ms':{'type':'integer','minimum':100,'maximum':30000},
    'poll_ms':{'type':'integer','minimum':100,'maximum':1000},
    'repeat':{'type':'integer','minimum':1,'maximum':200},
    'interval_ms':{'type':'integer','minimum':40,'maximum':2000},
    'label':{'type':'string','pattern':'^[a-zA-Z0-9_-]{1,40}$'},
    'check_source':{'enum':['stream']},
    'check':{'type':'array','maxItems':8,'items':{'type':'object','required':['x','y','rgb'],
        'additionalProperties':False,'properties':{'x':{'type':'integer','minimum':0},
        'y':{'type':'integer','minimum':0},'rgb':{'type':'array','minItems':3,'maxItems':3,
        'items':{'type':'integer','minimum':0,'maximum':255}},
        'tolerance':{'type':'integer','minimum':0,'maximum':80}}}}}}


def number(value, lo, hi, label):
    if type(value) is not int or not lo<=value<=hi:
        raise ValueError(f'{label} must be an integer from {lo} to {hi}')
    return value


def validate(steps,width,height):
    if type(steps) is not list or not 1<=len(steps)<=100:
        raise ValueError('Provide 1 to 100 sequence steps')
    controls=0;duration=0
    allowed={'tap','swipe','key','wait','wait_for','capture'}
    result=[]
    for source in steps:
        if type(source) is not dict or source.get('op') not in allowed:
            raise ValueError('Unsupported sequence step')
        step=dict(source);op=step['op']
        if set(step)-{'op','x','y','x2','y2','duration','hold_ms','key','ms','repeat','interval_ms','label','check','timeout_ms','poll_ms','check_source'}:
            raise ValueError('Unknown sequence field')
        if op in ('tap','swipe'):
            for name,limit in [('x',width),('y',height)]+([('x2',width),('y2',height)] if op=='swipe' else []):
                number(step.get(name),0,limit-1,name)
        if op=='swipe':
            duration+=number(step.get('duration'),50,1500,'duration')
            duration+=number(step.get('hold_ms',0),0,1500,'hold_ms')
        elif 'hold_ms' in step:
            raise ValueError('hold_ms requires a swipe')
        if op=='key' and step.get('key') not in ('back','home','overview'):
            raise ValueError('Unsupported Android key')
        if op=='wait':duration+=number(step.get('ms'),0,10000,'ms')
        if op=='wait_for':
            duration+=number(step.get('timeout_ms',10000),100,30000,'timeout_ms')
            number(step.get('poll_ms',200),100,1000,'poll_ms')
        count=number(step.get('repeat',1),1,200,'repeat')
        if op not in ('tap','key') and count!=1:
            raise ValueError('Only taps and keys can repeat')
        interval=number(step.get('interval_ms',100),40,2000,'interval_ms')
        if op in ('tap','key','swipe'):
            controls+=count
            duration+=count*(interval+40)
        if op=='capture' and not re.fullmatch(r'[a-zA-Z0-9_-]{1,40}',step.get('label','')):
            raise ValueError('Capture label must use 1-40 letters, numbers, underscores or hyphens')
        checks=step.get('check',[])
        if 'check_source' in step:
            if step['check_source']!='stream' or op not in ('tap','wait_for') or not checks:
                raise ValueError('Stream checks require a tap or wait_for with visual checkpoints')
            if op=='tap':
                duration+=count*number(step.get('timeout_ms',10000),100,30000,'timeout_ms')
        if op=='wait_for' and not checks:raise ValueError('wait_for requires visual checkpoints')
        if type(checks) is not list or len(checks)>8:
            raise ValueError('A checkpoint allows up to eight expected pixels')
        for point in checks:
            if type(point) is not dict or set(point)-{'x','y','rgb','tolerance'}:
                raise ValueError('Invalid pixel checkpoint')
            number(point.get('x'),0,width-1,'check.x');number(point.get('y'),0,height-1,'check.y')
            if type(point.get('rgb')) is not list or len(point['rgb'])!=3:
                raise ValueError('Expected RGB triplet')
            for channel in point['rgb']:number(channel,0,255,'RGB')
            number(point.get('tolerance',20),0,80,'tolerance')
        step['repeat']=count;step['interval_ms']=interval
        result.append(step)
    if controls>500 or duration>120000:
        raise ValueError('Sequence exceeds 500 controls or 120 seconds')
    return result


class Macros:
    def __init__(self, action, status, capture, directory, pixel_check=None, stream=None):
        self.action,self.status,self.capture=action,status,capture
        self.pixel_check=pixel_check
        self.stream=stream
        self.directory=Path(directory)
        self.lock=threading.Lock()
        self.job=None
        self.cancel_event=threading.Event()
        if self.directory.is_dir():
            for folder in self.directory.iterdir():
                if re.fullmatch('[0-9a-f]{32}',folder.name) and folder.is_dir() and not (folder/'result.json').exists():
                    (folder/'result.json').write_text(json.dumps(dict(id=folder.name,state='interrupted',
                        controls=None,step=None,error='Bridge restarted; sequence was not resumed')))

    def active(self):
        with self.lock:
            return self.job['id'] if self.job and self.job['state']=='running' else None

    def snapshot(self, job_id=None):
        with self.lock:
            if not self.job and not job_id:return {'state':'idle'}
            if not self.job or job_id and job_id!=self.job['id']:
                if job_id and re.fullmatch('[0-9a-f]{32}',job_id):
                    path=self.directory/job_id/'result.json'
                    if path.is_file():return json.loads(path.read_text())
                raise ValueError('Unknown sequence')
            return json.loads(json.dumps(self.job))

    def start(self, steps):
        state=self.status()
        if not state['connected'] or state['inputPaused'] or state.get('manualTouchActive'):
            raise ValueError('Android inputs are unavailable or stopped')
        steps=validate(steps,state['width'],state['height'])
        if self.stream is None and any(step.get('check_source')=='stream' for step in steps):
            raise ValueError('Stream checks are unavailable on this bridge')
        with self.lock:
            if self.job and self.job['state']=='running':
                raise ValueError('Another sequence is running; cancel it first')
            job_id=uuid.uuid4().hex
            self.directory.joinpath(job_id).mkdir(parents=True)
            (self.directory/job_id/'sequence.json').write_text(json.dumps(steps,indent=2))
            self.job=dict(id=job_id,state='running',step=0,controls=0,steps=len(steps),captures=[],error=None,
                submittedAt=time.time(),display={'width':state['width'],'height':state['height']},events=[])
            self.cancel_event=threading.Event()
        threading.Thread(target=self.run,args=(job_id,steps,(state['width'],state['height'])),daemon=True).start()
        return self.snapshot(job_id)

    def cancel(self):
        with self.lock:
            self.cancel_event.set()
            return json.loads(json.dumps(self.job)) if self.job else {'state':'idle'}

    def check(self, job_id, dimensions):
        if self.cancel_event.is_set():raise InterruptedError('Sequence cancelled')
        state=self.status()
        if not state['connected'] or state['inputPaused'] or state.get('manualTouchActive'):
            raise InterruptedError('Android disconnected or input stopped')
        if (state['width'],state['height'])!=dimensions:
            raise InterruptedError('Android resolution changed')

    def run(self, job_id, steps, dimensions):
        started=time.monotonic()
        with self.lock:
            self.job['startedMonotonicUs']=round(started*1_000_000)
        folder=self.directory/job_id
        terminal='completed';error_text=None
        subscriptions=ExitStack()
        try:
            if any(step.get('check_source')=='stream' for step in steps):
                subscriptions.enter_context(self.stream.jpeg_subscription())
            for index,step in enumerate(steps):
                if time.monotonic()-started>120:raise InterruptedError('Sequence time limit reached')
                self.check(job_id,dimensions)
                with self.lock:self.job['step']=index+1
                next_at=time.monotonic()
                for repeat in range(step['repeat']):
                    if time.monotonic()-started>120:raise InterruptedError('Sequence time limit reached')
                    self.check(job_id,dimensions)
                    if self.cancel_event.wait(max(0,next_at-time.monotonic())):
                        raise InterruptedError('Sequence cancelled')
                    next_at=time.monotonic()+step['interval_ms']/1000
                    if step.get('check'):
                        deadline=time.monotonic()+step.get('timeout_ms',10000)/1000
                        from_stream=step.get('check_source')=='stream'
                        sequence=self.stream.next_jpeg(-1,0)[0] if from_stream else 0
                        image=None
                        while True:
                            self.check(job_id,dimensions)
                            if from_stream:
                                next_sequence,raw=self.stream.next_jpeg(sequence,max(0,min(.05,deadline-time.monotonic())))
                                matched=False
                                if next_sequence>sequence and raw:
                                    sequence=next_sequence
                                    image=Image.open(io.BytesIO(raw)).convert('RGB')
                                    matched=image.size==dimensions and all(
                                        all(abs(a-b)<=point.get('tolerance',20) for a,b in
                                            zip(image.getpixel((point['x'],point['y'])),point['rgb']))
                                        for point in step['check'])
                                if matched and time.monotonic()<deadline:
                                    break
                                if time.monotonic()>=deadline:
                                    if image is not None:
                                        name=f'{index+1:03d}-checkpoint-failed.png'
                                        image.save(folder/name)
                                        with self.lock:
                                            self.job['captures'].append(f'/captures/{job_id}/{name}')
                                    raise InterruptedError(f'Visual checkpoint failed at step {index+1}; no further input')
                                continue
                            if self.pixel_check:
                                matched,failure_capture=self.pixel_check(step['check'])
                            else:
                                raw=self.capture();image=Image.open(io.BytesIO(raw)).convert('RGB')
                                matched=all(all(abs(a-b)<=point.get('tolerance',20) for a,b in
                                    zip(image.getpixel((point['x'],point['y'])),point['rgb'])) for point in step['check'])
                                failure_capture=lambda:raw
                            if matched:break
                            if step['op']!='wait_for' or time.monotonic()>=deadline:
                                name=f'{index+1:03d}-checkpoint-failed.png';(folder/name).write_bytes(failure_capture())
                                with self.lock:self.job['captures'].append(f'/captures/{job_id}/{name}')
                                raise InterruptedError(f'Visual checkpoint failed at step {index+1}; no further input')
                            if self.cancel_event.wait(step.get('poll_ms',200)/1000):raise InterruptedError('Sequence cancelled')
                    # A frame wait can overlap cancellation, manual ownership or
                    # disconnect. Recheck immediately before any following input.
                    self.check(job_id,dimensions)
                    op=step['op']
                    if op=='wait_for':continue
                    elif op=='capture':
                        name=f'{index+1:03d}-{step["label"]}.png'
                        (folder/name).write_bytes(self.capture())
                        with self.lock:self.job['captures'].append(f'/captures/{job_id}/{name}')
                    elif op=='wait':
                        if self.cancel_event.wait(step['ms']/1000):raise InterruptedError('Sequence cancelled')
                    else:
                        args={k:v for k,v in step.items() if k in ('x','y','x2','y2','duration','hold_ms','key')}
                        offset=round((time.monotonic()-started)*1000,3)
                        self.action({'action':op,**args},owner=job_id)
                        with self.lock:
                            self.job['controls']+=1
                            self.job['events'].append({'step':index+1,'repeat':repeat+1,'op':op,
                                'atMs':offset,'doneMs':round((time.monotonic()-started)*1000,3),'delivery':'sent'})
        except InterruptedError as error:
            terminal='cancelled';error_text=str(error)
        except Exception as error:
            terminal='failed';error_text=str(error)[:300]
        finally:
            subscriptions.close()
            with self.lock:
                self.job.update(state=terminal,error=error_text)
                self.job['seconds']=round(time.monotonic()-started,3)
                record=json.loads(json.dumps(self.job))
            (folder/'result.json').write_text(json.dumps(record,indent=2))
