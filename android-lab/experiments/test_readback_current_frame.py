"""Exact SDK instruction tests, not a native GPU ordering/performance test."""
import struct,unittest
from pathlib import Path
from unicorn import Uc,UC_ARCH_X86,UC_MODE_64,UC_HOOK_CODE
from unicorn.x86_const import *
from patch_readback_current_frame import *

DRIVER=Path(__file__).resolve().parents[2]/'local/android-lab/native-bridge/sdk36-libgfxstream_backend.so'

class ReadbackCandidateTests(unittest.TestCase):
    def test_unknown_input_refused(self):
        with self.assertRaises(ValueError):convert(b'unknown')

    def test_only_pinned_no_copy_branch_changes(self):
        before=DRIVER.read_bytes();after=convert(before)
        self.assertEqual(before[:OFFSET],after[:OFFSET]);self.assertEqual(before[OFFSET+25:],after[OFFSET+25:])
        self.assertEqual(after[OFFSET:OFFSET+25],REPLACEMENT)

    def test_exact_read_selection_keeps_inflight_copy_buffer_excluded(self):
        candidate=convert(DRIVER.read_bytes())
        # Start at the copying flag test and execute through the actual readback
        # call; intercept only the external GPU call to inspect its selected ID.
        code=candidate[0x5565aa:0x55663a]
        for copying in (0,1):
            for mapped in (0,1,2):
                for count in (0,1,2,3,4,101,0xffffffff):
                    with self.subTest(copying=copying,mapped=mapped,count=count):
                        uc=Uc(UC_ARCH_X86,UC_MODE_64);uc.mem_map(0x557000,0x1000);uc.mem_map(0x517000,0x1000)
                        uc.mem_map(0x100000,0x1000);uc.mem_map(0x200000,0x1000);uc.mem_map(0x300000,0x2000)
                        uc.mem_write(0x5575aa,code)
                        uc.mem_write(0x100038,bytes([copying]));uc.mem_write(0x100034,struct.pack('<I',mapped))
                        uc.mem_write(0x100030,struct.pack('<I',2));uc.mem_write(0x100058,struct.pack('<I',count))
                        uc.mem_write(0x100040,struct.pack('<Q',0x200000));uc.mem_write(0x200000,struct.pack('<4I',11,22,33,44))
                        uc.mem_write(0x301018,struct.pack('<Q',0x400000));uc.mem_write(0x301000,struct.pack('<I',1))
                        uc.reg_write(UC_X86_REG_R15,0x100000);uc.reg_write(UC_X86_REG_RSP,0x301000)
                        called=[]
                        def external(machine,address,size,data):
                            if address==0x517ad0:
                                called.append((machine.reg_read(UC_X86_REG_RDI),machine.reg_read(UC_X86_REG_RSI),machine.reg_read(UC_X86_REG_RDX)))
                                machine.emu_stop()
                        uc.hook_add(UC_HOOK_CODE,external);uc.emu_start(0x5575aa,0x55763a,count=80)
                        def field(off):return struct.unpack('<I',bytes(uc.mem_read(0x100000+off,4)))[0]
                        read=field(0x30);self.assertEqual(called,[(0x400000,[11,22,33,44][read],1)])
                        self.assertEqual(field(0x58),(count+1)&0xffffffff)
                        self.assertEqual(bytes(uc.mem_read(0x100038,1)),bytes([copying]))
                        if copying:self.assertEqual(field(0x34),mapped);self.assertNotEqual(read,mapped)
                        else:self.assertEqual(read,count&1);self.assertEqual(field(0x34),read)
                        self.assertEqual(uc.reg_read(UC_X86_REG_RSP),0x300ff8)

if __name__=='__main__':unittest.main()
