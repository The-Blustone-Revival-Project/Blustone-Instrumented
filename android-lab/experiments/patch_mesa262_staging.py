"""Optional staging fallback for busy buffer writes; keep other invalidation callers intact."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"src/gallium/auxiliary/util/u_threaded_context.c"
s=p.read_text(encoding="utf-8")
a='#include "util/u_threaded_context.h"';assert s.count(a)==1
s=s.replace(a,a+'\n#include "util/u_debug.h"\n\nDEBUG_GET_ONCE_BOOL_OPTION(blustone_tc_orphan, "BLUSTONE_TC_BUFFER_ORPHAN", true)')
a='         if (tc_invalidate_buffer(tc, tres))';assert s.count(a)==1
b="""         /* Only this caller handles false with the ordered staging fallback.
          * CPU-storage upload callers still require their original invalidation. */
         if (debug_get_option_blustone_tc_orphan() && tc_invalidate_buffer(tc, tres))"""
s=s.replace(a,b);p.write_text(s,encoding="utf-8")
