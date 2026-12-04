'Optional exact queued-pointer tracking and regular deferred frontend cleanup.'
from pathlib import Path
import sys
base=Path(sys.argv[1]);p=base/'src/gallium/auxiliary/util/u_threaded_context.h';s=p.read_text(encoding='utf-8')
a='   BITSET_DECLARE(buffer_list, TC_BUFFER_ID_MASK + 1);';assert s.count(a)==1
s=s.replace(a,a+'\n   uintptr_t *queued_resources; /* weak identities of direct queued arguments */\n   unsigned queued_resources_overflow;')
a='/* Set a buffer binding and add it to the buffer list. */';assert s.count(a)==1
helpers=r'''
#define TC_QUEUED_RESOURCE_CAPACITY 4096
static inline unsigned tc_queued_resource_hash(uintptr_t pointer)
{
   return ((pointer >> 4) ^ (pointer >> 17)) & (TC_QUEUED_RESOURCE_CAPACITY - 1);
}
static inline void tc_record_queued_resource(struct tc_buffer_list *list, struct pipe_resource *resource)
{
   if (!resource || !list->queued_resources) return;
   uintptr_t pointer = (uintptr_t)resource;
   unsigned index = tc_queued_resource_hash(pointer);
   for (unsigned n = 0; n < TC_QUEUED_RESOURCE_CAPACITY; ++n) {
      uintptr_t old = p_atomic_read(&list->queued_resources[index]);
      if (old == pointer) return;
      if (!old) { p_atomic_set(&list->queued_resources[index], pointer); return; }
      index = (index + 1) & (TC_QUEUED_RESOURCE_CAPACITY - 1);
   }
   p_atomic_set(&list->queued_resources_overflow, 1); /* conservative, never drop an unknown reference */
}
static inline bool tc_queued_resource_contains(struct tc_buffer_list *list, struct pipe_resource *resource)
{
   if (!list->queued_resources || p_atomic_read(&list->queued_resources_overflow)) return true;
   uintptr_t pointer = (uintptr_t)resource;
   unsigned index = tc_queued_resource_hash(pointer);
   for (unsigned n = 0; n < TC_QUEUED_RESOURCE_CAPACITY; ++n) {
      uintptr_t value = p_atomic_read(&list->queued_resources[index]);
      if (value == pointer) return true;
      if (!value) return false;
      index = (index + 1) & (TC_QUEUED_RESOURCE_CAPACITY - 1);
   }
   return true;
}
'''
s=s.replace(a,helpers+'\n'+a)
a='   BITSET_SET(next->buffer_list, id & TC_BUFFER_ID_MASK);';assert s.count(a)==1
s=s.replace(a,a+'\n   tc_record_queued_resource(next, buf);')
a='bool\nthreaded_context_is_buffer_on_busy_list(struct pipe_context *_pipe, struct pipe_resource *resource);';assert s.count(a)==1
s=s.replace(a,a+'\nbool\nthreaded_context_has_queued_buffer_reference(struct pipe_context *pipe, struct pipe_resource *resource);');p.write_text(s,encoding='utf-8')
p=base/'src/gallium/auxiliary/util/u_threaded_context.c';s=p.read_text(encoding='utf-8')
a='DEBUG_GET_ONCE_BOOL_OPTION(blustone_tc_orphan, "BLUSTONE_TC_BUFFER_ORPHAN", true)';assert s.count(a)==1
s=s.replace(a,a+'\nDEBUG_GET_ONCE_BOOL_OPTION(blustone_exact_shared, "BLUSTONE_TC_EXACT_SHARED_RELEASE", false)')
a='   BITSET_SET(next->buffer_list, id & TC_BUFFER_ID_MASK);';assert s.count(a)==1
s=s.replace(a,a+'\n   tc_record_queued_resource(next, buf);')
a='   BITSET_ZERO(buf_list->buffer_list);';assert s.count(a)==1
s=s.replace(a,a+'''
   if (buf_list->queued_resources) {
      for (unsigned j = 0; j < TC_QUEUED_RESOURCE_CAPACITY; ++j)
         p_atomic_set(&buf_list->queued_resources[j], 0);
      p_atomic_set(&buf_list->queued_resources_overflow, 0);
   }''')
