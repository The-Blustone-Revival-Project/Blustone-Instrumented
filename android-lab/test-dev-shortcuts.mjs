import assert from 'node:assert/strict';
import {applyShortcut} from './dev-shortcuts.mjs';
const game=()=>({active_battle:null,gold:20,exp:0,gacha_free_qty:1,starter_cards:[{exp:0,lock:1}],recruited_cards:[],
  cleared_stage_ids:[],stage_achievements:{},stage_stars:{},episode_progress:{read_ids:[],cleared_ids:[],reward_ids:[]},items:[{ref_id:'keep',qty:7}]});
const source={version:14,accounts:[{pvid:1},{pvid:2}],gameStates:[[1,game()],[2,game()]],transportKeys:[['keep','secret']]};
const original=structuredClone(source);
const {state,pvid}=applyShortcut(source,'all',{stageIds:['n_01_01'],episodeIds:['E01','E01_S01']});
assert.equal(pvid,2);assert.deepEqual(source,original);assert.deepEqual(state.gameStates[0],source.gameStates[0]);
const changed=state.gameStates[1][1];assert.equal(changed.gold,1000000);assert.equal(changed.exp,9900);
assert.equal(changed.starter_cards[0].exp,2900);assert.equal(changed.starter_cards[0].lock,1);
assert.deepEqual(changed.stage_achievements.n_01_01,[0,1,2]);assert.deepEqual(changed.episode_progress.reward_ids,[]);
assert.deepEqual(changed.items,source.gameStates[1][1].items);assert.deepEqual(state.transportKeys,source.transportKeys);
const wallet=applyShortcut(source,'wallet',{pvid:'1'}).state;
assert.equal(wallet.gameStates[0][1].gold,1000000);assert.equal(wallet.gameStates[0][1].exp,0);
assert.deepEqual(wallet.gameStates[1],source.gameStates[1]);
const busy=structuredClone(source);busy.gameStates[1][1].active_battle={state:'active'};
assert.throws(()=>applyShortcut(busy,'wallet'),/active battle/);
assert.throws(()=>applyShortcut(source,'unlock'),/Reference catalog/);
assert.throws(()=>applyShortcut(source,'wallet',{pvid:99}),/Log into/);
assert.throws(()=>applyShortcut(source,'fake'),/Unknown/);
const dated=structuredClone(source);dated.accounts[0].lastLoginAt=100;dated.accounts[1].lastLoginAt=200;
dated.accounts.push({pvid:3,lastLoginAt:0});dated.gameStates.push([3,game()]);
assert.equal(applyShortcut(dated,'wallet').pvid,2,'Zero login times must not be parsed as calendar dates');
console.log('Development presets: peer/source isolation, native stage flags, rank-preserving level boost, unchanged rewards/items/auth, active-battle and invalid-input refusals passed');

const selection = structuredClone(source);
selection.accounts[1].isGuest = true;
selection.gameStates[1][1].items = [{ inst_id: 8, ref_id: 'keep', qty: 7, lock: 0 }];
selection.gameStates[1][1].next_item_inst_id = 9;
const options = { pvid: '2', recoveredPvids: [1] };
const seeded = applyShortcut(selection, 'selection-coupons', options).state;
assert.deepEqual(seeded.gameStates[1][1], {
  ...selection.gameStates[1][1],
  items: [
    ...selection.gameStates[1][1].items,
    { inst_id: 9, ref_id: 'GC9', qty: 1, lock: 0 },
    { inst_id: 10, ref_id: 'GC12', qty: 1, lock: 0 },
  ],
  next_item_inst_id: 11,
});
assert.deepEqual(seeded.gameStates[0], selection.gameStates[0]);
assert.deepEqual(seeded.accounts, selection.accounts);
assert.deepEqual(applyShortcut(seeded, 'selection-coupons', options).state, seeded);
assert.throws(() => applyShortcut(selection, 'selection-coupons', { recoveredPvids: [1] }), /explicit isolated guest/);
assert.throws(() => applyShortcut(selection, 'selection-coupons', { pvid: '2', recoveredPvids: [2] }), /explicit isolated guest/);
assert.throws(() => applyShortcut(selection, 'selection-coupons', { pvid: '1', recoveredPvids: [] }), /explicit isolated guest/);
selection.gameStates[1][1].next_item_inst_id = 8;
assert.throws(() => applyShortcut(selection, 'selection-coupons', options), /item allocator/);
console.log('Selection coupon fixture: isolated explicit guest, recovered-account refusal, exact item allocation and idempotent replay passed');

