// Explicit lab-only authored development state. This is never earned progress.
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

export function applyShortcut(source, preset, {pvid, stageIds=[], episodeIds=[], episodeGate, campaignThrough, recoveredPvids, createReplayHunter}={}) {
  if(!['all','unlock','wallet','team','selection-coupons','episode-gate','team-rank-five','genovia-replay'].includes(preset)) throw Error('Unknown development preset');
  const state=structuredClone(source);
  if(!Array.isArray(state.accounts)||!Array.isArray(state.gameStates)) throw Error('Unsupported save shape');
  const candidates=state.accounts.filter(a=>state.gameStates.some(([id])=>String(id)===String(a.pvid)));
  const login=a=>{
    const raw=a.lastLoginAt;
    const numeric=typeof raw==='number'?raw:(typeof raw==='string'&&raw.trim()?Number(raw):NaN);
    return Number.isFinite(numeric)?numeric*(numeric<1e12?1000:1):(Date.parse(raw)||0);
  };
  const account=pvid===undefined?candidates.reduce((a,b)=>!a||login(b)>=login(a)?b:a,null):candidates.find(a=>String(a.pvid)===String(pvid));
  if(!account) throw Error('Log into the lab game first, or select an existing lab pvid');
  const game=state.gameStates.find(([id])=>String(id)===String(account.pvid))[1];
  if(game.active_battle?.state==='active') throw Error('Finish the active battle before applying shortcuts');
  if (preset === 'episode-gate') {
    if (!pvid || account.isGuest !== true || !Array.isArray(recoveredPvids) ||
        recoveredPvids.some(id => String(id) === String(account.pvid)))
      throw Error('Episode gate requires an explicit isolated guest PVID');
    if (game.arena?.active || game.search?.active)
      throw Error('Finish active combat before applying the Episode gate');
    const gate = episodeIds.indexOf(episodeGate);
    if (gate < 1 || !/^E[0-9]{2}_S[0-9]{2}$/.test(episodeGate))
      throw Error('Choose a published main Episode story gate');
    const progress = game.episode_progress;
    const later = new Set(episodeIds.slice(gate));
    if (progress.read_ids.some(id => later.has(id)) || progress.cleared_ids.some(id => later.has(id)))
      throw Error('The guest already has progress at or beyond the selected gate');
    if (campaignThrough !== undefined) {
      const stage = stageIds.indexOf(campaignThrough);
      if (stage < 0) throw Error('Choose a published Expedition prerequisite');
      for (const id of stageIds.slice(0, stage + 1)) {
        if (!game.cleared_stage_ids.includes(id)) game.cleared_stage_ids.push(id);
        game.stage_achievements[id] = [0, 1, 2];
        game.stage_stars[id] = 3;
      }
    }
    const prerequisites = episodeIds.slice(0, gate);
    progress.read_ids = [...new Set([...progress.read_ids, ...prerequisites])];
    progress.cleared_ids = [...new Set([...progress.cleared_ids, ...prerequisites])];
  }
  if (preset === 'genovia-replay') {
    if (!pvid || account.isGuest !== true || !Array.isArray(recoveredPvids) ||
        recoveredPvids.some(id => String(id) === String(account.pvid)))
      throw Error('Genovia replay requires an explicit isolated guest PVID');
    if (game.arena?.active || game.search?.active)
      throw Error('Finish active combat before preparing the replay roster');
    const cards = [...game.starter_cards, ...game.recruited_cards];
    for (const refId of ['039', '010']) {
      if (cards.some(card => card.ref_id === refId)) continue;
      const id = game.next_card_inst_id;
      if (!Number.isSafeInteger(id) || id < 1 || id >= Number.MAX_SAFE_INTEGER ||
          cards.some(card => Number(card.inst_id) >= id))
        throw Error('Invalid replay Hunter allocator');
      const hunter = createReplayHunter(id, refId);
      if (hunter.ref_id !== refId || hunter.inst_id !== id || hunter.rank !== 5)
        throw Error('Invalid Genovia replay Hunter');
      game.recruited_cards.push({...hunter, exp: 2900});
      game.next_card_inst_id++;
      const book = game.card_book.find(row => row.ref_id === hunter.ref_id);
      if (book) book.rank = Math.max(book.rank, hunter.rank);
      else game.card_book.push({ref_id: hunter.ref_id, rank: hunter.rank});
    }
  }
  if (preset === 'team-rank-five') {
    if (!pvid || account.isGuest !== true || !Array.isArray(recoveredPvids) ||
        recoveredPvids.some(id => String(id) === String(account.pvid)))
      throw Error('Rank-five team requires an explicit isolated guest PVID');
    if (game.arena?.active || game.search?.active)
      throw Error('Finish active combat before boosting ranks');
    const refs = new Set();
    for (const card of [...game.starter_cards, ...game.recruited_cards]) {
      if (card.rank > 5 || card.awk_step > 0) continue;
      card.rank = 5;
      card.exp = Math.max(card.exp, 2900);
      refs.add(card.ref_id);
    }
    for (const row of game.card_book) {
      if (refs.has(row.ref_id)) {
        row.rank = Math.max(row.rank, 5);
        refs.delete(row.ref_id);
      }
    }
    for (const ref_id of refs) game.card_book.push({ ref_id, rank: 5 });
  }
  if(preset==='selection-coupons') {
    if(pvid===undefined||account.isGuest!==true||!Array.isArray(recoveredPvids)||
       recoveredPvids.some(id=>String(id)===String(account.pvid)))
      throw Error('Selection coupons require an explicit isolated guest PVID');
    for(const ref_id of ['GC9','GC12']) {
      if(game.items.some(row=>row.ref_id===ref_id&&row.qty>0)) continue;
      const inst_id=game.next_item_inst_id;
      if(!Number.isSafeInteger(inst_id)||inst_id<1||inst_id>=Number.MAX_SAFE_INTEGER||
         game.items.some(row=>BigInt(row.inst_id)>=BigInt(inst_id)))
        throw Error('Invalid selection coupon item allocator');
      game.items.push({inst_id,ref_id,qty:1,lock:0});
      game.next_item_inst_id++;
    }
  }
  const enabled=name=>preset==='all'||preset===name;
  if(enabled('wallet')) Object.assign(game,{gold:1000000,gacha_free_qty:100000,ap:10000,bp:10000,
    ap_updated_at:Date.now(),bp_updated_at:Date.now()});
  if(enabled('team')) {
    game.exp=9900;
    for(const card of [...game.starter_cards,...game.recruited_cards]) card.exp=2900;
  }
  if(enabled('unlock')) {
    if(!stageIds.length||!episodeIds.length) throw Error('Reference catalog required for unlock');
    game.cleared_stage_ids=[...new Set([...game.cleared_stage_ids,...stageIds])];
    for(const id of stageIds){game.stage_achievements[id]=[0,1,2];game.stage_stars[id]=3;}
    game.episode_progress.read_ids=[...new Set([...game.episode_progress.read_ids,...episodeIds])];
    game.episode_progress.cleared_ids=[...new Set([...game.episode_progress.cleared_ids,...episodeIds])];
  }
  return {state,pvid:account.pvid};
}

