"""Run the existing hash-guarded graphics preset against only the Linux lab."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen

os.environ['BLUSTONE_LAB_URL']='http://127.0.0.1:18181'
import graphics_mode as graphics

LAB=Path(__file__).resolve().parent
ANDROID='blustone-linux-android'

def run(command,check=True,timeout=180):
    if command[0]=='linux-lab':
        args=command[1:]
        if args[:3]==['exec','-T','android']:
            command=['podman','exec',ANDROID,*args[3:]]
        elif args[0]=='cp' and args[-1].startswith('android:'):
            command=['podman','cp',args[1],ANDROID+args[-1][7:]]
        elif args==['stop','bridge','server','android']:
            subprocess.run(['podman','exec',ANDROID,'adb','-s','emulator-5554','emu','kill'],capture_output=True,timeout=10)
            command=['podman','stop','-t','5','blustone-linux-bridge','blustone-linux-server',ANDROID]
        elif args==['up','-d']:
            command=[sys.executable,str(LAB/'linux.py'),'start']
        else:
            raise RuntimeError('Unexpected graphics operation; refused')
    return subprocess.run(command,capture_output=True,check=check,timeout=timeout)

def wait_ready():
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        try:
            with urlopen('http://127.0.0.1:18181/api/status',timeout=3) as reply:
                if json.load(reply)['ready']:return
        except Exception:pass
        time.sleep(1)
    raise RuntimeError('Linux Android lab did not become ready; backups preserved')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['fast','strict'])
    args=parser.parse_args()
    details=json.loads(run(['podman','inspect',ANDROID]).stdout)[0]
    if not any(m.get('Destination')=='/lab' and Path(m['Source']).resolve()==LAB for m in details['Mounts']):
        raise RuntimeError('Container is not mounted from this lab checkout')
    graphics.run=run
    graphics.active_compose=lambda:['linux-lab']
    graphics.wait_ready=wait_ready
    with urlopen('http://127.0.0.1:18181/api/status',timeout=3) as reply:
        was_paused=json.load(reply)['inputPaused']
    graphics.switch(args.mode)
    # The existing switch pauses bounded inputs while modifying its driver.
    from control import call
    call('android_input',{'action':'pause' if was_paused else 'resume'})

if __name__=='__main__':main()
