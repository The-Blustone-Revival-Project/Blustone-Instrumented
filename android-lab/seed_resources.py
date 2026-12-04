"""Create-only, hash-verified resource bootstrap for the isolated Android lab.

No account, preference, LevelDB or native-library files are modified. The app
must be stopped. Every adb call runs INSIDE the named Compose Android service.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import zipfile

LAB = Path(__file__).resolve().parent
SERVER = LAB.parent.parent / 'Blustone-Server'
PRIVATE = LAB.parent / 'local/android-lab'
PACKAGE = 'com.vshower.prd_sr.instrumented'
LINUX = os.environ.get('BLUSTONE_LAB_ENGINE') == 'podman'
PREFIX = ['podman','exec','blustone-linux-android'] if LINUX else ['docker','compose','-f',str(LAB/'compose.yaml'),'exec','-T','android']


def android(*args, check=True, timeout=60):
    return subprocess.run([*PREFIX,'adb','-s','emulator-5554',*args],
        check=check, capture_output=True, timeout=timeout)


def hashes(names):
    if not names:
        return {}
    data = android('shell','run-as',PACKAGE,'sha256sum',
                   *['files/local/'+name for name in names]).stdout.decode()
    return {Path(line.split()[-1]).name:line.split()[0] for line in data.splitlines()}


def main():
    profile = json.loads((SERVER/'config/game-data.json').read_text())
    registry = {row['destination']:row for row in json.loads(
        (SERVER/'resources/manifests/imported-files.json').read_text())}
    names = profile['env']['BLUSTONE_PACKAGE_NAMES'].split(',')
    if len(names)!=profile['expectedPackages'] or len(set(names))!=len(names):
        raise RuntimeError('Invalid resource selection')
    rows = []
    for name in names:
        if not re.fullmatch(r'[A-Za-z0-9_.-]+\.jet',name):
            raise RuntimeError('Unsafe resource name')
        source = next(SERVER/d/name for d in ('resources/runtime/packages','resources/runtime/assets')
                      if (SERVER/d/name).is_file())
        if not source.resolve().is_relative_to(SERVER.resolve()):
            raise RuntimeError('Resource outside Server checkout')
        expected = registry[source.relative_to(SERVER).as_posix()]
        with source.open('rb') as stream:
            digest = hashlib.file_digest(stream,'sha256').hexdigest()
        if source.stat().st_size!=expected['bytes'] or digest!=expected['sha256']:
            raise RuntimeError('Resource integrity mismatch: '+name)
        rows.append({'name':name,'sha256':digest,'bytes':expected['bytes'],'source':source})
    running = android('shell','pidof',PACKAGE,check=False)
    if running.returncode==0 and running.stdout.strip():
        raise RuntimeError('Stop the lab game before resource bootstrap. No files changed.')
    android('shell','run-as',PACKAGE,'mkdir','-p','files/local')
    existing = set(android('shell','run-as',PACKAGE,'ls','files/local').stdout.decode().splitlines())
    present = hashes([name for name in names if name in existing])
    if any(present.get(row['name'])!=row['sha256'] for row in rows if row['name'] in existing):
        raise RuntimeError('Existing resource differs; refused to overwrite')
    missing = [row for row in rows if row['name'] not in existing]
    PRIVATE.mkdir(parents=True,exist_ok=True)
    stamp = str(time.time_ns())
    plan = PRIVATE/f'resource-bootstrap-{stamp}.json'
    record = {'createOnly':True,'app':PACKAGE,'serial':'emulator-5554',
              'newFiles':[{k:v for k,v in row.items() if k!='source'} for row in missing]}
    plan.write_text(json.dumps(record,indent=2))
    if missing:
        archive = PRIVATE/f'resource-bootstrap-{stamp}.zip'
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_STORED) as output:
            for row in missing:
                output.write(row['source'],row['name'])
        # Fixed staging paths are confined to the lab; the target is create-only.
        copy = ['podman','cp',str(archive),'blustone-linux-android:/tmp/verified-resources.zip'] if LINUX else [
            'docker','compose','-f',str(LAB/'compose.yaml'),'cp',str(archive),'android:/tmp/verified-resources.zip']
        subprocess.run(copy,check=True,timeout=90,capture_output=True)
        android('push','/tmp/verified-resources.zip','/data/local/tmp/verified-resources.zip')
        android('shell','run-as',PACKAGE,'unzip','-n','/data/local/tmp/verified-resources.zip','-d','files/local')
    actual = hashes(names)
    if any(actual.get(row['name'])!=row['sha256'] for row in rows):
        raise RuntimeError('Post-copy verification failed; plan and staged archive retained')
    record['verifiedFiles'] = len(rows)
    plan.write_text(json.dumps(record,indent=2))
    print(f'Verified {len(rows)} resources in Docker Android; added {len(missing)}, overwrote zero.')
    print('Create-only rollback inventory:',plan)


if __name__=='__main__':
    main()
