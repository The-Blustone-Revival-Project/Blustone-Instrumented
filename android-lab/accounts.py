"""Private, persistent account profiles for the single isolated Android lab.

The replica remains the only writer of gameplay state. Only the stopped game's
identity, user databases and preferences are swapped; downloaded art stays put.
"""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
import threading
import time
import uuid
from urllib.request import Request, urlopen

PACKAGE = 'com.vshower.prd_sr.instrumented'
ACTIVITY = PACKAGE+'/com.vshower.instrumented.InstrumentedActivity'
SCOPED = ('files/cloud','files/local/USER.db','files/local/ETC.db',
          'shared_prefs','databases','app_webview','no_backup','cache')
NATIVE = ('files/cloud','files/local/USER.db','files/local/ETC.db')
MAX_ARCHIVE = 128*1024*1024


def identity(raw):
    try:
        value=json.loads(raw)['V2']['using']
        if type(value['pvid']) is not int or value['pvid']<=0:
            raise ValueError()
        if not isinstance(value['vs_token'],str) or not isinstance(value['sns_list'],dict):
            raise ValueError()
        return value
    except (ValueError,KeyError,TypeError):
        raise ValueError('Unrecognized client account file; existing data retained') from None


def validate_archive(raw):
    if len(raw)>MAX_ARCHIVE:raise ValueError('Account profile exceeds size limit')
    seen=set()
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as archive:
        total=0
        for item in archive:
            name=item.name.rstrip('/')
            p=PurePosixPath(name)
            if p.is_absolute() or '..' in p.parts or not any(name==r or name.startswith(r+'/') for r in SCOPED):
                raise ValueError('Account archive contains an unexpected path')
            if name in seen or not (item.isfile() or item.isdir()):
                raise ValueError('Account archive contains an unsupported entry')
            seen.add(name);total+=item.size
            if total>MAX_ARCHIVE:raise ValueError('Account profile exceeds size limit')
        if 'files/cloud/v2pv.acct' not in seen:raise ValueError('Account archive has no identity')
        data=archive.extractfile('files/cloud/v2pv.acct').read()
    return identity(data)


def new_archive(account):
    # Native cloud storage uses SNS objects; wire responses use string IDs.
    sns={k:({'id':v} if isinstance(v,str) else v) for k,v in account['sns_list'].items()}
    raw=json.dumps({'V2':{'using':{'pvid':account['pvid'],'vs_token':account['vs_token'],'sns_list':sns}}}).encode()
    output=io.BytesIO()
    with tarfile.open(fileobj=output,mode='w') as archive:
        item=tarfile.TarInfo('files/cloud/v2pv.acct');item.size=len(raw);item.mode=0o600
        archive.addfile(item,io.BytesIO(raw))
    result=output.getvalue();validate_archive(result);return result


def native_archive(raw):
    validate_archive(raw)
    output=io.BytesIO()
    with tarfile.open(fileobj=output,mode='w') as target:
        with tarfile.open(fileobj=io.BytesIO(raw)) as source:
            for item in source:
                if any(item.name.rstrip('/')==root or item.name.startswith(root+'/') for root in NATIVE):
                    target.addfile(item,source.extractfile(item) if item.isfile() else None)
    return output.getvalue()


class AndroidProfiles:
    def adb(self,*args,input=None,check=True,timeout=30):
        return subprocess.run(['adb','-s','emulator-5554',*args],input=input,
            capture_output=True,check=check,timeout=timeout)

    def identity(self):
        reply=self.adb('exec-out','run-as',PACKAGE,'cat','files/cloud/v2pv.acct',check=False)
        if b'No such file' in reply.stderr+reply.stdout:return None
        if reply.returncode:
            raise RuntimeError('Cannot read the isolated client identity')
        if not reply.stdout.strip():return None
        try:
            using=json.loads(reply.stdout).get("V2",{}).get("using")
            if using is None or using=={} or using.get("pvid")==0:return None
        except (ValueError,AttributeError):pass
        return identity(reply.stdout)

    def stop(self):self.adb('shell','am','force-stop',PACKAGE)

    def launch(self):
        # Guest native translation occasionally exits during cold startup.
        # Do not report a successful switch before observing startup stability.
        for attempt in range(2):
            self.adb('shell','am','start','-n',ACTIVITY)
            for second in range(15):
                time.sleep(1)
                process=self.adb('shell','pidof',PACKAGE,check=False)
                if second>=1 and (process.returncode or not process.stdout.strip()):break
            else:return
        raise RuntimeError('Native game exited during startup after a retry; previous profile will be restored')

    def capture(self):
        present=[r for r in SCOPED if self.adb('shell','run-as',PACKAGE,'test','-e',r,check=False).returncode==0]
        raw=self.adb('exec-out','run-as',PACKAGE,'tar','-cf','-',*present,timeout=60).stdout
        validate_archive(raw);return raw

    def restore(self,raw):
        # SDK/WebView caches are backed up but intentionally cold-created.
        # Replaying their process/session initialization flags can stall Ads
        # before the game's login handshake. Native account/preferences stay.
        raw=native_archive(raw)
        # Paths are fixed constants, never supplied by an HTTP/tool caller.
        self.adb('shell','run-as',PACKAGE,'rm','-rf',*SCOPED)
        self.adb('exec-in','run-as',PACKAGE,'tar','-xf','-',input=raw,timeout=60)

    def clear(self):self.adb('shell','run-as',PACKAGE,'rm','-rf',*SCOPED)


