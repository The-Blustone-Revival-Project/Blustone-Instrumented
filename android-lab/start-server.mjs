// Lab-only launch adaptation. Read the installed Server game data.
import {existsSync, readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
import {preflight} from '/app/scripts/resources/verify.mjs';
import {spawn} from 'node:child_process';
const gameData=JSON.parse(readFileSync('/app/config/game-data.json','utf8'));
const spacing = Number(process.env.LAB_RESPONSE_SPACING_MS ?? 40);
if (!Number.isInteger(spacing) || spacing < 0 || spacing > 1000)
  throw Error('LAB_RESPONSE_SPACING_MS must be an integer from 0 to 1000');
const chestTicket = process.env.LAB_CHEST_TICKET_DISPLAY === '1';
const sylvesterTrace = process.env.LAB_SYLVESTER_TRACE_DISPLAY === '1';
if (chestTicket || sylvesterTrace) {
  if (process.env.LAB_DEV_SHORTCUTS !== '1')
    throw Error('Item artwork previews require the development lab');

  const previews = [
    ...(chestTicket ? [{ name: 'C914.jet',
      sha256: '8a3aa38bb67efa4ac5baf9c970b6e68ac0ba3d8f85e69710423c8ef86af5fb80' }] : []),
    ...(sylvesterTrace ? [{ name: 'UI_ITEM_CHA.jet',
      sha256: '9164870036cee01fdaacbee2ab1796cd03aff1da37c6f0c299cbb222c93af614' }] : []),
  ];
  for (const {name, sha256} of previews) {
    for (const directory of [gameData.env.BLUSTONE_PACKAGE_DIR, gameData.env.BLUSTONE_RESOURCE_ASSET_DIR]) {
      const file = resolve('/app', directory, name);
      if (existsSync(file) && createHash('sha256').update(readFileSync(file)).digest('hex') !== sha256)
        throw Error(`Item artwork preview has unexpected ${name} bytes: ${file}`);
    }
  }
  if (chestTicket) process.env.BLUSTONE_LAB_CHEST_TICKET_DISPLAY = '1';
  if (sylvesterTrace) process.env.BLUSTONE_LAB_SYLVESTER_TRACE_DISPLAY = '1';
}
preflight('/app',gameData);
Object.assign(process.env,gameData.env,{
  BLUSTONE_BIND_HOST:'0.0.0.0',BLUSTONE_PORT:'8080',
  BLUSTONE_BASE_URL:'http://10.0.2.2:8080',BLUSTONE_STATE_FILE:'/app/var/state.json',
  BLUSTONE_RESOURCE_SNAPSHOT:'1',BLUSTONE_DIAGNOSTIC_RESPONSE_SPACING_MS:String(spacing)
});
if(process.env.LAB_DEV_SHORTCUTS==='1') Object.assign(process.env,{
  BLUSTONE_SKIP_ALL_TUTORIALS:'1',BLUSTONE_SKIP_MISSION_TUTORIAL:'1',
  BLUSTONE_LABEL_FIXTURE_STAGES:'1'
});
if(process.env.LAB_EPISODE_MANDA_DISPLAY==='1') {
  if(process.env.LAB_DEV_SHORTCUTS!=='1')throw Error('Episode Manda display requires a development lab');
  process.env.BLUSTONE_LAB_EPISODE_MANDA_DISPLAY='1';
}
if (process.env.LAB_ARENA_WEEKLY_PREVIEW === '1') {
  if (process.env.LAB_DEV_SHORTCUTS !== '1') throw Error('Arena weekly preview requires a development lab');
  process.env.BLUSTONE_LAB_ARENA_WEEKLY_PREVIEW = '1';
}
if (process.env.LAB_ARENA_PREVIOUS_STANDINGS_JSON !== undefined) {
  if (process.env.LAB_DEV_SHORTCUTS !== '1') throw Error('Previous Arena standings require a development lab');
  process.env.BLUSTONE_LAB_ARENA_PREVIOUS_STANDINGS_JSON = process.env.LAB_ARENA_PREVIOUS_STANDINGS_JSON;
}
if (process.env.LAB_EPISODE_SHOP_CURRENCY_DISPLAY === '1') {
  if (process.env.LAB_DEV_SHORTCUTS !== '1') throw Error('Episode shop currency display requires a development lab');
  process.env.BLUSTONE_LAB_EPISODE_SHOP_CURRENCY_DISPLAY = '1';
}
if (process.env.LAB_EPISODE_COUPON_DISPLAY === '1') {
  if (process.env.LAB_DEV_SHORTCUTS !== '1') throw Error('Episode coupon display requires a development lab');
  process.env.BLUSTONE_LAB_EPISODE_COUPON_DISPLAY = '1';
}
const selectionOwner = process.env.LAB_SELECTION_PVID;
if (process.env.LAB_SELECTION_REDEEM === '1' && selectionOwner === undefined)
  throw Error('Selection redemption requires an isolated lab roster owner');
if (selectionOwner !== undefined) {
  if (process.env.LAB_EPISODE_COUPON_DISPLAY !== '1' || !/^[1-9][0-9]*$/.test(selectionOwner))
    throw Error('Selection roster requires coupon display and one development guest PVID');
  const saved = JSON.parse(readFileSync('/app/var/state.json', 'utf8'));
  if (!saved.accounts.some(account => String(account.pvid) === selectionOwner && account.isGuest === true) ||
      !saved.gameStates.some(([pvid]) => String(pvid) === selectionOwner))
    throw Error('Selection roster requires an existing lab guest with a game record');
  process.env.BLUSTONE_LAB_SELECTION_PVID = selectionOwner;
  if (process.env.LAB_SELECTION_REDEEM === '1') process.env.BLUSTONE_LAB_SELECTION_REDEEM = '1';
}
const dispatchOwner=process.env.LAB_TIMED_DISPATCH_PVID;
if(dispatchOwner!==undefined) {
  if(process.env.LAB_DEV_SHORTCUTS!=='1'||!/^[1-9][0-9]*$/.test(dispatchOwner))
    throw Error('Timed Dispatch requires a development lab and one guest PVID');
  const saved=JSON.parse(readFileSync('/app/var/state.json','utf8'));
  if(!saved.accounts.some(account=>String(account.pvid)===dispatchOwner&&account.isGuest===true)||
     !saved.gameStates.some(([pvid])=>String(pvid)===dispatchOwner))
    throw Error('Timed Dispatch requires an existing lab guest with a game record');
  Object.assign(process.env,{
    BLUSTONE_DISPATCH_MODE:'local-timed',
    BLUSTONE_DISPATCH_POLICY_JSON:JSON.stringify({
      max_runs:2, gold_per_run:7, user_exp_per_run:11, card_exp_per_run:13,
      skip_price:1, entrust_second_per_cost:60,
      passes:{[dispatchOwner]:{end_datetime:'1970-01-01 00:00:00',end_datetime_utc:0}}
    })
  });
}
const fishingOwner=process.env.LAB_FISHING_TUTORIAL_PVID;
const fishingCasts=process.env.LAB_FISHING_CASTS;
if(fishingCasts!==undefined&&(!['1','keep'].includes(fishingCasts)||fishingOwner===undefined))
  throw Error('Ordinary fishing requires LAB_FISHING_CASTS=1 or keep, and the development Fishing tutorial owner');
if(fishingOwner!==undefined) {
  const saved=JSON.parse(readFileSync('/app/var/state.json','utf8'));
  if(process.env.LAB_DEV_SHORTCUTS!=='1'||!/^[1-9][0-9]*$/.test(fishingOwner)||
     !saved.accounts.some(account=>String(account.pvid)===fishingOwner&&account.isGuest===true)||
     !saved.gameStates.some(([pvid])=>String(pvid)===fishingOwner))
    throw Error('Fishing tutorial requires an existing development lab guest');
  const policy=name=>readFileSync('/app/config/policies/fishing-practice-'+name+'.json','utf8');
  Object.assign(process.env,{
    BLUSTONE_BAIT_SHOP_MODE:'archive-2018-projection',
    BLUSTONE_BAIT_SHOP_DAILY_LIMIT:'3',
    BLUSTONE_FISHING_ITEMS_JSON:policy('items'),
    BLUSTONE_FISHING_CATALOGUE_JSON:policy('catalogue'),
    BLUSTONE_FISHING_TUTORIAL_MODE:'local-first-catch',
    BLUSTONE_FISHING_TUTORIAL_POLICY_JSON:policy('tutorial'),
    BLUSTONE_LAB_FISHING_TUTORIAL_PVID:fishingOwner
  });
  if(fishingCasts!==undefined) Object.assign(process.env,{
    BLUSTONE_FISHING_CAST_MODE:'local-configured',
    BLUSTONE_FISHING_CAST_POLICY_JSON:fishingCasts==='keep'
      ?JSON.stringify({...JSON.parse(policy('casts')),on_win:'keep'}):policy('casts'),
    BLUSTONE_LAB_FISHING_CAST_PVID:fishingOwner
  });
  if(fishingCasts==='keep') Object.assign(process.env,{
    BLUSTONE_FISHING_SALE_MODE:'local-bound',
    BLUSTONE_FISHING_SALE_BINDINGS_JSON:'{}'
  });
}
console.log(`Isolated Android lab: ${gameData.expectedPackages} packages; callback spacing ${spacing}ms; development shortcuts ${process.env.LAB_DEV_SHORTCUTS==='1'}`);
const child=spawn(process.execPath,['/app/dist/src/server.js'],{cwd:'/app',env:process.env,stdio:'inherit'});
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,()=>child.kill(signal));
child.once('error',error=>{console.error(error);process.exitCode=1});
child.once('exit',code=>{process.exitCode=code??1});
