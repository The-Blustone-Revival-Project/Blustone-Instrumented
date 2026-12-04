"""Keep GPU-completed BO reclamation outside cache/slab pool locks."""
from pathlib import Path
import sys
root=Path(sys.argv[1])/"src/gallium/drivers/d3d12"
p=root/"d3d12_bufmgr.cpp";s=p.read_text(encoding="utf-8")
a="""   d3d12_screen_reclaim_completed(screen);
   HRESULT hres;
   do {
      hres = dev->CreateCommittedResource"""
b="""   /* Called under pb cache/slab locks: reclamation belongs to init_buffer. */
   HRESULT hres = dev->CreateCommittedResource"""
assert s.count(a)==1;s=s.replace(a,b)
a="""                                         IID_PPV_ARGS(&res));
   } while (hres == E_OUTOFMEMORY && d3d12_screen_reclaim_one(screen));"""
assert s.count(a)==1;s=s.replace(a,"                                         IID_PPV_ARGS(&res));")
p.write_text(s,encoding="utf-8")
p=root/"d3d12_resource.cpp";s=p.read_text(encoding="utf-8")
a="   buf = bufmgr->create_buffer(bufmgr, templ->width0, &buf_desc);"
b="""   /* Releasing completed BOs can reenter these pool managers.  Never do
    * it from their create_buffer callback while their mutexes are held. */
   d3d12_screen_reclaim_completed(screen);
   do {
      buf = bufmgr->create_buffer(bufmgr, templ->width0, &buf_desc);
   } while (!buf && d3d12_screen_reclaim_one(screen));"""
assert s.count(a)==1;s=s.replace(a,b);p.write_text(s,encoding="utf-8")
