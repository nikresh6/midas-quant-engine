import test from 'node:test';
import assert from 'node:assert/strict';
import {strategyRows,rankedStrategies} from '../lib/strategy-data.mjs';
test('history coverage belongs to its saved evaluation and never fills missing history',()=>{
 const coverage={first_bar:'2016-01-04',last_bar:'2026-10-22',bars:2717,feed:'sip'};
 const rows=strategyRows({experiments:[{symbol:'SPY',period:'daily',asof:'2026-10-22',data_coverage:coverage,selected:'SPY:trend:10:60',trials:[{family:'trend',fast:10,slow:60}]}]});
 assert.deepEqual(rows[0].evaluations.daily.data_coverage,coverage);
 assert.equal(rows[0].evaluations.hourly,undefined);
 assert.equal(strategyRows({experiments:[{symbol:'SPY',period:'daily',asof:'2026-10-21',trials:[{family:'trend',fast:10,slow:60}]}]})[0].evaluations.daily.data_coverage,undefined);
});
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
test('public health never forwards job payloads or private strategy details',async()=>{
 const {jobHealth}=await import('../lib/job-health.mjs');
 const result=jobHealth([{key:'research:daily:20261016',status:'completed',started_at:'2026-10-16 21:00:00',result:{account:{cash:100000},error:'private',strategy_key:'private'}}]);
 assert.deepEqual(result,{recorded:true,last_completed_at:'2026-10-16 21:00:00',latest_periods:{daily:{status:'completed',started_at:'2026-10-16 21:00:00'}}});
 assert.equal(JSON.stringify(result).includes('private'),false);
});
