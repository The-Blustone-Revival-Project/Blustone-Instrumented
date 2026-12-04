'Track sampled latest-link releases and map references without owning resources.'
from pathlib import Path
import sys
base=Path(sys.argv[1]);root=base/'src/gallium/drivers/d3d12'
p=root/'d3d12_bufmgr.cpp';s=p.read_text(encoding='utf-8')
a='   void *origin = nullptr;';assert s.count(a)==1
s=s.replace(a,a+'\n   void *parent = nullptr;\n   int parent_refs = 0, release_phase = 0, release_refs = 0, maps = 0;')
a='            slot.origin = origin;';assert s.count(a)==1
s=s.replace(a,a+'\n            slot.parent = nullptr; slot.parent_refs = 0; slot.release_phase = 0; slot.release_refs = 0; slot.maps = 0;')
a='static void lab_resource_samples(uint64_t now)';assert s.count(a)==1
helpers=r'''
extern "C" void blustone_latest_trace(struct pipe_resource *child, struct pipe_resource *parent, int phase)
{
   if (!child || !debug_get_option_blustone_lifetime()) return;
   unsigned index = lab_slot(child);
   if (lab_resources[index].pointer.load(std::memory_order_acquire) != child) return;
   std::lock_guard<std::mutex> guard(lab_resource_mutex);
   auto &slot = lab_resources[index];
   if (slot.pointer.load(std::memory_order_relaxed) != child) return;
   if (!phase) { slot.parent = parent; slot.parent_refs = p_atomic_read(&parent->reference.count); }
   else { slot.release_phase = phase; slot.release_refs = p_atomic_read(&child->reference.count); }
}
void d3d12_lab_map_trace(struct pipe_resource *resource, int delta)
{
   if (!resource || !debug_get_option_blustone_lifetime()) return;
   unsigned index = lab_slot(resource);
   if (lab_resources[index].pointer.load(std::memory_order_acquire) != resource) return;
   std::lock_guard<std::mutex> guard(lab_resource_mutex);
   auto &slot = lab_resources[index];
   if (slot.pointer.load(std::memory_order_relaxed) == resource) slot.maps += delta;
}
'''
s=s.replace(a,helpers+'\n'+a)
a='struct Snapshot { uint64_t sequence; void *origin; int refs; unsigned target, width, usage; } samples[4];';assert s.count(a)==1
s=s.replace(a,'struct Snapshot { uint64_t sequence; void *origin; int refs; unsigned target, width, usage; void *parent; int parent_refs, release_phase, release_refs, maps; } samples[4];')
a='(unsigned)resource->target, resource->width0, (unsigned)resource->usage};';assert s.count(a)==1
s=s.replace(a,'(unsigned)resource->target, resource->width0, (unsigned)resource->usage, slot.parent, slot.parent_refs, slot.release_phase, slot.release_refs, slot.maps};')
a='      (unsigned long long)v.sequence, v.origin, v.refs, v.target, v.width, v.usage);'
# Existing indentation is deliberate but assert the full tail before rewriting.
assert s.count(a)==1
s=s.replace('width=%u usage=%u\\n",','width=%u usage=%u parent=%p parentRefs=%d releasePhase=%d releaseRefs=%d maps=%d\\n",')
s=s.replace(a,'      (unsigned long long)v.sequence, v.origin, v.refs, v.target, v.width, v.usage, v.parent, v.parent_refs, v.release_phase, v.release_refs, v.maps);')
p.write_text(s,encoding='utf-8')
p=base/'src/gallium/auxiliary/util/u_threaded_context.c';s=p.read_text(encoding='utf-8')
a='#include "util/u_threaded_context.h"';assert s.count(a)==1
s=s.replace(a,a+'\nextern void blustone_latest_trace(struct pipe_resource *child, struct pipe_resource *parent, int phase);')
a='   tbuf->latest = new_buf;';assert s.count(a)==1
s=s.replace(a,a+'\n   blustone_latest_trace(new_buf, &tbuf->b, 0);')
a='   if (tbuf->latest != &tbuf->b)\n      pipe_resource_reference(&tbuf->latest, NULL);';assert s.count(a)==1
s=s.replace(a,'   if (tbuf->latest != &tbuf->b) {\n      blustone_latest_trace(tbuf->latest, &tbuf->b, 1);\n      pipe_resource_reference(&tbuf->latest, NULL);\n   }')
a='   if (tres->latest != &tres->b)\n           pipe_resource_reference(&tres->latest, NULL);';assert s.count(a)==1
s=s.replace(a,'   if (tres->latest != &tres->b) {\n      blustone_latest_trace(tres->latest, &tres->b, 2);\n      pipe_resource_reference(&tres->latest, NULL);\n   }');p.write_text(s,encoding='utf-8')
p=root/'d3d12_resource.cpp';s=p.read_text(encoding='utf-8')
a='#include "d3d12_resource.h"';assert s.count(a)==1
s=s.replace(a,a+'\nvoid d3d12_lab_map_trace(struct pipe_resource *resource, int delta);')
a='   pipe_resource_reference(&ptrans->resource, pres);';assert s.count(a)==1
s=s.replace(a,a+'\n   d3d12_lab_map_trace(ptrans->resource, 1);')
a='   pipe_resource_reference(&ptrans->resource, NULL);';assert s.count(a)==1
s=s.replace(a,'   d3d12_lab_map_trace(ptrans->resource, -1);\n'+a);p.write_text(s,encoding='utf-8')
