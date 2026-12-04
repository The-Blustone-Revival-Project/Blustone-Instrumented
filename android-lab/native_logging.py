"""Version-pinned diagnostic verbosity access; never touches gameplay fields."""
import struct

GETTER=0x10b3b74
GETTER_BYTES=bytes.fromhex('0248784400680068704700bfd6b60f01')
GOT=0x21af250
LEVEL=0x21b305c


def configure(adb,write_byte,pid,level=2):
    if not str(pid).isdigit() or level not in (0,1,2,3):
        raise ValueError('Invalid diagnostic target or verbosity')
    name=adb('exec-out','su','0','cat',f'/proc/{pid}/cmdline').split(b'\0')[0]
    if name!=b'com.vshower.prd_sr.instrumented':raise ValueError('Diagnostic target is not the instrumented lab app')
    lines=adb('exec-out','su','0','cat',f'/proc/{pid}/maps').decode().splitlines()
    modules=[line for line in lines if '/libnative_core.so' in line and line.split()[2]=='00000000']
    if len(modules)!=1:raise ValueError('Ambiguous native diagnostic module')
    base=int(modules[0].split('-')[0],16)
    def read(address,count):
        data=adb('exec-out','su','0','dd',f'if=/proc/{pid}/mem','bs=1',f'skip={address}',f'count={count}')
        if len(data)<count:raise ValueError('Incomplete diagnostic read')
        return data[:count]
    if read(base+GETTER,len(GETTER_BYTES))!=GETTER_BYTES:
        raise ValueError('Unsupported native logging getter; refused to write')
    address=struct.unpack('<I',read(base+GOT,4))[0]
    if address!=base+LEVEL:raise ValueError('Native logging relocation mismatch')
    writable=False
    for line in lines:
        parts=line.split();start,end=[int(v,16) for v in parts[0].split('-')]
        if start<=address and address+4<=end and parts[1].startswith('rw'):writable=True
    if not writable:raise ValueError('Diagnostic flag is outside writable data')
    previous=struct.unpack('<I',read(address,4))[0]
    if previous not in (0,1,2,3):raise ValueError('Unexpected diagnostic verbosity')
    if previous!=level:write_byte(str(pid),address,bytes([level]))
    if struct.unpack('<I',read(address,4))[0]!=level:raise ValueError('Diagnostic write verification failed')
    return {'previous':previous,'level':level}
