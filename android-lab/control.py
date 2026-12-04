"""Agent-friendly local CLI. All commands use the isolated lab MCP bridge."""
import argparse
import json
from pathlib import Path
import time
from urllib.request import urlopen
from mcp_stdio import forward, BASE


def call(name, arguments=None):
    reply=forward({'jsonrpc':'2.0','id':1,'method':'tools/call',
                   'params':{'name':name,'arguments':arguments or {}}})
    if 'error' in reply:raise RuntimeError(reply['error']['message'])
    result=reply['result']
    if result.get('isError'):raise RuntimeError(result['content'][0]['text'])
    return json.loads(result['content'][0]['text'])


def sequence(steps, wait=False):
    job=call('android_sequence',{'steps':steps})
    if not wait:return job
    while job['state']=='running':
        time.sleep(.1)
        job=call('android_sequence_status',{'id':job['id']})
    return job


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('status');sub.add_parser('cancel')
    status=sub.add_parser('sequence-status');status.add_argument('id',nargs='?')
    run=sub.add_parser('sequence');run.add_argument('file',type=Path);run.add_argument('--wait',action='store_true')
    tap=sub.add_parser('tap');tap.add_argument('x',type=int);tap.add_argument('y',type=int)
    key=sub.add_parser('key');key.add_argument('key',choices=['back','home','overview'])
    sub.add_parser('launch');sub.add_parser('stop-input');sub.add_parser('enable-input')
    sub.add_parser('accounts')
    create=sub.add_parser('account-create');create.add_argument('name')
    switch=sub.add_parser('account-switch');switch.add_argument('account_id')
    logout=sub.add_parser('account-logout')
    for account_command in (create,switch,logout):account_command.add_argument('--wait',action='store_true')
    shot=sub.add_parser('screenshot');shot.add_argument('path',type=Path)
    args=parser.parse_args()
    if args.command=='status':result=call('android_status')
    elif args.command=='accounts':result=call('android_accounts')
    elif args.command=='account-create':result=call('android_account_create',{'name':args.name})
    elif args.command=='account-switch':result=call('android_account_switch',{'account_id':args.account_id})
    elif args.command=='account-logout':result=call('android_account_logout')
    elif args.command=='cancel':result=call('android_cancel_sequence')
    elif args.command=='sequence-status':result=call('android_sequence_status',{'id':args.id} if args.id else {})
    elif args.command=='sequence':result=sequence(json.loads(args.file.read_text(encoding='utf-8')),args.wait)
    elif args.command=='screenshot':
        allowed=(Path(__file__).resolve().parent.parent/'local').resolve()
        target=args.path.resolve()
        if not target.is_relative_to(allowed):raise ValueError('Save captures under this checkout local/ directory')
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(urlopen(BASE+'/frame.png?fresh=1',timeout=6).read())
        result={'path':str(target)}
    else:
        action={'tap':'tap','key':'key','launch':'launch','stop-input':'pause','enable-input':'resume'}[args.command]
        values={'action':action}
        if action=='tap':values.update(x=args.x,y=args.y)
        if action=='key':values['key']=args.key
        result=call('android_input',values)
    if args.command in ('account-create','account-switch','account-logout') and args.wait:
        deadline=time.monotonic()+120
        job_id=result['id']
        while result.get('state')=='running':
            if time.monotonic()>deadline:raise TimeoutError('Account operation still running; inspect accounts')
            time.sleep(.2)
            snapshot=call('android_accounts');result=snapshot['operation']
            if not result or result['id']!=job_id:raise RuntimeError('Account operation changed; inspect accounts')
        if result['state']=='failed':raise RuntimeError(result.get('error','Account operation failed'))
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
