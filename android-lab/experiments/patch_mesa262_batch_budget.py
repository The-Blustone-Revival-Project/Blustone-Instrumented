"""Optional BO-count submission budget; no live resource is discarded."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"src/gallium/drivers/d3d12/d3d12_context_common.cpp"
s=p.read_text(encoding="utf-8")
a='#include "util/u_memory.h"';assert s.count(a)==1
s=s.replace(a,a+'\n#include "util/u_debug.h"\n#include "util/hash_table.h"\n\nDEBUG_GET_ONCE_NUM_OPTION(blustone_batch_bo_limit, "BLUSTONE_D3D12_BATCH_BO_LIMIT", 0)')
a="""      d3d12_rebind_buffer(ctx, dst);
#endif // HAVE_GALLIUM_D3D12_GRAPHICS
   d3d12_bo_unreference(old_bo);"""
b=r"""      d3d12_rebind_buffer(ctx, dst);
   int64_t limit = debug_get_option_blustone_batch_bo_limit();
   if (limit >= 16 && limit <= 65536) {
      struct d3d12_batch *batch = d3d12_current_batch(ctx);
      unsigned count = util_dynarray_num_elements(&batch->local_bos, struct d3d12_bo *) + batch->bos->entries;
      static int checked = 0;
      if (p_atomic_read(&checked) < 8 && p_atomic_inc_return(&checked) <= 8)
         _debug_printf("BLUSTONE_BATCH_CHECK ctx=%u bos=%u commands=%d oldrefs=%d\n", ctx->id, count, ctx->has_commands, p_atomic_read(&old_bo->reference.count));
      if (count >= (unsigned)limit) {
         bool had_commands = ctx->has_commands;
         bool flushed = d3d12_flush_cmdlist(ctx);
         static int announced = 0;
         if (p_atomic_read(&announced) < 8 && p_atomic_inc_return(&announced) <= 8)
            _debug_printf("BLUSTONE_BATCH_BUDGET ctx=%u bos=%u commands=%d submitted=%d\n", ctx->id, count, had_commands, flushed);
      }
   }
#endif // HAVE_GALLIUM_D3D12_GRAPHICS
   d3d12_bo_unreference(old_bo);"""
assert s.count(a)==1;s=s.replace(a,b);p.write_text(s,encoding="utf-8")
