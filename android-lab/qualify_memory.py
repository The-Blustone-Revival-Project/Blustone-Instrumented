"""Bounded isolated-lab sampler; read-only unless explicit stop guards are requested."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent

def timing_discontinuity(previous_epoch, epoch, interval):
 if previous_epoch is None:return False
 elapsed=epoch-previous_epoch
 # Clock rollback and suspend/observation gaps cannot qualify continuous FPS.
 return not math.isfinite(elapsed) or elapsed<=0 or elapsed>max(30,2*interval)

def verify_workload(row):
 # A bridge restart clears cached appPid without terminating the game. Confirm
 # absence in the isolated guest before triggering the optional stop guard.
 try:
  result=subprocess.run(['docker','compose','-f',str(ROOT/'compose.yaml'),'exec','-T','android','adb','-s','emulator-5554','shell','pidof','com.vshower.prd_sr.instrumented'],capture_output=True,timeout=5)
  pids=result.stdout.decode(errors='replace').split()
  if result.returncode==0 and len(pids)==1 and pids[0].isdigit():
   row.update(appPid=pids[0],workloadVerifiedBy='guest-adb')
  elif result.returncode in (0,1) and not pids and not result.stderr.strip():
   row['workloadMissing']=True
  else:row['workloadUncertain']=True
 except (subprocess.TimeoutExpired,OSError):row['workloadUncertain']=True

READ="""import json,pathlib
root=pathlib.Path('/sys/fs/cgroup')
stat=dict(line.split() for line in (root/'memory.stat').read_text().splitlines())
processes=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if not (p/'comm').read_text().startswith('qemu-system'):continue
  values=dict(line.split(':',1) for line in (p/'status').read_text().splitlines() if ':' in line)
  processes.append({'pid':int(p.name),'state':values['State'].strip(),'rssKb':int(values.get('VmRSS','0 kB').split()[0]),'swapKb':int(values.get('VmSwap','0 kB').split()[0])})
 except (OSError,ValueError):pass
print(json.dumps({'current':int((root/'memory.current').read_text()),'swap':int((root/'memory.swap.current').read_text()),'anon':int(stat.get('anon',0)),'file':int(stat.get('file',0)),'qemu':processes}))"""

def stop_lab(output,reason):
 event={'labStopRequested':True,'reason':reason}
 try:
  stopped=subprocess.run(['docker','compose','-f',str(ROOT/'compose.yaml'),'stop','bridge','server','android'],capture_output=True,timeout=50)
  event['exitCode']=stopped.returncode
 except subprocess.TimeoutExpired:
  event['observationTimedOut']=True  # Inspect actual containers; never infer terminal state.
 output.write(json.dumps(event)+'\n');output.flush();print(json.dumps(event),flush=True)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--samples',type=int,default=21);p.add_argument('--interval',type=float,default=30);p.add_argument('--output',type=Path,required=True);p.add_argument('--require-game',action='store_true');p.add_argument('--stop-on-limit',action='store_true',help='Stop only this lab, preserving volumes, when measured anonymous memory exceeds7GiB');p.add_argument('--stop-after-run',action='store_true',help='Stop this diagnostic lab when the bounded run ends; preserve all volumes');a=p.parse_args()
 if not 1<=a.samples<=120 or not 1<=a.interval<=60:raise ValueError('Bounded samples/interval required')
 target=a.output.resolve();allowed=(ROOT.parent/'local').resolve()
 if not target.is_relative_to(allowed):raise ValueError('Keep evidence under this checkout local directory')
 target.parent.mkdir(parents=True,exist_ok=True)
 with target.open('x',encoding='utf-8') as output:
  previous_epoch=None
  for index in range(a.samples):
   started=time.monotonic();row={'index':index,'utcEpoch':time.time()}
   if timing_discontinuity(previous_epoch,row['utcEpoch'],a.interval):
    row.update(timingDiscontinuity=True,previousEpoch=previous_epoch)
    output.write(json.dumps(row)+'\n');output.flush();print(json.dumps(row),flush=True)
    if a.stop_after_run:stop_lab(output,'diagnostic-timing-discontinuity')
    print('Sampling invalidated by clock change or observation gap; runtime is not restarted',flush=True);return
   previous_epoch=row['utcEpoch']
   try:
    result=subprocess.run(['docker','compose','-f',str(ROOT/'compose.yaml'),'exec','-T','android','python3','-c',READ],capture_output=True,check=True,timeout=10);row.update(json.loads(result.stdout))
    with urlopen('http://127.0.0.1:18081/api/status',timeout=3) as reply:
     status=json.load(reply);row.update(capture=status['video'].get('captureBackend'),appPid=status['appPid'],nativeFps=status['renderFps'],encodedFps=status['video']['fps'])
   except Exception as error:row['error']=str(error)[:200]
   if a.require_game and index>0 and 'appPid' in row and not row['appPid']:verify_workload(row)
   output.write(json.dumps(row)+'\n');output.flush();print(json.dumps(row),flush=True)
   if row.get('workloadMissing'):
    if a.stop_after_run:stop_lab(output,'diagnostic-workload-missing')
    print('Sampling stopped: no eligible game process reported; inspect current process state before retry',flush=True);return
   if row.get('anon',0)>7*1024**3 or ('qemu' in row and not any(q['state'][0]!='Z' for q in row['qemu'])):
    if a.stop_after_run or (a.stop_on_limit and row.get('anon',0)>7*1024**3):
     stop_lab(output,'measured-anonymous-memory-above7GiB' if row.get('anon',0)>7*1024**3 else 'no-live-emulator')
    print('Sampling stopped: memory pressure or no live emulator; runtime was not restarted',flush=True);return
   if index+1<a.samples:time.sleep(max(0,a.interval-(time.monotonic()-started)))
  if a.stop_after_run:stop_lab(output,'bounded-diagnostic-finished')

if __name__=='__main__':main()
