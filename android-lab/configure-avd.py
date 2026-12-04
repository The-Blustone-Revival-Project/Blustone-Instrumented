"""Set supported emulator hardware options; preserve the previous lab config."""
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time

path=Path('/home/androidusr/emulator/config.ini')
transport=os.environ.get('LAB_GL_TRANSPORT','asg')
vsync=os.environ.get('LAB_VSYNC_RATE','120')
asg_step=os.environ.get('LAB_ASG_WRITE_STEP_SIZE','4096')
if vsync not in ('60','120'):raise RuntimeError('Unsupported display pacing')
if transport not in ('pipe','asg'):raise RuntimeError('Unsupported graphics transport')
if asg_step not in ('4096','8192','16384','32768','65536'):raise RuntimeError('Unsupported ASG write step')
if path.is_file():
    original=path.read_text(encoding='utf-8')
    settings={'hw.gltransport':transport,'hw.lcd.width':'720','hw.lcd.height':'1280','hw.lcd.density':'320','hw.lcd.vsync':vsync,'hw.gltransport.asg.writeBufferSize':'1048576','hw.gltransport.asg.writeStepSize':asg_step,'hw.gltransport.asg.dataRingSize':'32768'}
    updated=original
    for key,value in settings.items():
        pattern=r'(?m)^'+re.escape(key)+r'\s*=.*$'
        line=key+' = '+value
        updated=re.sub(pattern,line,updated) if re.search(pattern,updated) else updated+'\n'+line+'\n'
    if updated!=original:
        backup=path.parent/'lab-config-backups'/str(time.time_ns())
        backup.mkdir(parents=True)
        shutil.copy2(path,backup/'config.ini')
        (backup/'change.json').write_text(json.dumps(settings,indent=2))
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as stage:
            stage.write(updated);stage.flush();os.fsync(stage.fileno());name=stage.name
        os.replace(name,path)
    print('Lab AVD graphics transport:',transport,flush=True)