function main() {
  if(process.env.LAB_DEV_SHORTCUTS!=='1'||process.cwd()!=='/app') throw Error('Run only through android-lab/linux.py');
  const profile=JSON.parse(fs.readFileSync('/app/config/game-data.json'));
  Object.assign(process.env,profile.env,{BLUSTONE_TEAM_LEVEL_PROFILE:'local-linear-100'});
  return import('/app/dist/src/bootstrap.js').then(async({publishedStageIds, starterReference, cardInstance})=>{
    const {episodeIds}=await import('/app/dist/src/episode-progress.js');
    const file='/app/var/state.json', dir='/app/var/dev-shortcuts';
    const before=fs.readFileSync(file), source=JSON.parse(before);
    const preset=process.argv[2]??'all';
    let result;
    if(preset==='restore') {
      const name=process.argv[3];
      if(!/^before-[0-9]+-[0-9]+\.json$/.test(name??'')) throw Error('Select a backup filename printed by a shortcut');
      result={state:JSON.parse(fs.readFileSync(path.join(dir,name))),pvid:null};
    } else {
      const recoveredPvids=['selection-coupons','episode-gate','team-rank-five','genovia-replay'].includes(preset)
        ? JSON.parse(fs.readFileSync('/lab-recovered-state.json')).accounts.map(account=>account.pvid)
        : undefined;
      result=applyShortcut(source,preset,{pvid:process.argv[3],stageIds:publishedStageIds(),episodeIds:[...episodeIds],episodeGate:process.argv[4],campaignThrough:process.argv[5],recoveredPvids,
        createReplayHunter(id, refId) {
          if (!starterReference.some(row => row.base.id === refId && row.stat.some(stat => stat.rank === 5 && stat.awk_step === 0)))
            throw Error('The lab profile must publish replay Hunter '+refId+' at ordinary rank five');
          return cardInstance(id, refId, 5);
        }});
    }
    fs.mkdirSync(dir,{recursive:true,mode:0o700});
    const backup=`before-${Date.now()}-${process.pid}.json`;
    fs.writeFileSync(path.join(dir,backup),before,{flag:'wx',mode:0o600});
    const temporary=file+'.dev-'+process.pid;
    const fd=fs.openSync(temporary,'wx',0o600);
    try{fs.writeFileSync(fd,JSON.stringify(result.state));fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
    try {
      const {ServerState}=await import('/app/dist/src/state.js');
      const fishingOptions={};
      if(result.state.fishingCasts?.length||result.state.fishingTutorials?.length) {
        for(const [option,table] of [['fishingItems','items'],['fishingCatalogue','catalogue']]) {
          fishingOptions[option]=JSON.parse(fs.readFileSync('/app/config/policies/fishing-practice-'+table+'.json','utf8'));
        }
      }
      new ServerState('http://10.0.2.2:8080',temporary,fishingOptions);
      fs.renameSync(temporary,file);
    } catch(error) {fs.unlinkSync(temporary);throw error;}
    console.log(JSON.stringify({developmentFixture:true,preset,pvid:result.pvid,backup,
      note:'Lab volume only; no claim of earned progress or recovered balance'}));
  });
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href) await main();
