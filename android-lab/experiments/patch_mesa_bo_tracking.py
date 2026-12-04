"""Patch Mesa 26.0.8: enqueue only cached BO IDs, synchronized with table mutations.
No gameplay or guest changes. Candidate requires driver/runtime qualification.
"""
from pathlib import Path
import sys
root = Path(sys.argv[1]) / "src/gallium/drivers/d3d12"
p = root / "d3d12_bufmgr.cpp"
s = p.read_text(encoding="utf-8")
a = "if (ctx->id == D3D12_CONTEXT_NO_ID)\n            util_dynarray_append_typed"
b = "if (ctx->id == D3D12_CONTEXT_NO_ID &&\n             _mesa_hash_table_u64_search(ctx->bo_state_table, bo->unique_id))\n            util_dynarray_append_typed"
assert s.count(a) == 1
p.write_text(s.replace(a, b), encoding="utf-8")
p = root / "d3d12_resource_state.cpp"
s = p.read_text(encoding="utf-8")
a = "find_or_create_state_entry(struct d3d12_context *ctx, d3d12_bo *bo)"
assert s.count(a) == 1
s = s.replace(a, "find_or_create_state_entry(struct d3d12_context *ctx, d3d12_bo *bo, bool submit_mutex_held = false)")
a = "   d3d12_context_state_table_entry *bo_state =\n      (d3d12_context_state_table_entry *) _mesa_hash_table_u64_search"
assert s.count(a) == 1
s = s.replace(a, "   /* Foreign BO retirement reads this table under submit_mutex. */\n   struct d3d12_screen *screen = d3d12_screen(ctx->base.screen);\n   if (!submit_mutex_held)\n      mtx_lock(&screen->submit_mutex);\n\n" + a)
a = "   return bo_state;\n}"
assert s.count(a) == 1
s = s.replace(a, "   if (!submit_mutex_held)\n      mtx_unlock(&screen->submit_mutex);\n" + a)
a = "context_state_resolve_submission(struct d3d12_context *ctx, d3d12_bo *bo)\n{\n   d3d12_context_state_table_entry *bo_state = find_or_create_state_entry(ctx, bo);"
assert s.count(a) == 1
s = s.replace(a, a.replace("find_or_create_state_entry(ctx, bo);", "find_or_create_state_entry(ctx, bo, true);"))
p.write_text(s, encoding="utf-8")
