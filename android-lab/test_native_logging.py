import struct
import unittest
from native_logging import configure,GETTER,GETTER_BYTES,GOT,LEVEL

class NativeLoggingTests(unittest.TestCase):
    def setUp(self):
        self.base=0x10000000;self.level=0;self.writes=[]
        self.code=GETTER_BYTES;self.pointer=self.base+LEVEL;self.permissions='rw-p'
    def adb(self,*args):
        path=next((v for v in args if v.startswith('/proc/')),None)
        if path and path.endswith('/cmdline'):return b'com.vshower.prd_sr.instrumented\0'
        if path and path.endswith('/maps'):
            return (f'{self.base:x}-{self.base+0x21b0000:x} r--p 00000000 00:00 1 /app/libnative_core.so\n'+
                    f'{self.base+0x21b0000:x}-{self.base+0x2400000:x} {self.permissions} 02000000 00:00 1 /app/libnative_core.so\n').encode()
        address=int(next(v.split('=')[1] for v in args if v.startswith('skip=')))
        return {self.base+GETTER:self.code,self.base+GOT:struct.pack('<I',self.pointer),self.base+LEVEL:struct.pack('<I',self.level)}[address]
    def write(self,pid,address,data):
        self.writes.append((pid,address,data));self.level=data[0]
    def test_only_verified_verbosity_byte_changes(self):
        result=configure(self.adb,self.write,'123',2)
        self.assertEqual(result,{'previous':0,'level':2})
        self.assertEqual(self.writes,[('123',self.base+LEVEL,b'\x02')])
    def test_unknown_getter_refuses_write(self):
        self.code=b'not the pinned getter'
        with self.assertRaises(ValueError):configure(self.adb,self.write,'123')
        self.assertFalse(self.writes)
    def test_wrong_relocation_refuses_write(self):
        self.pointer+=4
        with self.assertRaises(ValueError):configure(self.adb,self.write,'123')
        self.assertFalse(self.writes)
    def test_readonly_region_refuses_write(self):
        self.permissions='r--p'
        with self.assertRaises(ValueError):configure(self.adb,self.write,'123')
        self.assertFalse(self.writes)
    def test_unexpected_previous_value_refuses_write(self):
        self.level=999
        with self.assertRaises(ValueError):configure(self.adb,self.write,'123')
        self.assertFalse(self.writes)
    def test_already_configured_is_read_only(self):
        self.level=2;configure(self.adb,self.write,'123',2);self.assertFalse(self.writes)

if __name__=='__main__':unittest.main()
