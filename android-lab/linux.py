"""Rootless Linux lab. Persistent volumes are never deleted by this launcher."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.request import Request, urlopen

LAB = Path(__file__).resolve().parent
SERVER = LAB.parent.parent / 'Blustone-Server'
ANDROID = 'localhost/blustone-android:linux-lab'
REPLICA = 'localhost/blustone-server:linux-lab'
NAMES = ['blustone-linux-bridge', 'blustone-linux-server', 'blustone-linux-android']
BASE = 'http://127.0.0.1:18181'


def podman(*args, **kwargs):
    return subprocess.run(['podman', *map(str, args)], check=True, **kwargs)


def exists(name):
    return subprocess.run(['podman', 'container', 'exists', name]).returncode == 0


def mount(path, target, mode='ro'):
    return ['-v', f'{path}:{target}:{mode}']


def require_selection_coupon_references():
    request = Request('http://127.0.0.1:18180/reference/GetItem', data=b'{}',
                      headers={'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=4) as response:
            envelope = json.load(response)
        items = envelope['ret_data']['item']
        published = {row['id'] for row in items}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError('Cannot verify item references on the running Linux lab replica') from exc
    if envelope.get('result_code') != 1 or not {'GC9', 'GC12'} <= published:
        raise RuntimeError('The running Linux lab replica must publish GC9 and GC12 before seeding. '
                           'Use a current lab build with LAB_DEV_SHORTCUTS=1 and LAB_EPISODE_COUPON_DISPLAY=1.')


def start():
    source = SERVER / 'var/state.json'
    if not source.is_file():
        raise RuntimeError('Recovered Server save is missing; refusing a fresh account lab')
    cast_setting = os.environ.get('LAB_FISHING_CASTS')
    if cast_setting is not None and (cast_setting not in ('1', 'keep') or 'LAB_FISHING_TUTORIAL_PVID' not in os.environ):
        raise ValueError('Ordinary fishing requires LAB_FISHING_CASTS=1 or keep, and the development Fishing tutorial owner')
    for owner_setting, feature in [('LAB_TIMED_DISPATCH_PVID', 'Timed Dispatch'),
                                   ('LAB_SELECTION_PVID', 'Selection roster'),
                                   ('LAB_FISHING_TUTORIAL_PVID', 'Fishing tutorial')]:
        owner = os.environ.get(owner_setting)
        if owner is None:
            continue
        if not owner.isascii() or not owner.isdecimal() or owner.startswith('0'):
            raise ValueError(f'{feature} requires one numeric lab guest PVID')
        recovered = json.loads(source.read_text())
        recovered_ids = {str(account['pvid']) for account in recovered['accounts']}
        recovered_ids.update(str(pvid) for pvid, _ in recovered['gameStates'])
        if owner in recovered_ids:
            raise ValueError(f'{feature} cannot target a recovered account')
    profile = json.loads((SERVER/'config/game-data.json').read_text())
    # Refuse accidental connections to another application on the chosen ports.
    import socket
    if not exists(NAMES[2]):
        for port in (18180, 18181):
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(('127.0.0.1', port))
    # Container quotas total eight CPUs across Android, replica and bridge.
    common = ['--security-opt', 'label=disable']
    if not exists(NAMES[2]):
        podman('run', '-d', '--init', '--name', NAMES[2], *common,
               '--device', '/dev/kvm', '--device', '/dev/dri/renderD128', '--shm-size', '1g', '--memory', '8g', '--cpus', '6',
               '-p', '127.0.0.1:18180:8080', '-p', '127.0.0.1:18181:8081',
               '-v', 'blustone-linux-android:/home/androidusr', *mount(LAB, '/lab'),
               '-e', 'EMULATOR_DEVICE=Samsung Galaxy S10', '-e', 'WEB_VNC=false',
               '-e', 'EMULATOR_HEADLESS=false', '-e', 'EMULATOR_CONFIG_PATH=/lab/avd-extra.ini',
               '-e', 'LAB_GL_TRANSPORT=pipe', '-e', 'LAB_VSYNC_RATE=60',
               '-e', 'EGL_PLATFORM=surfaceless',
               '-e', 'EMULATOR_ADDITIONAL_ARGS=-no-snapshot -no-audio -no-boot-anim -gpu swiftshader_indirect -memory 3072 -cores 6 -skin 720x1280',
               '--entrypoint', 'sh', ANDROID, '/lab/run-linux.sh')
    else:
        podman('update', '--cpus', '6', NAMES[2])
        podman('start', NAMES[2])
    # A lab copy is created once. Subsequent starts retain its earned state.
    podman('volume', 'create', '--ignore', 'blustone-linux-server')
    podman('run', '--rm', *common, '--cpus', '1', '-v', 'blustone-linux-server:/data',
           *mount(source, '/source-state.json'), '--entrypoint', 'node', REPLICA, '-e',
           "const fs=require('fs');if(!fs.existsSync('/data/state.json'))"
           "fs.copyFileSync('/source-state.json','/data/state.json',fs.constants.COPYFILE_EXCL)")
    if not exists(NAMES[1]):
        podman('run', '-d', '--name', NAMES[1], *common, '--memory', '1g', '--cpus', '1',
               '-e', 'LAB_DEV_SHORTCUTS=1',
               *(['-e', 'LAB_ARENA_WEEKLY_PREVIEW'] if 'LAB_ARENA_WEEKLY_PREVIEW' in os.environ else []),
               *(['-e', 'LAB_ARENA_PREVIOUS_STANDINGS_JSON'] if 'LAB_ARENA_PREVIOUS_STANDINGS_JSON' in os.environ else []),
               *(['-e', 'LAB_EPISODE_MANDA_DISPLAY'] if 'LAB_EPISODE_MANDA_DISPLAY' in os.environ else []),
               *(['-e', 'LAB_EPISODE_SHOP_CURRENCY_DISPLAY'] if 'LAB_EPISODE_SHOP_CURRENCY_DISPLAY' in os.environ else []),
               *(['-e', 'LAB_CHEST_TICKET_DISPLAY'] if 'LAB_CHEST_TICKET_DISPLAY' in os.environ else []),
               *(['-e', 'LAB_SYLVESTER_TRACE_DISPLAY'] if 'LAB_SYLVESTER_TRACE_DISPLAY' in os.environ else []),
               *(['-e', 'LAB_EPISODE_COUPON_DISPLAY'] if 'LAB_EPISODE_COUPON_DISPLAY' in os.environ else []),
               *(['-e', 'LAB_SELECTION_PVID'] if 'LAB_SELECTION_PVID' in os.environ else []),
               *(['-e', 'LAB_SELECTION_REDEEM'] if 'LAB_SELECTION_REDEEM' in os.environ else []),
               *(['-e', 'LAB_TIMED_DISPATCH_PVID'] if 'LAB_TIMED_DISPATCH_PVID' in os.environ else []),
               *(['-e', 'LAB_FISHING_TUTORIAL_PVID'] if 'LAB_FISHING_TUTORIAL_PVID' in os.environ else []),
               *(['-e', 'LAB_FISHING_CASTS'] if 'LAB_FISHING_CASTS' in os.environ else []),
               '--network', 'container:'+NAMES[2], '-v', 'blustone-linux-server:/app/var',
               *mount(SERVER/'resources/runtime', '/app/resources/runtime'),
               *mount(LAB/'start-server.mjs', '/lab/start-server.mjs'),
               REPLICA, 'node', '/lab/start-server.mjs')
    else:
        podman('update', '--cpus', '1', NAMES[1])
        podman('start', NAMES[1])
    if not exists(NAMES[0]):
        podman('run', '-d', '--name', NAMES[0], *common, '--memory', '512m', '--cpus', '1',
               '--user', '0', '--cap-drop', 'ALL',
               '--network', 'container:'+NAMES[2], '--pid', 'container:'+NAMES[2],
               *mount(LAB, '/lab'), '-v', 'blustone-linux-macros:/lab-data:U',
               '-v', 'blustone-linux-server:/lab-server:ro', '-e', 'LAB_ACCOUNTS=1',
               '-e', 'ANDROID_SERIAL=emulator-5554', '-e', 'MACRO_DIR=/lab-data',
               '-e', 'LAB_WIDTH=720', '-e', 'LAB_HEIGHT=1280', '-e', 'LAB_DENSITY=320',
               '-e', 'LAB_VIDEO_MAX_SIZE=1280', '-e', 'LAB_RESOURCE_STAMP='+str(profile['resourceStamp']),
               '-e', 'LAB_VIDEO_CODEC=vp8',
               '-e', 'LAB_RESOURCE_PACKAGES='+str(profile['expectedPackages']), '--entrypoint', 'python3',
               ANDROID, '-u', '/lab/bridge.py')
    else:
        podman('update', '--cpus', '1', NAMES[0])
        podman('start', NAMES[0])
    print('Viewer:', BASE)
    print('Recovered Server save copied once; Android client account recovery is separate.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['build', 'start', 'stop', 'status', 'install', 'seed', 'shortcut', 'restore', 'graphics'])
    parser.add_argument('preset', nargs='?')
    parser.add_argument('--pvid')
    parser.add_argument('--episode-gate')
    parser.add_argument('--campaign-through')
    args = parser.parse_args()
    if args.command == 'build':
        os.sched_setaffinity(0, set(sorted(os.sched_getaffinity(0))[:8]))
        podman('build', '--cpu-quota', '800000', '--cpu-period', '100000', '--jobs', '1', '-t', REPLICA, SERVER)
        podman('build', '--cpu-quota', '800000', '--cpu-period', '100000', '--jobs', '1', '-t', ANDROID, '-f', LAB/'Dockerfile.linux', LAB)
    elif args.command == 'start':
        start()
    elif args.command == 'stop':
        for name in NAMES:
            if exists(name):
                podman('stop', '-t', '30', name)
    elif args.command == 'status':
        os.environ['BLUSTONE_LAB_URL'] = BASE
        sys.path.insert(0, str(LAB))
        from control import call
        print(json.dumps(call('android_status'), indent=2))
    elif args.command == 'seed':
        env = {**os.environ, 'BLUSTONE_LAB_ENGINE': 'podman'}
        subprocess.run([sys.executable,str(LAB/'seed_resources.py')],env=env,check=True)
    elif args.command == 'graphics':
        if args.preset not in ('fast', 'strict'):parser.error('Graphics modes: fast, strict')
        subprocess.run([sys.executable,str(LAB/'linux-graphics.py'),args.preset],check=True)
    elif args.command in ('shortcut', 'restore'):
        preset = args.preset or 'all'
        if args.command == 'shortcut' and preset not in ('all', 'unlock', 'wallet', 'team', 'selection-coupons', 'episode-gate', 'team-rank-five', 'genovia-replay'):
            parser.error('Shortcut presets: all, unlock, wallet, team, selection-coupons, episode-gate, team-rank-five, genovia-replay')
        if args.command == 'restore' and args.preset is None:
            parser.error('Supply a backup filename to restore')
        if args.command == 'shortcut' and preset == 'selection-coupons':
            if not args.pvid:
                parser.error('Selection coupons require --pvid for an isolated guest')
            require_selection_coupon_references()
        if preset == 'episode-gate' and (not args.pvid or not args.episode_gate):
            parser.error('Episode gate requires --pvid and --episode-gate STORY')
        if preset in ('team-rank-five', 'genovia-replay') and not args.pvid:
            parser.error('Combat fixtures require --pvid for an isolated guest')
        prefix = ['exec', NAMES[2], 'adb', '-s', 'emulator-5554']
        app = 'com.vshower.prd_sr.instrumented'
        running = subprocess.run(['podman', *prefix, 'shell', 'pidof', app], capture_output=True).returncode == 0
        podman(*prefix, 'shell', 'am', 'force-stop', app)
        podman('stop', '-t', '30', NAMES[1])
        try:
            extra = [preset] if args.command == 'shortcut' else ['restore', preset]
            if args.pvid and args.command == 'shortcut': extra.append(args.pvid)
            if preset == 'episode-gate':
                extra.append(args.episode_gate)
                if args.campaign_through: extra.append(args.campaign_through)
            podman('run', '--rm', '--security-opt', 'label=disable', '--cpus', '1',
                   '-e', 'LAB_DEV_SHORTCUTS=1',
                   '-v', 'blustone-linux-server:/app/var', *mount(LAB, '/lab'),
                   *mount(SERVER/'resources/runtime', '/app/resources/runtime'),
                   *(mount(SERVER/'var/state.json', '/lab-recovered-state.json') if preset in ('selection-coupons', 'episode-gate', 'team-rank-five', 'genovia-replay') else []),
                   '--entrypoint', 'node', REPLICA, '/lab/dev-shortcuts.mjs', *extra)
        finally:
            podman('start', NAMES[1])
            if running:
                podman(*prefix, 'shell', 'am', 'start', '-n',
                       app+'/com.vshower.instrumented.InstrumentedActivity')
    else:
        apk = LAB.parent/'local/legacy-analysis/instrumented-apk/BLUSTONE-Instrumented.apk'
        if hashlib.file_digest(apk.open('rb'), 'sha256').hexdigest() != '5d0d409ab148a2a74c6e075a28751895071ee671d4c97efbd1049c3221a3dd03':
            raise RuntimeError('APK does not match the preserved +15 release')
        if preset in ('team-rank-five', 'genovia-replay') and not args.pvid:
            parser.error('Combat fixtures require --pvid for an isolated guest')
        prefix = ['exec', NAMES[2], 'adb', '-s', 'emulator-5554']
        installed = subprocess.run(['podman', *prefix, 'shell', 'pm', 'path',
                                    'com.vshower.prd_sr.instrumented'], capture_output=True)
        if installed.returncode not in (0, 1):
            raise RuntimeError('Cannot inspect Android package installation')
        if b'package:' in installed.stdout:
            print('Existing installation preserved')
            return
        podman('cp', apk, NAMES[2]+':/tmp/Blustone.apk')
        podman(*prefix, 'install', '/tmp/Blustone.apk')
        print('Installed preserved APK. No existing client data was replaced.')


if __name__ == '__main__':
    main()
