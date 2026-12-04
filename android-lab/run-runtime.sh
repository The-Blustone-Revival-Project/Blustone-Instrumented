#!/bin/sh
set -eu
# AVD PID files survive container replacement and can refer to reused PIDs.
# Take a kernel lock on this lab volume, then preserve stale instance markers.
mkdir -p /home/androidusr/emulator
exec 9>/home/androidusr/emulator/.lab-runtime-owner
flock -n 9 || { echo 'Another process owns this lab AVD'; exit 1; }
if ps -eo stat,comm | awk '$1 !~ /^Z/ && $2 ~ /^qemu-system/ {found=1} END {exit !found}'; then
  echo 'An emulator is already running; refusing to move its locks'; exit 1
fi
backup=/home/androidusr/emulator/lab-lock-backups/$(date -u +%Y%m%dT%H%M%S)-$$
for marker in /home/androidusr/emulator/hardware-qemu.ini.lock /home/androidusr/emulator/multiinstance.lock; do
  if [ -f "$marker" ]; then
    mkdir -p "$backup"
    mv "$marker" "$backup/"
  fi
done
python3 /lab/prepare-runtime.py
python3 /lab/configure-avd.py
# Upstream hardcodes -verbose; keep normal warning/error output without the
# per-frame host renderer tracing. LAB_EMULATOR_VERBOSE=1 restores that trace.
export LAB_REAL_EMULATOR="${LAB_EMULATOR_BINARY:-$(command -v emulator)}"
test -x "$LAB_REAL_EMULATOR" || { echo 'Selected lab emulator binary is unavailable'; exit 1; }
quiet_bin=$(mktemp -d /tmp/blustone-emulator.XXXXXX)
cat >"$quiet_bin/emulator" <<'PY'
#!/usr/bin/python3
import os,sys,subprocess
real=os.environ['LAB_REAL_EMULATOR']
args=sys.argv[1:]
if os.environ.get('LAB_MALLOC_STATS')=='1':
    os.environ['LD_PRELOAD']='/lab/liblab_heap_probe.so'+(':'+os.environ['LD_PRELOAD'] if os.environ.get('LD_PRELOAD') else '')
    os.environ['LAB_MALLOC_STATS_FILE']=os.path.join(os.environ['XDG_RUNTIME_DIR'],'malloc-stats.log')
if os.environ.get('LAB_EMULATOR_VERBOSE')!='1':args=[arg for arg in args if arg!='-verbose']
# Supervisor launches Xvfb and QEMU independently. A stale socket/file does not
# mean the new X server can accept connections yet; require an actual handshake.
if '-avd' in args or any(a.startswith('@') for a in args):
    subprocess.run([sys.executable,'/lab/wait_display.py'],check=True)
os.execv(real,[real,*args])
PY
chmod 700 "$quiet_bin/emulator"
export PATH="$quiet_bin:$PATH"
# This daemon must outlive video/control bridge restarts.
adb start-server
# Give the guest a clocked audio sink without using the host's speakers/mic.
export XDG_RUNTIME_DIR=$(mktemp -d /lab-runtime/boot.XXXXXX)
chmod 700 "$XDG_RUNTIME_DIR"
# Create a private token only for a new lab HOME; preserve any existing token.
python3 -c 'import os,secrets; from pathlib import Path; p=Path.home()/".emulator_console_auth_token"; p.exists() or p.write_text(secrets.token_hex(32)); os.chmod(p,0o600)'
# Share only the existing private console token with the lab control bridge.
if [ -f "$HOME/.emulator_console_auth_token" ]; then
  cp "$HOME/.emulator_console_auth_token" "$XDG_RUNTIME_DIR/.emulator_console_auth_token"
fi
truncate -s 3686400 "$XDG_RUNTIME_DIR/framebuffer.rgba"
export PULSE_SERVER=unix:$XDG_RUNTIME_DIR/pulse/native
pulseaudio --daemonize=yes --use-pid-file=no --exit-idle-time=-1 --load="module-null-sink sink_name=blustone" --log-target=file:/tmp/blustone-pulse.log
pactl set-default-sink blustone
exec bash "$APP_PATH/mixins/scripts/run.sh"
