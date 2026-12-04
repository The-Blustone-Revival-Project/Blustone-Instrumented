'Opt-in allocation/retirement counters; no buffer contents or account data.'
from pathlib import Path
import sys
root=Path(sys.argv[1])/'src/gallium/drivers/d3d12'
p=root/'d3d12_bufmgr.cpp';s=p.read_text(encoding='utf-8')
helpers=r'''
#include "util/u_debug.h"
#include "util/u_atomic.h"
DEBUG_GET_ONCE_BOOL_OPTION(blustone_lifetime, "BLUSTONE_D3D12_LIFETIME_STATS", false)
static int64_t lab_wrapped_new, lab_wrapped_free, lab_direct_new, lab_direct_free;
static int64_t lab_resource_new, lab_resource_free, lab_pending;
void d3d12_lab_lifetime_resource(bool created)
{
   if (!debug_get_option_blustone_lifetime()) return;
   if (created) p_atomic_inc(&lab_resource_new); else p_atomic_inc(&lab_resource_free);
}
void d3d12_lab_lifetime_pending(int delta)
{
   if (debug_get_option_blustone_lifetime()) p_atomic_add(&lab_pending, delta);
}
static void lab_lifetime_freebo(bool wrapped)
{
   if (!debug_get_option_blustone_lifetime()) return;
   if (wrapped) p_atomic_inc(&lab_wrapped_free); else p_atomic_inc(&lab_direct_free);
}
static void lab_lifetime_newbo(struct d3d12_screen *screen, bool wrapped)
{
   if (!debug_get_option_blustone_lifetime()) return;
   if (!wrapped) { p_atomic_inc(&lab_direct_new); return; }
   int64_t n = p_atomic_inc_return(&lab_wrapped_new);
   if ((n & 4095) != 0) return;
   uint64_t completed = screen->fence ? screen->fence->GetCompletedValue() : 0;
   _debug_printf("BLUSTONE_LIFETIME wrapped_new=%llu wrapped_free=%llu direct_new=%llu direct_free=%llu resource_new=%llu resource_free=%llu pending=%lld completed=%llu\n",
      (unsigned long long)n, (unsigned long long)p_atomic_read(&lab_wrapped_free),
      (unsigned long long)p_atomic_read(&lab_direct_new), (unsigned long long)p_atomic_read(&lab_direct_free),
      (unsigned long long)p_atomic_read(&lab_resource_new), (unsigned long long)p_atomic_read(&lab_resource_free),
      (long long)p_atomic_read(&lab_pending), (unsigned long long)completed);
}
'''
a='#include <dxguids/dxguids.h>';assert s.count(a)==1;s=s.replace(a,a+'\n'+helpers)
for a,b in [('   bo->res = res;','   bo->res = res;\n   lab_lifetime_newbo(screen, false);'),('   bo->buffer = buf;','   bo->buffer = buf;\n   lab_lifetime_newbo(screen, true);'),('      if (bo->buffer)\n         pb_reference(&bo->buffer, NULL);','      lab_lifetime_freebo(bo->buffer != nullptr);\n      if (bo->buffer)\n         pb_reference(&bo->buffer, NULL);'),('      list_del(&entry->link);','      list_del(&entry->link);\n      d3d12_lab_lifetime_pending(-1);')]:
 assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b)
p.write_text(s,encoding='utf-8')
p=root/'d3d12_resource.cpp';s=p.read_text(encoding='utf-8')
a='#include "d3d12_resource.h"';assert s.count(a)==1;s=s.replace(a,a+'\nvoid d3d12_lab_lifetime_resource(bool created);')
a='   struct d3d12_resource *resource = d3d12_resource(presource);';assert s.count(a)==1;s=s.replace(a,a+'\n   d3d12_lab_lifetime_resource(false);')
a='   return d3d12_resource_create_or_place(d3d12_screen(pscreen), res, templ, nullptr, 0);';assert s.count(a)==1
s=s.replace(a,'   struct pipe_resource *result = d3d12_resource_create_or_place(d3d12_screen(pscreen), res, templ, nullptr, 0);\n   if (result) d3d12_lab_lifetime_resource(true);\n   return result;');p.write_text(s,encoding='utf-8')
p=root/'d3d12_batch.cpp';s=p.read_text(encoding='utf-8')
a='#include "d3d12_resource.h"';assert s.count(a)==1;s=s.replace(a,a+'\nvoid d3d12_lab_lifetime_pending(int delta);')
for a in ['               list_addtail(&local_entries[i]->link, &screen->pending_free_list);','               list_addtail(&shared_entries[i]->link, &screen->pending_free_list);']:
 assert s.count(a)==1;s=s.replace(a,a+'\n               d3d12_lab_lifetime_pending(1);')
p.write_text(s,encoding='utf-8')
