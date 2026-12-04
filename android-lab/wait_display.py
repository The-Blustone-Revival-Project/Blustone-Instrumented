"""Wait for the lab's actual X11 handshake before starting hardware GL/QEMU."""
import subprocess
import sys
import time

PROBE="""import ctypes,os
x=ctypes.CDLL('libX11.so.6')
x.XOpenDisplay.argtypes=[ctypes.c_char_p];x.XOpenDisplay.restype=ctypes.c_void_p
x.XCloseDisplay.argtypes=[ctypes.c_void_p]
d=x.XOpenDisplay(os.environ.get('DISPLAY',':0').encode())
if not d:raise SystemExit(1)
x.XCloseDisplay(d)
"""

def wait_display(timeout=30):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            if subprocess.run([sys.executable,'-c',PROBE],capture_output=True,timeout=2).returncode==0:
                return
        except subprocess.TimeoutExpired:pass
        time.sleep(.2)
    raise RuntimeError('Lab X11 display did not become ready; emulator was not started')

if __name__=='__main__':wait_display()
