"""Create and immediately close an empty KVM VM; no Android or disk mutation."""
import fcntl
import json
import os

device = os.open('/dev/kvm', os.O_RDWR)
try:
    version = fcntl.ioctl(device, 0xAE00, 0)  # KVM_GET_API_VERSION
    if version != 12:
        raise RuntimeError(f'Unexpected KVM API {version}')
    vm = fcntl.ioctl(device, 0xAE01, 0)  # KVM_CREATE_VM
    os.close(vm)
    print(json.dumps({'kvmApi': version, 'createVm': 'passed'}))
finally:
    os.close(device)
