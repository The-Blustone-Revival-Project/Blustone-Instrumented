import json,shlex,subprocess
from pathlib import Path
commands=json.loads(Path('/src/build/compile_commands.json').read_text())
e=next(v for v in commands if v['file'].endswith('d3d12_bufmgr.cpp'))
args=e.get('arguments') or shlex.split(e['command']);clean=[];i=0
while i<len(args):
 a=args[i]
 if a in ('-o','-MF','-MQ','-MT'):i+=2;continue
 if a in ('-c','-MD','-MMD') or a.endswith('d3d12_bufmgr.cpp'):i+=1;continue
 clean.append(a);i+=1
clean+=['/tmp/test_exact_queued_resources.cpp','-o','/tmp/test_exact_queued_resources']
subprocess.run(clean,cwd=e['directory'],check=True)
subprocess.run(['/tmp/test_exact_queued_resources'],check=True)
