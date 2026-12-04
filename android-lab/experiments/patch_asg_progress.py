"""Prepare a reversible, hash-pinned Android11 ASG notification experiment.

No installation: reads a copy and exclusively creates an output file. The changed
tail of type1Write follows Mesa26.2.3's host-state notification policy instead of
waiting for progress after every flush. Existing conservative backpressure,
explicit drain/read waits, render-control fences and transfer writes stay intact.
The host's RENDERING state is 4; x86 MOV supplies the required acquire load.
This is a candidate for fixture/live qualification, not an approved default.

Reference: Mesa26.2.3 src/gfxstream/guest/GoldfishAddressSpace/AddressSpaceStream.cpp
type1Write, and include/address_space_graphics_types.h (official source tarball).
"""
import argparse
import hashlib
from pathlib import Path

ORIGINAL_SHA='f61b97bc8616053c5fd9ad172095187faae32f0fcbc619fe8d73105e63cbfa8c'
CANDIDATE_SHA='42c5589cb2c7b33a51020f82704a47f4b0a4aaebff80269190e4dcd8e4e5cb63'
START_VA=0xe9b6
NOTIFY_VA=0xe9f1
CONTINUE_VA=0xea35
# The verified ELF text segment's virtual address exceeds its file offset by0x1000.
START_OFFSET=START_VA-0x1000
END_OFFSET=NOTIFY_VA-0x1000
ORIGINAL=bytes.fromhex('83ec086a0050e88f4a000083c41085c0746d89c6660f1f440000e89b4a000083ec086a00ff7764e86e4a000083c41039f0754c8b476c83380174df')
# mov eax,[edi+6c]; cmp dword[eax],4; je existing continuation; jmp existing ping.
CODE=bytes.fromhex('8b476c8338040f8473000000e92a000000')
REPLACEMENT=CODE+b'\x90'*(len(ORIGINAL)-len(CODE))

def convert(data):
    if hashlib.sha256(data).hexdigest()!=ORIGINAL_SHA:
        raise ValueError('Unknown guest common driver; no patch prepared')
    if data[START_OFFSET:END_OFFSET]!=ORIGINAL:
        raise ValueError('Pinned ASG instruction window mismatch')
    result=data[:START_OFFSET]+REPLACEMENT+data[END_OFFSET:]
    if len(result)!=len(data) or hashlib.sha256(result).hexdigest()!=CANDIDATE_SHA:
        raise ValueError('Candidate verification failed')
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original',type=Path);p.add_argument('candidate',type=Path)
    a=p.parse_args()
    candidate=convert(a.original.read_bytes())
    with a.candidate.open('xb') as out:out.write(candidate)
    print('Prepared candidate',CANDIDATE_SHA,'; not installed')

if __name__=='__main__':main()
