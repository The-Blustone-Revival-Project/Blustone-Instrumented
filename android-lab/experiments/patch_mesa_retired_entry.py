"""Free a retired cached BO entry after cleaning its owned state arrays."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"src/gallium/drivers/d3d12/d3d12_resource_state.cpp"
s=p.read_text(encoding="utf-8")
a="""      if (data)
         d3d12_destroy_context_state_table_entry((d3d12_context_state_table_entry *)data);
      _mesa_hash_table_u64_remove(ctx->bo_state_table, *id);"""
b="""      if (data) {
         d3d12_destroy_context_state_table_entry((d3d12_context_state_table_entry *)data);
         free(data);
      }
      _mesa_hash_table_u64_remove(ctx->bo_state_table, *id);"""
assert s.count(a)==1
p.write_text(s.replace(a,b),encoding="utf-8")
