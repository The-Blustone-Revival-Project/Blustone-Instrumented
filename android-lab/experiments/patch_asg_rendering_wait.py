"""Prepare a hash-pinned extension of the ASG progress candidate; no install.

Modern AddressSpaceStream skips redundant notifications for both CAN_CONSUME(1)
and RENDERING(4) while retaining the surrounding progress/drain loops. Five old
32-bit guest checks recognize only state1. Two small helpers occupy unused NOPs
in the earlier candidate window; callers retain their original wait targets.
No read, fence, descriptor, error check or large-transfer drain is removed.
Reference: Mesa26.2.3 GoldfishAddressSpace/AddressSpaceStream.cpp,
ensureConsumerFinishing/ensureType3Finished/type1Write.
"""
import argparse,hashlib,struct
from pathlib import Path
from patch_asg_progress import CANDIDATE_SHA as INPUT_SHA
CANDIDATE_SHA='2130c795068f24a17b2ce991bdaf2c611faaf14e54025ec4331d9db7ad120f61'

# These caves are NOP padding introduced by patch_asg_progress, never stock code.
EAX_HELPER=0xe9c7
ECX_HELPER=0xe9d3
# Each returns ZF=1 for state1 or4. The original pointer register/value is retained.
EAX_CODE=bytes.fromhex('8b476c8338017403833804c3')
# The old ECX callers first move the ring's current availability EAX into ESI.
ECX_CODE=bytes.fromhex('89c68b4f6c8339017403833904c3')
SITES=[
    (0xf2c9,bytes.fromhex('8b476c83380174df'),0xf2b0,0xf2d1,EAX_HELPER),
    (0xed39,bytes.fromhex('8b476c83380174df'),0xed20,0xed41,EAX_HELPER),
    (0xf397,bytes.fromhex('89c683390174d2'),0xf370,0xf39e,ECX_HELPER),
    (0xedca,bytes.fromhex('89c683390174cf'),0xeda0,0xedd1,ECX_HELPER),
    (0xe8a0,bytes.fromhex('89c683390174a9'),0xe850,0xe8a7,ECX_HELPER),
]

def replacement(va,original,wait,notify,helper):
    code=b'\xe8'+struct.pack('<i',helper-(va+5))
    delta=wait-(va+7)
    if not -128<=delta<=127:raise ValueError('Wait branch out of range')
    return code+b'\x74'+struct.pack('<b',delta)+b'\x90'*(len(original)-7)

def convert(data):
    if hashlib.sha256(data).hexdigest()!=INPUT_SHA:raise ValueError('Unknown guest common driver')
    result=bytearray(data)
    for va,code in [(EAX_HELPER,EAX_CODE),(ECX_HELPER,ECX_CODE)]:
        offset=va-0x1000
        if result[offset:offset+len(code)]!=b'\x90'*len(code):raise ValueError('Helper cave not empty')
        result[offset:offset+len(code)]=code
    for va,original,wait,notify,helper in SITES:
        offset=va-0x1000
        if data[offset:offset+len(original)]!=original:raise ValueError('Instruction window mismatch')
        result[offset:offset+len(original)]=replacement(va,original,wait,notify,helper)
    result=bytes(result)
    if hashlib.sha256(result).hexdigest()!=CANDIDATE_SHA:raise ValueError('Candidate hash mismatch')
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path)
    args=p.parse_args();candidate=convert(args.input.read_bytes())
    with args.output.open('xb') as out:out.write(candidate)
    print(hashlib.sha256(candidate).hexdigest())

if __name__=='__main__':main()
