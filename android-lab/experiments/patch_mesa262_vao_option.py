"""Expose the driver's already-supported non-fast VAO path for comparison."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/'src/gallium/drivers/d3d12/d3d12_screen.cpp'
s=p.read_text(encoding='utf-8')
a='   caps->allow_dynamic_vao_fastpath = screen->vendor_id != HW_VENDOR_AMD;'
b='   caps->allow_dynamic_vao_fastpath = screen->vendor_id != HW_VENDOR_AMD &&\n      debug_get_bool_option("BLUSTONE_D3D12_VAO_FASTPATH", true);'
assert s.count(a)==1;s=s.replace(a,b)
a='#include "d3d12_screen.h"';assert s.count(a)==1;s=s.replace(a,a+'\n#include "util/u_debug.h"')
p.write_text(s,encoding='utf-8')
