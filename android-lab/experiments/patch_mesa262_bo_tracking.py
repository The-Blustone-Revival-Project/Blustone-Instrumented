"""Mesa26.2.3 candidate: bound BO retirement IDs and synchronize shared state tables."""
from pathlib import Path
import sys
root=Path(sys.argv[1])/"src/gallium/drivers/d3d12"
p=root/"d3d12_bufmgr.cpp";s=p.read_text(encoding="utf-8")
a="if (ctx->id == D3D12_CONTEXT_NO_ID) {\n            util_dynarray_append_typed"
b="if (ctx->id == D3D12_CONTEXT_NO_ID) {\n            if (_mesa_hash_table_u64_search(ctx->bo_state_table, bo->unique_id))\n               util_dynarray_append_typed"
assert s.count(a)==1;s=s.replace(a,b);p.write_text(s,encoding="utf-8")
p=root/"d3d12_resource_state.cpp";s=p.read_text(encoding="utf-8")
a="find_or_create_state_entry(struct d3d12_context *ctx, d3d12_bo *bo)"
assert s.count(a)==1
start=s.index(a);end=s.index("\nstatic ID3D12GraphicsCommandList",start)
s=s[:start]+"""find_or_create_state_entry(struct d3d12_context *ctx, d3d12_bo *bo, bool submit_mutex_held = false)
{
   struct d3d12_screen *screen = d3d12_screen(ctx->base.screen);
   if (!submit_mutex_held)
      mtx_lock(&screen->submit_mutex);
   d3d12_context_state_table_entry *bo_state;
   if (ctx->id != D3D12_CONTEXT_NO_ID) {
      unsigned context_bit = 1 << ctx->id;
      if ((bo->local_context_state_mask & context_bit) == 0) {
         init_state_table_entry(&bo->local_context_states[ctx->id], bo);
         bo->local_context_state_mask |= context_bit;
         _mesa_set_add(ctx->local_state_bos, bo);
      }
      bo_state = &bo->local_context_states[ctx->id];
   } else {
      bo_state = (d3d12_context_state_table_entry *)
         _mesa_hash_table_u64_search(ctx->bo_state_table, bo->unique_id);
      if (!bo_state) {
         bo_state = CALLOC_STRUCT(d3d12_context_state_table_entry);
         init_state_table_entry(bo_state, bo);
         _mesa_hash_table_u64_insert(ctx->bo_state_table, bo->unique_id, bo_state);
      }
   }
   if (!submit_mutex_held)
      mtx_unlock(&screen->submit_mutex);
   return bo_state;
}
"""+s[end:]
a="context_state_resolve_submission(struct d3d12_context *ctx, d3d12_bo *bo)\n{\n   d3d12_context_state_table_entry *bo_state = find_or_create_state_entry(ctx, bo);"
assert s.count(a)==1
s=s.replace(a,a.replace("find_or_create_state_entry(ctx, bo);","find_or_create_state_entry(ctx, bo, true);"))
p.write_text(s,encoding="utf-8")
