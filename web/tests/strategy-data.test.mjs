import test from 'node:test';
import assert from 'node:assert/strict';
import {strategyRows,rankedStrategies} from '../lib/strategy-data.mjs';
test('old backend exposes every saved trial without sharing OOS results',()=>{
 const data={experiments:[{symbol:'SPY',period:'daily',asof:'2026-10-16',selected:'SPY:trend:10:60',trials:[{family:'trend',fast:10,slow:60,score:1},{family:'trend',fast:20,slow:80,score:2}]}],research:[{strategy_key:'SPY:trend:10:60',period:'daily',asof:'2026-10-16',out_of_sample:{total_return:.1}}]};
 const rows=strategyRows(data);
 assert.equal(rows.length,2);
 assert.equal(rows[1].evaluations.daily.out_of_sample,undefined);
 assert.equal(rankedStrategies(rows,'daily')[0].fast,20);
 assert.equal(rankedStrategies(rows,'daily','holdout')[0].fast,10);
 assert.equal(rankedStrategies(rows,'hourly')[0].key,'SPY:trend:10:60');
});
test('pending observations and unavailable results are never fabricated',()=>{
 const rows=strategyRows({shadow_leaders:[{key:'SPY:trend:10:60',observations:0,return:null}]});
 assert.equal(rows[0].forward.return,null);
 assert.deepEqual(rows[0].evaluations,{});
 assert.deepEqual(strategyRows(null),[]);
});
test('newer training comparison cannot inherit an older holdout report',()=>{
 const rows=strategyRows({experiments:[{symbol:'SPY',period:'daily',asof:'2026-10-19',selected:'SPY:trend:10:60',trials:[{family:'trend',fast:10,slow:60,score:1}]}],research:[{strategy_key:'SPY:trend:10:60',period:'daily',asof:'2026-10-16',out_of_sample:{total_return:.1}}]});
 assert.equal(rows[0].evaluations.daily.out_of_sample,undefined);
});
