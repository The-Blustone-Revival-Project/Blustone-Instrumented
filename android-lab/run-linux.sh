#!/bin/sh
set -eu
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
python3 - <<'PY'
from pathlib import Path
import errno
import socket
import stat
import subprocess
import tempfile

lock = Path("/tmp/.X0-lock")
endpoint = Path("/tmp/.X11-unix/X0")
markers = [path for path in (lock, endpoint) if path.exists() or path.is_symlink()]
if markers:
    processes = subprocess.check_output(["ps", "-eo", "stat=,comm="], text=True)
    if any(state[0] != "Z" and name in {"Xvfb", "Xorg", "Xwayland"}
           for state, name in (line.split(maxsplit=1) for line in processes.splitlines())):
        raise SystemExit("A display server is already running; refusing to move its markers")
    for path in markers:
        mode = path.lstat().st_mode
        if not (stat.S_ISREG(mode) if path == lock else stat.S_ISSOCK(mode)):
            raise SystemExit(f"Unexpected display marker type: {path}")
    # Check both Linux Unix-socket namespaces before moving a stale pathname.
    for address in (str(endpoint), "\0" + str(endpoint)):
        with socket.socket(socket.AF_UNIX) as probe:
            try:
                probe.connect(address)
            except OSError as error:
                if error.errno not in {errno.ENOENT, errno.ECONNREFUSED}:
                    raise
            else:
                raise SystemExit("Display socket is listening; refusing to move its markers")
    backup = Path(tempfile.mkdtemp(prefix="blustone-stale-display-", dir="/tmp"))
    for path in markers:
        path.rename(backup / path.name)
    print(f"Preserved stale X11 markers in {backup}", flush=True)
PY
python3 /lab/prepare-runtime.py
python3 /lab/configure-avd.py
# Keep this GLES workload on the GL path during Linux qualification.
export EMULATOR_ADDITIONAL_ARGS="$EMULATOR_ADDITIONAL_ARGS -feature -Vulkan,AsyncComposeSupport"
export ANDROID_EGL_ON_EGL=1
export LAB_REAL_EMULATOR=$(command -v emulator)
quiet_bin=$(mktemp -d /tmp/blustone-emulator.XXXXXX)
cat >"$quiet_bin/emulator" <<'PY'
#!/usr/bin/python3
import os,sys,subprocess
real=os.environ['LAB_REAL_EMULATOR']
if any(arg.startswith('@') for arg in sys.argv[1:]):
    subprocess.run([sys.executable,'/lab/wait_display.py'],check=True)
os.execv(real,[real,*[arg for arg in sys.argv[1:] if arg!='-verbose']])
PY
chmod 700 "$quiet_bin/emulator"
export PATH="$quiet_bin:$PATH"
adb start-server
exec bash "$APP_PATH/mixins/scripts/run.sh"
