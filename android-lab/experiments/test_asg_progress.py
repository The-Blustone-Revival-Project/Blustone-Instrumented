"""Execute the exact candidate x86 bytes; requires test-only unicorn2.1.4.

PYTHONPATH=local/android-lab/qualification/asg-test-deps runs the local test dep.
No emulator, APK or guest state is modified by these tests.
"""
import hashlib
from pathlib import Path
import struct
import unittest

from patch_asg_progress import (convert,ORIGINAL_SHA,CANDIDATE_SHA,START_VA,
    NOTIFY_VA,CONTINUE_VA,START_OFFSET,END_OFFSET,REPLACEMENT)

try:
    from unicorn import Uc,UC_ARCH_X86,UC_MODE_32,UC_HOOK_CODE
    from unicorn.x86_const import (UC_X86_REG_EDI,UC_X86_REG_EAX,UC_X86_REG_ESP,
        UC_X86_REG_EBX,UC_X86_REG_ESI,UC_X86_REG_EDX)
    HAS_UNICORN=True
except ImportError:HAS_UNICORN=False

DRIVER=Path(__file__).resolve().parents[2]/'local/android-lab/qualification/original-libOpenglSystemCommon.so'

class RefusalTests(unittest.TestCase):
    def test_unknown_binary_is_refused(self):
        with self.assertRaises(ValueError):convert(b'unknown')

@unittest.skipUnless(DRIVER.is_file(),'Requires retained pinned guest driver')
class PatchBoundaryTests(unittest.TestCase):
    def test_only_progress_wait_window_changes(self):
        original=DRIVER.read_bytes();candidate=convert(original)
        self.assertEqual(hashlib.sha256(original).hexdigest(),ORIGINAL_SHA)
        self.assertEqual(hashlib.sha256(candidate).hexdigest(),CANDIDATE_SHA)
        self.assertEqual(len(original),len(candidate))
        self.assertEqual(original[:START_OFFSET],candidate[:START_OFFSET])
        self.assertEqual(original[END_OFFSET:],candidate[END_OFFSET:])
        self.assertEqual(candidate[START_OFFSET:END_OFFSET],REPLACEMENT)

@unittest.skipUnless(HAS_UNICORN,'Requires test-only unicorn2.1.4')
class MachineCodeWakeupTests(unittest.TestCase):
    def test_exact_code_notifies_unless_host_is_already_rendering(self):
        for state in (0,1,2,3,4,5,0xffffffff):
            with self.subTest(state=state):
                uc=Uc(UC_ARCH_X86,UC_MODE_32)
                uc.mem_map(0xe000,0x2000);uc.mem_write(START_VA,REPLACEMENT)
                uc.mem_map(0x100000,0x1000);uc.mem_map(0x200000,0x1000)
                uc.mem_write(0x10006c,struct.pack('<I',0x200000))
                uc.mem_write(0x200000,struct.pack('<I',state))
                preserved={UC_X86_REG_EDI:0x100000,UC_X86_REG_ESP:0x300000,
                    UC_X86_REG_EBX:0x11223344,UC_X86_REG_ESI:0x22334455,
                    UC_X86_REG_EDX:0x33445566}
                for reg,value in preserved.items():uc.reg_write(reg,value)
                before_object=bytes(uc.mem_read(0x100000,0x1000))
                before_state=bytes(uc.mem_read(0x200000,0x1000))
                reached=[]
                def stop_at_target(machine,address,size,data):
                    if address in (NOTIFY_VA,CONTINUE_VA):
                        reached.append(address);machine.emu_stop()
                uc.hook_add(UC_HOOK_CODE,stop_at_target)
                uc.emu_start(START_VA,CONTINUE_VA+1,count=20)
                self.assertEqual(reached,[CONTINUE_VA if state==4 else NOTIFY_VA])
                for reg,value in preserved.items():self.assertEqual(uc.reg_read(reg),value)
                self.assertEqual(bytes(uc.mem_read(0x100000,0x1000)),before_object)
                self.assertEqual(bytes(uc.mem_read(0x200000,0x1000)),before_state)

if __name__=='__main__':unittest.main()
