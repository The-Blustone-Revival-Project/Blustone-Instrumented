"""Execute exact transport candidate instructions with test-only Unicorn."""
import hashlib,struct,unittest
from pathlib import Path
from patch_asg_progress import convert as progress
from patch_asg_rendering_wait import *
from unicorn import Uc,UC_ARCH_X86,UC_MODE_32,UC_HOOK_CODE
from unicorn.x86_const import *

class RenderingWaitTests(unittest.TestCase):
    def test_unknown_input_refused(self):
        with self.assertRaises(ValueError):convert(bytes(200000))

    def test_only_five_checks_and_padding_change(self):
        path=Path(__file__).resolve().parents[2]/'local/android-lab/qualification/original-libOpenglSystemCommon.so'
        before=progress(path.read_bytes());after=convert(before)
        allowed=set()
        for va,code in [(EAX_HELPER,EAX_CODE),(ECX_HELPER,ECX_CODE)]+[(va,old) for va,old,*_ in SITES]:
            allowed.update(range(va-4096,va-4096+len(code)))
        self.assertEqual(len(before),len(after))
        self.assertTrue(all(i in allowed for i,(a,b) in enumerate(zip(before,after)) if a!=b))

    def test_all_callers_keep_waits_for_consumer_or_renderer_and_notify_other_states(self):
        for site in SITES:
            va,original,wait,notify,helper=site
            for state in (0,1,2,3,4,5,0xffffffff):
                with self.subTest(site=hex(va),state=state):
                    uc=Uc(UC_ARCH_X86,UC_MODE_32);uc.mem_map(0xe000,0x2000)
                    uc.mem_map(0x100000,0x1000);uc.mem_map(0x200000,0x1000);uc.mem_map(0x300000,0x2000)
                    uc.mem_write(va,replacement(*site));uc.mem_write(EAX_HELPER,EAX_CODE);uc.mem_write(ECX_HELPER,ECX_CODE)
                    uc.mem_write(0x10006c,struct.pack('<I',0x200000));uc.mem_write(0x200000,struct.pack('<I',state))
                    regs={UC_X86_REG_EDI:0x100000,UC_X86_REG_ESP:0x301000,UC_X86_REG_EAX:17,
                        UC_X86_REG_ECX:0x200000,UC_X86_REG_ESI:23,UC_X86_REG_EBX:123,UC_X86_REG_EDX:456,UC_X86_REG_EBP:789}
                    for reg,value in regs.items():uc.reg_write(reg,value)
                    reached=[]
                    def stop(machine,address,size,data):
                        if address in (wait,notify):reached.append(address);machine.emu_stop()
                    uc.hook_add(UC_HOOK_CODE,stop);uc.emu_start(va,0xffff,count=30)
                    self.assertEqual(reached,[wait if state in (1,4) else notify])
                    expected=dict(regs)
                    if helper==EAX_HELPER:expected[UC_X86_REG_EAX]=0x200000
                    else:expected[UC_X86_REG_ESI]=17
                    for reg,value in expected.items():self.assertEqual(uc.reg_read(reg),value)
                    self.assertEqual(bytes(uc.mem_read(0x200000,4)),struct.pack('<I',state))

if __name__=='__main__':unittest.main()
