import copy,json,tempfile,time,unittest,subprocess,io,tarfile
from unittest.mock import patch
from pathlib import Path
from accounts import Accounts,AndroidProfiles,new_archive,validate_archive,native_archive
class Replica:
    def __init__(self):self.rows=[{'pvid':1},{'pvid':4}];self.block=False
    def snapshot(self):return {'accounts':self.rows,'gameStates':[[4,{'exp':9900,'cleared_stage_ids':[1,2]}]]}
    def check(self,pvid):
        if self.block:raise ValueError('active battle')
    def register(self,profile_id,name):
        row={'pvid':5,'vs_token':'private-token','sns_list':{}};self.rows.append(row);return row
class Device:
    def __init__(self):self.raw=new_archive({'pvid':4,'vs_token':'original-secret','sns_list':{}});self.fail=False
    def identity(self):return validate_archive(self.raw) if self.raw else None
    def stop(self):pass
    def launch(self):pass
    def capture(self):return self.raw
    def restore(self,raw):
        if self.fail:self.fail=False;raise RuntimeError('restore failed')
        self.raw=raw
    def clear(self):self.raw=None
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.device=Device();self.replica=Replica();self.manager=Accounts(self.temp.name,self.replica,self.device)
    def run_job(self,action,args={}):
        self.manager.start(action,args)
        deadline=time.monotonic()+3
        while self.manager.busy and time.monotonic()<deadline:time.sleep(.01)
        self.assertFalse(self.manager.busy);return self.manager.job
    def test_independent_create_switch_logout(self):
        original=self.manager.public()['activeAccountId']
        self.assertEqual(self.run_job('create',{'name':'Fresh'})['state'],'completed')
        fresh=self.manager.public()['activeAccountId'];self.assertEqual(self.device.identity()['pvid'],5)
        self.run_job('switch',{'account_id':original});self.assertEqual(self.device.identity()['pvid'],4)
        self.run_job('logout');self.assertIsNone(self.device.identity())
        self.run_job('switch',{'account_id':fresh});self.assertEqual(self.device.identity()['pvid'],5)
        self.assertNotIn('token',json.dumps(self.manager.public()))
        self.assertEqual(self.manager.registry['protected'],[1])
    def test_rollback_and_battle_guard(self):
        original=self.manager.public()['activeAccountId'];self.device.fail=True
        self.assertEqual(self.run_job('create',{'name':'Fresh'})['state'],'failed')
        self.assertEqual(self.device.identity()['pvid'],4);self.assertEqual(self.manager.registry['active'],original)
        self.replica.block=True
        with self.assertRaises(ValueError):self.manager.start('logout',{})
    def test_crash_recovery(self):
        original=self.manager.public()['activeAccountId'];self.manager.store_archive(self.manager.profile(original),self.device.raw)
        self.manager.atomic(Path(self.temp.name)/'transition.json',json.dumps({'previous':original}).encode())
        self.device.clear();restarted=Accounts(self.temp.name,self.replica,self.device)
        self.assertEqual(restarted.public()['activeAccountId'],original);self.assertEqual(self.device.identity()['pvid'],4)
    def test_native_login_file_shape_and_signed_out_adb(self):
        account=validate_archive(new_archive({'pvid':9,'vs_token':'secret','sns_list':{'0':''}}))
        self.assertEqual(account['sns_list'],{'0':{'id':''}})
        device=AndroidProfiles()
        for raw in [b'cat: files/cloud/v2pv.acct: No such file or directory',b'',b'{"V2":{"using":{}}}']:
            with patch.object(device,'adb',return_value=subprocess.CompletedProcess([],0,raw,b'')):
                self.assertIsNone(device.identity())

    def test_archive_escape_and_links_refused(self):
        for name,kind in [('files/cloud/../../escape',tarfile.REGTYPE),('files/cloud/link',tarfile.SYMTYPE)]:
            out=io.BytesIO()
            with tarfile.open(fileobj=out,mode='w') as target:
                with tarfile.open(fileobj=io.BytesIO(self.device.raw)) as source:
                    for item in source:target.addfile(item,source.extractfile(item) if item.isfile() else None)
                item=tarfile.TarInfo(name);item.type=kind;item.linkname='/outside';target.addfile(item)
            with self.assertRaises(ValueError):validate_archive(out.getvalue())

    def test_signed_out_failed_restore_rolls_back(self):
        self.device.clear();self.manager.public();self.device.fail=True
        self.assertEqual(self.run_job('create',{'name':'Fresh'})['state'],'failed')
        self.assertIsNone(self.device.identity());self.assertIsNone(self.manager.registry['active'])

    def test_sdk_caches_are_backed_up_but_not_replayed(self):
        out=io.BytesIO()
        with tarfile.open(fileobj=out,mode='w') as target:
            with tarfile.open(fileobj=io.BytesIO(self.device.raw)) as source:
                for item in source:target.addfile(item,source.extractfile(item) if item.isfile() else None)
            item=tarfile.TarInfo('shared_prefs/admob.xml');item.size=5;target.addfile(item,io.BytesIO(b'cache'))
        with tarfile.open(fileobj=io.BytesIO(native_archive(out.getvalue()))) as archive:
            self.assertNotIn('shared_prefs/admob.xml',archive.getnames())
            self.assertIn('files/cloud/v2pv.acct',archive.getnames())

    def test_native_startup_retry(self):
        device=AndroidProfiles();starts=[];polls=iter([False,False]+[True]*15)
        def adb(*args,**kwargs):
            if args[:3]==('shell','am','start'):starts.append(args);return subprocess.CompletedProcess([],0,b'',b'')
            running=next(polls);return subprocess.CompletedProcess([],0 if running else 1,b'123' if running else b'',b'')
        with patch.object(device,'adb',side_effect=adb),patch('accounts.time.sleep'):
            device.launch()
        self.assertEqual(len(starts),2)

    def test_integrity(self):
        self.manager.public();p=self.manager.profile(self.manager.registry['active']);self.manager.store_archive(p,self.device.raw)
        (Path(self.temp.name)/p['archive']).write_bytes(b'bad')
        with self.assertRaises(ValueError):self.manager.read_archive(p)
if __name__=='__main__':unittest.main()
