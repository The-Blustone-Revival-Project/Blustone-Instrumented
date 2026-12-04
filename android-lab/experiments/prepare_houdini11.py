"""Prepare, never install, a pinned Android11 translator payload for a lab clone.

Reference pin: casualsnek/waydroid_script stuff/houdini.py, Android11 entry.
The original archive/recipe are retained privately; no third-party script runs.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path,PurePosixPath
import posixpath
import stat
import tarfile
import zipfile

ARCHIVE_SHA='c46fce463ca55eefa66965119e70d80255ca2f5f26ea31ce7ca010b7829440ed'
PREFIX='vendor_intel_proprietary_houdini-81f2a51ef539a35aead396ab7fce2adf89f46e88/prebuilts/'

def prepare(archive,output,manifest,existing_sdk_init=False):
    raw=archive.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ARCHIVE_SHA:raise ValueError('Archive pin mismatch')
    records=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as source,tarfile.open(output,'x') as target:
        for member in source.infolist():
            if not member.filename.startswith(PREFIX):continue
            relative=member.filename[len(PREFIX):].rstrip('/')
            if not relative:continue
            # Google's inspected ndk_translation.rc already registers these
            # interpreter files. Retain that generic init flow, avoiding duplicates.
            if existing_sdk_init and relative=='etc/init/houdini.rc':continue
            path=PurePosixPath(relative)
            if path.is_absolute() or '..' in path.parts:raise ValueError('Unsafe payload path')
            name='system/'+str(path);item=tarfile.TarInfo(name)
            item.uid=item.gid=0;item.mtime=0
            mode=member.external_attr>>16
            if member.is_dir():
                item.type=tarfile.DIRTYPE;item.mode=0o755;target.addfile(item);continue
            data=source.read(member)
            if stat.S_ISLNK(mode):
                link=data.decode('utf-8')
                resolved=posixpath.normpath(posixpath.join(posixpath.dirname('/'+name),link))
                if link.startswith('/') or not resolved.startswith('/system/'):raise ValueError('Unsafe payload symlink')
                item.type=tarfile.SYMTYPE;item.linkname=link;item.mode=0o777;target.addfile(item)
                records.append({'path':name,'link':link});continue
            # This Android11 package was laid out under vendor in WSA. The
            # inspected recipe installs it under system; adjust only its paths.
            if relative.startswith('etc/binfmt_misc/') or relative=='etc/init/houdini.rc':
                data=data.replace(b'/vendor/',b'/system/')
            item.mode=0o755 if (mode&0o111) else 0o644
            item.size=len(data);target.addfile(item,io.BytesIO(data))
            records.append({'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
    manifest.write_text(json.dumps({'archiveSha256':ARCHIVE_SHA,'installed':False,'existingSdkInit':existing_sdk_init,'files':records},indent=2),encoding='utf-8')
    print('Prepared',len(records),'payload files/links; not installed')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path);p.add_argument('output',type=Path);p.add_argument('manifest',type=Path)
    p.add_argument('--existing-sdk-init',action='store_true')
    a=p.parse_args();prepare(a.archive,a.output,a.manifest,a.existing_sdk_init)
