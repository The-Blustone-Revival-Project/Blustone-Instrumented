"""Prepare only: select the just-issued PBO when no copy is in progress.

Pinned SDK36 Linux x86_64 gfxstream backend. The25-byte no-copy branch resets
the same even/odd buffers and selects readbackCount&1 instead of the previous
read index. The copying branch, locks, buffer allocation, readback call,
GL_MAP_READ_BIT map (including its GPU synchronization) and callbacks remain.

This changes the upstream +1-frame latency/avoid-map-stall tradeoff. Instruction
tests DO NOT establish GPU ordering, latency or throughput. Native patterned
frame/copy-overlap qualification is required before use; this tool installs
nothing and refuses unknown binaries. Never overwrite the SDK original.
"""
import argparse,hashlib
from pathlib import Path

ORIGINAL_SHA='837c636fe4afe0b4c022a7a94896efef595399d65f7ea00a55af619b2abe40cd'
CANDIDATE_SHA='a878a7dd2c50903960ecf076aab7c1363fc256282b1dd1c8e8e0ee4d2762755c'
START_VA=0x5575d0
OFFSET=0x5565d0
END_VA=0x55760e
ORIGINAL=bytes.fromhex('48b8000000000100000049894728418b4730b934000000eb21')
REPLACEMENT=bytes.fromhex('31c041894728ffc04189472c418b475883e00141894734eb25')

def convert(data):
    if hashlib.sha256(data).hexdigest()!=ORIGINAL_SHA:raise ValueError('Unknown SDK backend')
    if data[OFFSET:OFFSET+len(ORIGINAL)]!=ORIGINAL:raise ValueError('No-copy instruction window mismatch')
    result=data[:OFFSET]+REPLACEMENT+data[OFFSET+len(ORIGINAL):]
    if len(result)!=len(data) or hashlib.sha256(result).hexdigest()!=CANDIDATE_SHA:raise ValueError('Candidate hash mismatch')
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path)
    args=p.parse_args();candidate=convert(args.input.read_bytes())
    with args.output.open('xb') as out:out.write(candidate)
    print('Prepared',CANDIDATE_SHA,'; NOT installed or GPU-qualified')

if __name__=='__main__':main()
