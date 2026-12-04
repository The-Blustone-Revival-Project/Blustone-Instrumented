'Count frontend deferred-reference ownership; never release or inspect payloads.'
from pathlib import Path
import sys
base=Path(sys.argv[1])
p=base/'src/gallium/drivers/d3d12/d3d12_bufmgr.cpp';s=p.read_text(encoding='utf-8')
a='static int64_t lab_resource_new, lab_resource_free, lab_pending;';assert s.count(a)==1
s=s.replace(a,a+r'''
static int64_t lab_deferred[4];
extern "C" void blustone_deferred_count(int kind, int delta)
{
   if (debug_get_option_blustone_lifetime() && kind >= 0 && kind < 4)
      p_atomic_add(&lab_deferred[kind], delta);
}
''')
a='   lab_resource_samples(p_atomic_read(&lab_resource_new));';assert s.count(a)==1
s=s.replace(a,a+r'''
   _debug_printf("BLUSTONE_DEFERRED shared=%lld local=%lld repeated=%lld failed=%lld\n",
      (long long)p_atomic_read(&lab_deferred[0]), (long long)p_atomic_read(&lab_deferred[1]),
      (long long)p_atomic_read(&lab_deferred[2]), (long long)p_atomic_read(&lab_deferred[3]));
''');p.write_text(s,encoding='utf-8')
for name in ['shared.c','context.c','bufferobj.c']:
 p=base/'src/mesa/main'/name;s=p.read_text(encoding='utf-8')
 # Declaration after the first include, where std integer types aren't needed.
 pos=s.index('\n',s.index('#include '));s=s[:pos+1]+'extern void blustone_deferred_count(int kind, int delta);\n'+s[pos+1:]
 if name=='shared.c':
  a='               util_dynarray_append(&only_user->ReleaseResources, resource);';assert s.count(a)==1
  s=s.replace(a,a+'\n               blustone_deferred_count(1, 1);')
  a='            _mesa_set_add(&ctx->Shared->ReleaseResources, resource);';assert s.count(a)==1
  b='''            unsigned before = ctx->Shared->ReleaseResources.entries;
            struct set_entry *added = _mesa_set_add(&ctx->Shared->ReleaseResources, resource);
            blustone_deferred_count(!added ? 3 : (before == ctx->Shared->ReleaseResources.entries ? 2 : 0), 1);'''
  s=s.replace(a,b)
 elif name=='context.c':
  a='   util_dynarray_clear(&ctx->ReleaseResources);';assert s.count(a)==1
  s=s.replace(a,'   blustone_deferred_count(1, -(int)count);\n'+a)
 else:
  a='''      if (_mesa_release_pending_resource(ctx, releasebuf, false))
         _mesa_set_remove(&ctx->Shared->ReleaseResources, entry);''';assert s.count(a)==1
  s=s.replace(a,'''      if (_mesa_release_pending_resource(ctx, releasebuf, false)) {
         _mesa_set_remove(&ctx->Shared->ReleaseResources, entry);
         blustone_deferred_count(0, -1);
      }''')
 p.write_text(s,encoding='utf-8')
