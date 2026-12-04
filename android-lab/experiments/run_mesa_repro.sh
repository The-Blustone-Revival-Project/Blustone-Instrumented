#!/bin/sh
set -eu
export DISPLAY=:93
Xvfb :93 -screen 0 128x128x24 -nolisten tcp >/tmp/repro-xvfb.log 2>&1 &
xpid=$!
trap 'kill "$xpid" 2>/dev/null || true' EXIT
sleep 1
export GALLIUM_DRIVER=d3d12 MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA LIBGL_ALWAYS_SOFTWARE=1
export LD_LIBRARY_PATH=/usr/lib/wsl/lib
if [ "${1:-system}" = candidate ]; then
 export LD_LIBRARY_PATH=/opt/mesa-fixed/lib:/usr/lib/wsl/lib
 export LIBGL_DRIVERS_PATH=/opt/mesa-fixed/lib/dri
 export __EGL_VENDOR_LIBRARY_FILENAMES=/opt/mesa-fixed/share/glvnd/egl_vendor.d/50_mesa.json
fi
"${LAB_REPRO_BINARY:-/opt/mesa-fixed/idle-context-repro}" "${2:-20000}" "${3:-textures}"
