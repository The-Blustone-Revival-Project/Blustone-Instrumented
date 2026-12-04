'Bounded weak metadata samples; destructor synchronization prevents stale reads.'
from pathlib import Path
import sys
root=Path(sys.argv[1])/'src/gallium/drivers/d3d12'
p=root/'d3d12_bufmgr.cpp';s=p.read_text(encoding='utf-8')
a='void d3d12_lab_lifetime_resource(bool created)\n{\n   if (!debug_get_option_blustone_lifetime()) return;\n   if (created) p_atomic_inc(&lab_resource_new); else p_atomic_inc(&lab_resource_free);\n}'
b=r'''
#include <atomic>
#include <mutex>
struct LabWeakResource {
   std::atomic<struct pipe_resource *> pointer{nullptr};
   uint64_t sequence = 0;
   void *origin = nullptr;
};
static LabWeakResource lab_resources[256];
static std::mutex lab_resource_mutex;
static unsigned lab_slot(struct pipe_resource *resource)
{
   uintptr_t p = reinterpret_cast<uintptr_t>(resource);
   return ((p >> 6) ^ (p >> 14)) & 255;
}
void d3d12_lab_lifetime_resource(struct pipe_resource *resource, bool created, void *origin)
{
   if (!debug_get_option_blustone_lifetime()) return;
   unsigned index = lab_slot(resource);
   if (created) {
      uint64_t n = p_atomic_inc_return(&lab_resource_new);
      if ((n & 1023) == 0) {
         std::lock_guard<std::mutex> guard(lab_resource_mutex);
         auto &slot = lab_resources[index];
         if (!slot.pointer.load(std::memory_order_relaxed)) {
            slot.sequence = n;
            slot.origin = origin;
            slot.pointer.store(resource, std::memory_order_release);
         }
      }
   } else {
      p_atomic_inc(&lab_resource_free);
      if (lab_resources[index].pointer.load(std::memory_order_acquire) == resource) {
         std::lock_guard<std::mutex> guard(lab_resource_mutex);
         auto &slot = lab_resources[index];
         if (slot.pointer.load(std::memory_order_relaxed) == resource)
            slot.pointer.store(nullptr, std::memory_order_release);
      }
   }
}
static void lab_resource_samples(uint64_t now)
{
   struct Snapshot { uint64_t sequence; void *origin; int refs; unsigned target, width, usage; } samples[4];
   unsigned old = 0, one = 0, two = 0, many = 0, saved = 0;
   {
      // Destruction clears a sampled pointer under this mutex BEFORE freeing.
      // No GPU API or other resource callbacks are invoked while it is held.
      std::lock_guard<std::mutex> guard(lab_resource_mutex);
      for (auto &slot : lab_resources) {
         auto *resource = slot.pointer.load(std::memory_order_relaxed);
         if (!resource || now - slot.sequence < 65536) continue;
         int refs = p_atomic_read(&resource->reference.count);
         if (refs <= 0) continue;
         ++old;
         if (refs == 1) ++one; else if (refs == 2) ++two; else ++many;
         if (saved < 4) samples[saved++] = {slot.sequence, slot.origin, refs,
            (unsigned)resource->target, resource->width0, (unsigned)resource->usage};
      }
   }
   _debug_printf("BLUSTONE_OWNERS old=%u refs1=%u refs2=%u refsMore=%u\n", old, one, two, many);
   for (unsigned i = 0; i < saved; ++i) {
      auto &v = samples[i];
      _debug_printf("BLUSTONE_RESOURCE sequence=%llu origin=%p refs=%d target=%u width=%u usage=%u\n",
         (unsigned long long)v.sequence, v.origin, v.refs, v.target, v.width, v.usage);
   }
}
'''
assert s.count(a)==1;s=s.replace(a,b)
a='      (long long)p_atomic_read(&lab_pending), (unsigned long long)completed);';assert s.count(a)==1
s=s.replace(a,a+'\n   lab_resource_samples(p_atomic_read(&lab_resource_new));');p.write_text(s,encoding='utf-8')
p=root/'d3d12_resource.cpp';s=p.read_text(encoding='utf-8')
for a,b in [('void d3d12_lab_lifetime_resource(bool created);','void d3d12_lab_lifetime_resource(struct pipe_resource *resource, bool created, void *origin);'),('   d3d12_lab_lifetime_resource(false);','   d3d12_lab_lifetime_resource(presource, false, nullptr);'),('   if (result) d3d12_lab_lifetime_resource(true);','   if (result) d3d12_lab_lifetime_resource(result, true, __builtin_return_address(0));')]:
 assert s.count(a)==1;s=s.replace(a,b)
p.write_text(s,encoding='utf-8')
