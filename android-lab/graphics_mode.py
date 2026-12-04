"""Switch only the Docker lab between fast playback and strict GL diagnostics.

Changing mode cold-restarts the lab and restores its previous app-running state.
The APK, save state and BlueStacks are never modified. The supported API30 x86
guest driver has a reversible host-error query stub; local error-state handling remains.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent
BASE_COMPOSE=['docker','compose','-f',str(ROOT/'compose.yaml')]
COMPOSE=BASE_COMPOSE.copy()
ADB=COMPOSE+['exec','-T','android','adb','-s','emulator-5554']
LIB='/vendor/lib/libGLESv2_enc.so'
COMMON='/vendor/lib/libOpenglSystemCommon.so'
COMMON_STRICT='f61b97bc8616053c5fd9ad172095187faae32f0fcbc619fe8d73105e63cbfa8c'
COMMON_LEGACY_FAST='469de5885a6a5a27ebd025654ac007dbcea7a40033e85199ff53c85b79fd5109'
HASHES={'strict':'18332344d6ab2edd2b7aa3fc10bd6d4961e1dbebfdae781491b03cabd5ae0ed5',
        'fast':'3e7d5580d02bb798bace8ed4b97f0cf098c31c1af9953bb33eff348de122b65d'}
LEGACY_FAST='9d6135a82201630ad20ee4df8b96f620680179b0e2e498183f5a7216c9b0549c'
# Current-program state is already maintained by the stock s_glUseProgram.
# Fast getter reads ctx->m_state(+6e0)->currentProgram(+f0), then returns.
# Other enums restore the stolen prologue and continue the original function.
CACHE_CODE=bytes.fromhex('8b4424083d8d8b0000751f8b4424048b80e006000085c074118b88f00000008b44240c85c074038908c35589e55357e9a12affff')
CACHE_ORIGINAL=bytes.fromhex('0000008b4508e8000000005b81c361f50100894c24288bb8b00600008bb0ac0600008b078944241083ec0c57e85fde010083c410')
PATCHES=[(0x40bd0,bytes.fromhex('5589e5'),bytes.fromhex('31c0c3')),
         (0x336b0,bytes.fromhex('5589e55357'),bytes.fromhex('e92bd50000')),
         (0x40be0,CACHE_ORIGINAL,CACHE_CODE)]
LEGACY_SIMPLE_FAST='66f35dfe95ac53058c8bd1fd16fe3ed56c3a9db32492824678aa543abb5d0b63' 
LEGACY_PATCHES=[(0x259dc,bytes.fromhex('ff975c070000'),b'\x90'*6),
         (0x259fd,bytes.fromhex('740a'),b'\x90'*2)]


def digest(data):return hashlib.sha256(data).hexdigest()


def mode_of(data):
    sha=digest(data)
    if sha in (LEGACY_FAST,LEGACY_SIMPLE_FAST):return 'fast-legacy'
    return next((mode for mode,expected in HASHES.items() if sha==expected),None)


def convert(data,mode):
    if mode not in HASHES:raise ValueError('Unsupported graphics mode')
    previous=mode_of(data)
    if previous is None:raise ValueError('Unknown guest driver; refused to modify')
    changed=bytearray(data)
    if digest(data)==LEGACY_FAST:
        for offset,strict,fast in LEGACY_PATCHES:changed[offset:offset+len(strict)]=strict
    for offset,strict,fast in PATCHES:
        changed[offset:offset+len(strict)]=fast if mode=='fast' else strict
    if digest(changed)!=HASHES[mode]:raise ValueError('Graphics mode patch failed verification')
    return bytes(changed)


def run(command,check=True,timeout=180):
    if command[:2]==['docker','compose'] and 'up' in command[2:]:
        ensure_kvm()
    result=subprocess.run(command,capture_output=True,timeout=timeout)
    if check and result.returncode:
        raise RuntimeError((result.stderr+result.stdout).decode(errors='replace')[-1500:])
    return result

def ensure_kvm():
    """Docker Desktop recreates its backend; a prior KVM device is not durable."""
    if os.name!='nt':return
    # Wake/query the actual engine before loading the module into its current VM.
    ready=subprocess.run(['docker','info','--format','{{.ServerVersion}}'],capture_output=True,timeout=30)
    if ready.returncode or not ready.stdout.strip():
        raise RuntimeError('Docker engine is not ready; KVM/runtime were not started')
    result=subprocess.run(['wsl','-d','docker-desktop','-u','root','--','sh','-c',
        'test -c /dev/kvm || modprobe kvm_intel; test -c /dev/kvm && chmod 660 /dev/kvm'],capture_output=True,timeout=30)
    if result.returncode:
        raise RuntimeError('Docker backend KVM initialization failed; no WSL restart attempted')


def adb(*args,**kw):return run(ADB+list(args),**kw)


def wait_boot():
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        try:
            boot=adb('shell','getprop','sys.boot_completed',check=False,timeout=5)
            if boot.returncode==0 and boot.stdout.strip()==b'1':
                display=adb('shell','wm','size',check=False,timeout=5)
                if display.returncode==0 and b'Physical size:' in display.stdout:return
        except subprocess.TimeoutExpired:
            pass  # A single offline ADB observation is not a failed Android boot.
        time.sleep(2)
    raise RuntimeError('Lab Android boot timeout; volumes and graphics backup preserved')


def wait_ready():
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        try:
            with urlopen('http://127.0.0.1:18081/api/status',timeout=3) as reply:
                if json.load(reply)['ready']:return
        except Exception:pass
        time.sleep(2)
    raise RuntimeError('Lab bridge/replica readiness timeout; preserved volumes retained')


def compose_from_labels(labels):
    files=labels.get('com.docker.compose.project.config_files','')
    if not files:raise ValueError('Existing lab container has no Compose provenance; refused restart')
    command=['docker','compose']
    paths=[Path(name).resolve() for name in files.split(',')]
    if not paths or paths[0]!=(ROOT/'compose.yaml').resolve():
        raise ValueError('Unexpected lab base configuration; refused restart')
    for path in paths:
        if not path.is_relative_to(ROOT.resolve()) or path.suffix not in ('.yaml','.yml') or not path.is_file():
            raise ValueError('Compose provenance is outside this lab or missing; refused restart')
        command.extend(['-f',str(path)])
    return command


def active_compose():
    ids=run(BASE_COMPOSE+['ps','-a','-q','android']).stdout.decode().split()
    if not ids:return BASE_COMPOSE.copy()
    if len(ids)!=1:raise ValueError('Ambiguous lab runtime; refused restart')
    details=json.loads(run(['docker','inspect',ids[0]]).stdout)
    return compose_from_labels(details[0]['Config']['Labels'])

def verify_driver_mode(mode):
    driver=adb('exec-out','su','0','cat',LIB).stdout
    common=adb('exec-out','su','0','cat',COMMON).stdout
    if mode_of(driver)!=mode or digest(common)!=COMMON_STRICT:
        raise RuntimeError('Graphics preset did not survive the cold restart')


def switch(mode,launch=False):
    global COMPOSE,ADB
    # Preserve image, transport, capture and namespace-dependent service overlays.
    COMPOSE=active_compose()
    ADB=COMPOSE+['exec','-T','android','adb','-s','emulator-5554']
    wait_boot()
    original=adb('exec-out','su','0','cat',LIB).stdout
    before=mode_of(original)
    if before is None:raise ValueError('Unrecognized lab guest driver; refused to modify')
    common=adb('exec-out','su','0','cat',COMMON).stdout
    if digest(common) not in (COMMON_STRICT,COMMON_LEGACY_FAST):raise ValueError('Unknown common graphics driver')
    common_fixed=bytearray(common);common_fixed[0x917d]=0
    if digest(common_fixed)!=COMMON_STRICT:raise ValueError('Common driver restore verification failed')
    layer=adb('shell','settings','get','global','gpu_debug_layers_gles').stdout.decode().strip()
    layer_app=adb('shell','settings','get','global','gpu_debug_app').stdout.decode().strip()
    disable_layer=mode=='strict' and layer=='libBlustoneGlCache.so' and layer_app=='com.vshower.prd_sr.instrumented'
    running=bool(adb('shell','pidof','com.vshower.prd_sr.instrumented',check=False).stdout.strip())
    if before==mode and digest(common)==COMMON_STRICT and not disable_layer:
        print('Graphics mode already',mode)
        if launch and not running:
            wait_ready()
            adb('shell','am','start','-n','com.vshower.prd_sr.instrumented/com.vshower.instrumented.InstrumentedActivity')
        return
    # Mode switching explicitly interrupts only this lab runtime.
    try:
        from control import call
        call('android_input',{'action':'pause'})
    except Exception:pass  # A stopped bridge does not prevent an offline switch.
    adb('shell','am','force-stop','com.vshower.prd_sr.instrumented')
    directory=ROOT.parent/'local/android-lab'/('graphics-mode-'+str(time.time_ns()))
    directory.mkdir(parents=True)
    (directory/'before.so').write_bytes(original)
    changed=convert(original,mode)
    (directory/'after.so').write_bytes(changed)
    record={'viewportLayerBefore':layer,'viewportLayerAppBefore':layer_app,'disableViewportLayer':disable_layer,'before':before,'after':mode,'beforeSha256':digest(original),
            'afterSha256':digest(changed),'changedOffsets':[hex(p[0]) for p in PATCHES],'phase':'backed-up'}
    manifest=directory/'manifest.json'
    manifest.write_text(json.dumps(record,indent=2),encoding='utf-8')
    if disable_layer:
        adb('shell','settings','delete','global','gpu_debug_layers_gles')
        adb('shell','settings','delete','global','gpu_debug_app')
        adb('shell','settings','delete','global','enable_gpu_debug_layers')
    remount=adb('shell','su','0','remount','/vendor').stdout.decode()
    if 'reboot' in remount.lower():
        adb('reboot');time.sleep(3);wait_boot()
        adb('shell','su','0','remount','/vendor')
    drivers=[(LIB,original,changed)]
    if bytes(common_fixed)!=common:drivers.append((COMMON,common,bytes(common_fixed)))
    for i,(target,old,new) in enumerate(drivers):
        (directory/f'driver-{i}-before.so').write_bytes(old)
        path=directory/f'driver-{i}-after.so';path.write_bytes(new)
        run(COMPOSE+['cp',str(path),'android:/tmp/lab-graphics-driver.so'])
        adb('push','/tmp/lab-graphics-driver.so','/data/local/tmp/lab-graphics-driver.so')
        stage='/vendor/lib/.lab-graphics-stage.so'
        for args in [('cp','/data/local/tmp/lab-graphics-driver.so',stage),
                     ('chmod','644',stage),('chown','0:0',stage),('restorecon',stage),
                     ('mv',stage,target),('restorecon',target)]:
            adb('shell','su','0',*args)
        actual=adb('exec-out','su','0','cat',target).stdout
        if actual!=new:raise RuntimeError('Post-install mismatch; original driver retained at '+str(directory))
    # Atomic rename and a readback can still read dirty guest page cache. Flush
    # the overlay before stopping QEMU, then independently verify the next boot.
    adb('shell','su','0','sync')
    record['phase']='installed';manifest.write_text(json.dumps(record,indent=2),encoding='utf-8')
    # Do not restart zygote alone: this image's framework can fail during that path.
    run(COMPOSE+['stop','bridge','server','android'])
    run(COMPOSE+['up','-d'])
    try:wait_ready()
    except RuntimeError as error:raise RuntimeError(str(error)+'; backup '+str(directory)) from error
    try:verify_driver_mode(mode)
    except RuntimeError as error:raise RuntimeError(str(error)+'; backup '+str(directory)) from error
    if running or launch:
        time.sleep(10)
        adb('shell','am','start','-n','com.vshower.prd_sr.instrumented/com.vshower.instrumented.InstrumentedActivity')
    record['phase']='cold-restarted';manifest.write_text(json.dumps(record,indent=2),encoding='utf-8')
    print('Lab graphics mode:',mode,'; backup:',directory)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['status','fast','strict'])
    parser.add_argument('--launch',action='store_true')
    args=parser.parse_args()
    if args.mode=='status':
        data=adb('exec-out','su','0','cat',LIB).stdout
        common=adb('exec-out','su','0','cat',COMMON).stdout
        print(json.dumps({'graphicsMode':mode_of(data),'sha256':digest(data),'legacyCommonOverride':digest(common)==COMMON_LEGACY_FAST}))
    else:switch(args.mode,args.launch)


if __name__=='__main__':main()
