"""Remove the upstream restart-breaking passwd edit from this lab's CLI copy."""
import os
from pathlib import Path
import shutil
import time

path=Path('/home/androidusr/docker-android/cli/src/device/emulator.py')
original=path.read_text(encoding='utf-8')
start=original.index('    def change_permission(self) -> None:')
end=original.index('    def deploy(self):',start)
replacement="    def change_permission(self) -> None:\n        # Compose grants the existing KVM group; never edit passwd or the host node.\n        if not os.access('/dev/kvm', os.R_OK | os.W_OK):\n            raise RuntimeError('Lab user cannot access /dev/kvm')\n\n"
old=original[start:end]
if old!=replacement:
    if 'sudo chown 1300:1301' not in old or "sudo sed -i '1d' /etc/passwd" not in old:
        raise RuntimeError('Unknown upstream KVM preparation; refused to rewrite')
    backup=Path('/home/androidusr/emulator/lab-config-backups')/str(time.time_ns())
    backup.mkdir(parents=True)
    shutil.copy2(path,backup/'upstream-emulator.py')
    temp=path.with_suffix('.lab-stage')
    temp.write_text(original[:start]+replacement+original[end:],encoding='utf-8')
    os.replace(temp,path)
print('Lab KVM access checked without passwd edits',flush=True)