a='   for (unsigned i = 0; i < TC_MAX_BUFFER_LISTS; i++)\n      util_queue_fence_init(&tc->buffer_lists[i].driver_flushed_fence);';assert s.count(a)==1
s=s.replace(a,'''   for (unsigned i = 0; i < TC_MAX_BUFFER_LISTS; i++) {
      util_queue_fence_init(&tc->buffer_lists[i].driver_flushed_fence);
      if (debug_get_option_blustone_exact_shared()) {
         tc->buffer_lists[i].queued_resources = CALLOC(TC_QUEUED_RESOURCE_CAPACITY, sizeof(uintptr_t));
         tc->buffer_lists[i].queued_resources_overflow = !tc->buffer_lists[i].queued_resources;
      }
   }''')
a='      util_queue_fence_destroy(&tc->buffer_lists[i].driver_flushed_fence);';assert s.count(a)==1
s=s.replace(a,a+'\n      FREE(tc->buffer_lists[i].queued_resources);')
s+=r'''
/* This is a lifetime query, not the storage-generation/GPU-busy heuristic.
 * Cached driver bindings own their resources. Direct queued borrowed arguments
 * are recorded by tc_bind_buffer/tc_add_to_buffer_list; reference-owning calls
 * remain safe independently. The driver/GPU busy query above is unchanged. */
bool threaded_context_has_queued_buffer_reference(struct pipe_context *pipe, struct pipe_resource *resource)
{
   if (!debug_get_option_blustone_exact_shared())
      return threaded_context_is_buffer_on_busy_list(pipe, resource);
   struct threaded_context *tc = threaded_context(pipe);
   for (unsigned i = 0; i < TC_MAX_BUFFER_LISTS; ++i) {
      struct tc_buffer_list *list = &tc->buffer_lists[i];
      if (!util_queue_fence_is_signalled(&list->driver_flushed_fence) &&
          tc_queued_resource_contains(list, resource)) return true;
   }
   return false;
}
''';p.write_text(s,encoding='utf-8')
p=base/'src/mesa/main/mtypes.h';s=p.read_text(encoding='utf-8');a='   struct set ReleaseResources; /**< in use by some context */';assert s.count(a)==1
s=s.replace(a,a+'\n   unsigned PendingResourcePruneTick; /* protected by Shared->Mutex */');p.write_text(s,encoding='utf-8')
p=base/'src/mesa/main/shared.h';s=p.read_text(encoding='utf-8');a='#endif';assert s.count(a)==1
s=s.replace(a,'''#ifdef __cplusplus
extern "C" {
#endif
void _mesa_prune_pending_resources(struct gl_context *ctx);
void _mesa_maybe_prune_pending_resources(struct gl_context *ctx);
#ifdef __cplusplus
}
#endif
#endif''');p.write_text(s,encoding='utf-8')
p=base/'src/mesa/main/shared.c';s=p.read_text(encoding='utf-8')
a='#include "shared.h"';assert s.count(a)==1
s=s.replace(a,a+'\n#include "context.h"\n#include "util/u_debug.h"\nDEBUG_GET_ONCE_BOOL_OPTION(blustone_pending_gc, "BLUSTONE_PENDING_RESOURCE_GC", false)')
a='      bool is_busy = threaded_context_is_buffer_on_busy_list(shared_ctx->st->pipe, resource);';assert s.count(a)==1
s=s.replace(a,'      if (!shared_ctx->st->is_threaded_context) continue;\n      bool is_busy = threaded_context_has_queued_buffer_reference(shared_ctx->st->pipe, resource);')
start=s.index('\nbool\n_mesa_release_pending_resource(')
qstart=s.index('      struct gl_context *only_user = NULL;',start)
qend=s.index('      simple_mtx_unlock(&ctx->Shared->Mutex);',qstart)
queue=s[qstart:qend]
assert s[start:].strip().endswith('return true;\n}')
replacement=r'''
static bool release_pending_resource_locked(struct gl_context *ctx, struct pipe_resource *resource, bool frontend_released)
{
'''+queue+r'''
   if (is_busy) return !!only_user;
   pipe_resource_release(ctx->pipe, resource);
   return true;
}
static void prune_pending_resources_locked(struct gl_context *ctx)
{
   set_foreach(&ctx->Shared->ReleaseResources, entry) {
      struct pipe_resource *resource = (void *)entry->key;
      if (release_pending_resource_locked(ctx, resource, false)) {
         _mesa_set_remove(&ctx->Shared->ReleaseResources, entry);
         blustone_deferred_count(0, -1);
      }
   }
   _mesa_clear_releasebufs(ctx); /* current frontend is the sole TC producer */
}
void _mesa_prune_pending_resources(struct gl_context *ctx)
{
   simple_mtx_lock(&ctx->Shared->Mutex);
   prune_pending_resources_locked(ctx);
   simple_mtx_unlock(&ctx->Shared->Mutex);
}
static void maybe_prune_pending_resources_locked(struct gl_context *ctx)
{
   if (!debug_get_option_blustone_pending_gc()) return;
   _mesa_clear_releasebufs(ctx);
   if ((++ctx->Shared->PendingResourcePruneTick & 127) == 0)
      prune_pending_resources_locked(ctx);
}
void _mesa_maybe_prune_pending_resources(struct gl_context *ctx)
{
   if (!debug_get_option_blustone_pending_gc() || !ctx->st->is_threaded_context) return;
   simple_mtx_lock(&ctx->Shared->Mutex);
   maybe_prune_pending_resources_locked(ctx);
   simple_mtx_unlock(&ctx->Shared->Mutex);
}
bool _mesa_release_pending_resource(struct gl_context *ctx, struct pipe_resource *resource, bool frontend_released)
{
   assert(resource && resource->target == PIPE_BUFFER);
   if (ctx->st->is_threaded_context && ctx->Shared->RefCount > 1) {
      simple_mtx_lock(&ctx->Shared->Mutex);
      maybe_prune_pending_resources_locked(ctx);
      bool released = release_pending_resource_locked(ctx, resource, frontend_released);
      simple_mtx_unlock(&ctx->Shared->Mutex);
      return released;
   }
   pipe_resource_release(ctx->pipe, resource);
   return true;
}
'''
s=s[:start]+replacement;p.write_text(s,encoding='utf-8')
p=base/'src/mesa/main/bufferobj.c';s=p.read_text(encoding='utf-8')
a='''   set_foreach(&ctx->Shared->ReleaseResources, entry) {
      struct pipe_resource *releasebuf = (void*)entry->key;
      if (_mesa_release_pending_resource(ctx, releasebuf, false)) {
         _mesa_set_remove(&ctx->Shared->ReleaseResources, entry);
         blustone_deferred_count(0, -1);
      }
   }
   _mesa_clear_releasebufs(ctx);''';assert s.count(a)==1
s=s.replace(a,'   _mesa_prune_pending_resources(ctx);');p.write_text(s,encoding='utf-8')
p=base/'src/mesa/state_tracker/st_util.h';s=p.read_text(encoding='utf-8')
a='#include "main/context.h"';assert s.count(a)==1;s=s.replace(a,a+'\n#include "main/shared.h"')
a='st_validate_state(struct st_context *st, const st_state_bitset pipeline_state_mask)\n{\n   struct gl_context *ctx = st->ctx;';assert s.count(a)==1
s=s.replace(a,a+'\n   _mesa_maybe_prune_pending_resources(ctx);');p.write_text(s,encoding='utf-8')