const gateOptions = {pvid: '2', recoveredPvids: [1], episodeGate: 'E06_S04',
  episodeIds: ['E01', 'E01_S01', 'E06', 'E06_S03', 'E06_S04', 'E06_S05']};
const gateState = applyShortcut(selection, 'episode-gate', gateOptions).state;
assert.deepEqual(gateState.gameStates[1][1], {...selection.gameStates[1][1],
  episode_progress: {read_ids: gateOptions.episodeIds.slice(0, 4),
    cleared_ids: gateOptions.episodeIds.slice(0, 4), reward_ids: []}});
assert.deepEqual(gateState.gameStates[0], selection.gameStates[0]);
assert.throws(() => applyShortcut(selection, 'episode-gate', {...gateOptions, recoveredPvids: [2]}), /isolated guest/);
assert.throws(() => applyShortcut(selection, 'episode-gate', {...gateOptions, episodeGate: 'E07_S04'}), /published/);

const withPrerequisite = applyShortcut(selection, 'episode-gate', {...gateOptions,
  stageIds: ['n_02_02', 'n_02_03', 'n_02_04'], campaignThrough: 'n_02_03'}).state;
assert.deepEqual(withPrerequisite.gameStates[1][1].cleared_stage_ids, ['n_02_02', 'n_02_03']);
assert.deepEqual(withPrerequisite.gameStates[1][1].episode_progress, gateState.gameStates[1][1].episode_progress);

const rankSource = structuredClone(selection);
const rankGame = rankSource.gameStates[1][1];
rankGame.starter_cards = [{ ref_id: '001', rank: 1, exp: 0, lock: 1 }];
rankGame.recruited_cards = [
  { ref_id: '004', rank: 2, exp: 3000, lock: 1 },
  { ref_id: '006', rank: 5, awk_step: 1, exp: 100, lock: 1 },
];
rankGame.card_book = [{ ref_id: '001', rank: 2 }, { ref_id: '006', rank: 5 }];
const rankFixture = applyShortcut(rankSource, 'team-rank-five', options).state;
assert.deepEqual(rankFixture.gameStates[1][1], {
  ...rankGame,
  starter_cards: [{ ...rankGame.starter_cards[0], rank: 5, exp: 2900 }],
  recruited_cards: [{ ...rankGame.recruited_cards[0], rank: 5 }, rankGame.recruited_cards[1]],
  card_book: [{ ref_id: '001', rank: 5 }, { ref_id: '006', rank: 5 }, { ref_id: '004', rank: 5 }],
});
assert.deepEqual(rankFixture.gameStates[0], rankSource.gameStates[0]);
assert.deepEqual(rankFixture.accounts, rankSource.accounts);
assert.deepEqual(applyShortcut(rankFixture, 'team-rank-five', options).state, rankFixture);
assert.throws(() => applyShortcut(rankSource, 'team-rank-five', { ...options, recoveredPvids: [2] }), /isolated guest/);
rankGame.search = { active: {} };
assert.throws(() => applyShortcut(rankSource, 'team-rank-five', options), /active combat/);

delete rankGame.search;
rankGame.next_card_inst_id = 12;
const replayOptions = {...options, createReplayHunter: (inst_id, ref_id) => ({inst_id, ref_id, rank: 5, exp: 0})};
const replay = applyShortcut(rankSource, 'genovia-replay', replayOptions).state;
assert.deepEqual(replay.gameStates[1][1], {
  ...rankGame,
  next_card_inst_id: 14,
  card_book: [...rankGame.card_book, {ref_id: '039', rank: 5}, {ref_id: '010', rank: 5}],
  recruited_cards: [...rankGame.recruited_cards, {inst_id: 12, ref_id: '039', rank: 5, exp: 2900},
    {inst_id: 13, ref_id: '010', rank: 5, exp: 2900}],
});
assert.deepEqual(replay.gameStates[0], rankSource.gameStates[0]);
assert.deepEqual(applyShortcut(replay, 'genovia-replay', replayOptions).state, replay);
assert.throws(() => applyShortcut(rankSource, 'genovia-replay', {...replayOptions, recoveredPvids: [2]}), /isolated guest/);