class LabReplica:
    def __init__(self,state_file):self.path=Path(state_file)

    def snapshot(self):
        try:return json.loads(self.path.read_text())
        except Exception:raise RuntimeError('Lab state is unavailable; account changes refused') from None

    def check(self,pvid):
        game=dict(self.snapshot()['gameStates']).get(pvid)
        if game and (game.get('active_battle') or {}).get('state')=='active':
            raise ValueError('Finish the active battle before changing accounts')

    def register(self,profile_id,name):
        payload={'device_id':'lab-profile-'+profile_id,'platform':'android','srv_id':1}
        request=Request('http://127.0.0.1:8080/v2/account/RegisterGuest',
            data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        with urlopen(request,timeout=15) as reply:result=json.load(reply)
        account=result.get('ret_data',{})
        if result.get('result_code')!=1 or not all(k in account for k in ('pvid','sns_list','vs_token')):
            raise RuntimeError('Local guest registration failed; retry this profile to resume')
        return account


class Accounts:
    def __init__(self,directory,replica,device=None,allow_launch=lambda:True):
        self.root=Path(directory);self.replica=replica;self.device=device or AndroidProfiles()
        self.allow_launch=allow_launch;self.lock=threading.RLock();self.busy=False;self.job=None
        self.registry=None

    def atomic(self,path,raw):
        path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.part')
        try:
            with temp.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
            temp.chmod(0o600);os.replace(temp,path)
            fd=os.open(path.parent,os.O_RDONLY)
            try:os.fsync(fd)
            finally:os.close(fd)
        finally:
            if temp.exists():temp.unlink()

    def save(self):self.atomic(self.root/'registry.json',json.dumps(self.registry).encode())

    def load(self):
        if self.registry is not None:return
        self.root.mkdir(parents=True,exist_ok=True,mode=0o700)
        file=self.root/'registry.json'
        if file.exists():
            candidate=json.loads(file.read_text())
            if candidate.get('version')!=1:raise ValueError('Unsupported account registry')
            ids=[p['id'] for p in candidate['profiles']]
            if len(ids)!=len(set(ids)) or any(not re.fullmatch('[0-9a-f]{32}',i) for i in ids) or (candidate['active'] is not None and candidate['active'] not in ids):
                raise ValueError('Invalid account registry')
            self.registry=candidate
            self.recover()
            return
        current=self.device.identity();state=self.replica.snapshot()
        self.registry={'version':1,'active':None,'profiles':[],
            'protected':[a['pvid'] for a in state['accounts'] if not current or a['pvid']!=current['pvid']]}
        if current:
            profile={'id':uuid.uuid4().hex,'name':'Development','pvid':current['pvid'],'createdAt':time.time()}
            self.registry['profiles'].append(profile);self.registry['active']=profile['id']
        self.save()

    def recover(self):
        journal=self.root/'transition.json'
        if not journal.exists():return
        transaction=json.loads(journal.read_text())
        self.device.stop()
        previous=transaction['previous']
        if previous:self.device.restore(self.read_archive(self.profile(previous)))
        else:self.device.clear()
        self.registry['active']=previous;self.save()
        journal.unlink()
        if self.allow_launch():self.device.launch()

    def profile(self,account_id):
        if not isinstance(account_id,str) or not re.fullmatch('[0-9a-f]{32}',account_id):raise ValueError('Invalid account ID')
        row=next((p for p in self.registry['profiles'] if p['id']==account_id),None)
        if row is None:raise ValueError('Unknown lab account')
        return row

    def read_archive(self,profile):
        if not re.fullmatch(r'[0-9a-f]{32}-[0-9a-f]{32}\.tar',profile.get('archive','')):raise ValueError('Invalid profile archive')
        raw=(self.root/profile['archive']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=profile['sha256'] or validate_archive(raw)['pvid']!=profile['pvid']:
            raise ValueError('Account backup integrity check failed')
        return raw

    def store_archive(self,profile,raw):
        if validate_archive(raw)['pvid']!=profile['pvid']:raise ValueError('Client identity changed; refusing to overwrite another profile')
        name=profile['id']+'-'+uuid.uuid4().hex+'.tar'
        self.atomic(self.root/name,raw)
        profile.update(archive=name,sha256=hashlib.sha256(raw).hexdigest(),savedAt=time.time())
        self.save()

    def public(self):
        with self.lock:
            self.load();snapshot=self.replica.snapshot();games=dict(snapshot['gameStates'])
            profiles=[]
            for p in self.registry['profiles']:
                game=games.get(p.get('pvid'),{})
                profiles.append({k:p[k] for k in ('id','name','pvid','createdAt','savedAt') if k in p})
                profiles[-1].update(level=min(100,int(game.get('exp',0)//100)+1),
                    clearedStages=len(game.get('cleared_stage_ids',[])),registered='pvid' in p)
            return {'activeAccountId':self.registry['active'],'accounts':profiles,'busy':self.busy,'operation':self.job}

    def brief(self):
        with self.lock:
            if self.registry is None:return {'busy':False,'active':None,'operation':None}
            active=next((p for p in self.registry['profiles'] if p['id']==self.registry['active']),None)
            return {'busy':self.busy,'active':{k:active[k] for k in ('id','name','pvid') if k in active} if active else None,'operation':self.job}

    def start(self,action,args):
        with self.lock:
            self.load()
            if self.busy:raise ValueError('An account operation is already running')
            if action not in ('create','switch','logout'):raise ValueError('Unknown account operation')
            if action=='create':
                name=args.get('name')
                if not isinstance(name,str) or not 1<=len(name.strip())<=40 or any(ord(c)<32 for c in name):raise ValueError('Use an account name of 1–40 characters')
                name=name.strip()
                if any(p['name'].casefold()==name.casefold() for p in self.registry['profiles']):raise ValueError('Account name already exists')
                if len(self.registry['profiles'])>=32:raise ValueError('This lab supports up to 32 accounts')
                args={'name':name}
            if action=='switch':self.profile(args.get('account_id'))
            current=self.profile(self.registry['active']) if self.registry['active'] else None
            if current:self.replica.check(current['pvid'])
            self.busy=True;self.job={'id':uuid.uuid4().hex,'action':action,'state':'running','phase':'preparing','startedAt':time.time()}
            try:self.atomic(self.root/'operation.json',json.dumps(self.job).encode())
            except Exception:
                self.busy=False;raise
            threading.Thread(target=self.work,args=(action,args),daemon=True).start()
            return dict(self.job)

    def work(self,action,args):
        previous=None;stopped=False;before_active=None
        try:
            with self.lock:
                before_active=self.registry['active'];current=self.profile(before_active) if before_active else None
                target=self.profile(args['account_id']) if action=='switch' else None
                if action=='create':
                    target={'id':uuid.uuid4().hex,'name':args['name'],'createdAt':time.time()}
                    self.registry['profiles'].append(target);self.save()
            if target and 'archive' not in target:
                account=self.replica.register(target['id'],target['name'])
                with self.lock:
                    if account['pvid'] in self.registry['protected']:raise ValueError('Registration returned a protected account')
                    target['pvid']=account['pvid'];self.store_archive(target,new_archive(account))
            raw=self.read_archive(target) if target else None
            if current:self.replica.check(current['pvid'])
            self.device.stop();stopped=True
            if current:
                previous=self.device.capture()
                with self.lock:self.store_archive(current,previous)
                if target and target['id']==current['id']:raw=previous
            elif self.device.identity() is not None:
                raise ValueError('An unmanaged client identity is active; existing data retained')
            self.atomic(self.root/'transition.json',json.dumps({'previous':before_active}).encode())
            with self.lock:self.job['phase']='reloading'
            if raw is None:self.device.clear()
            else:
                self.device.restore(raw)
                actual=self.device.identity()
                if not actual or actual['pvid']!=target['pvid']:raise ValueError('Restored client identity did not match selected account')
            with self.lock:
                self.registry['active']=target['id'] if target else None;self.save()
            (self.root/'transition.json').unlink()
            launched=self.allow_launch()
            if launched:self.device.launch()
            with self.lock:self.job.update(state='completed',phase='game-reloaded' if launched else 'selected-input-stopped',
                activeAccountId=self.registry['active'],completedAt=time.time())
        except Exception as error:
            rollback_error=None
            if stopped and previous is not None:
                try:
                    self.device.restore(previous)
                    with self.lock:self.registry['active']=before_active;self.save()
                    if self.allow_launch():self.device.launch()
                except Exception:rollback_error='Client rollback failed; saved profile is retained for recovery'
            elif stopped and (self.root/'transition.json').exists():
                try:
                    self.device.clear()
                    with self.lock:self.registry['active']=before_active;self.save()
                    if self.allow_launch():self.device.launch()
                except Exception:rollback_error='Client rollback failed; saved profiles retained'
            elif stopped and self.allow_launch():
                try:self.device.launch()
                except Exception:pass
            if rollback_error is None:(self.root/'transition.json').unlink(missing_ok=True)
            with self.lock:self.job.update(state='failed',phase='failed',error=rollback_error or str(error)[:240],completedAt=time.time())
        finally:
            with self.lock:
                self.busy=False
                self.atomic(self.root/'operation.json',json.dumps(self.job).encode())
