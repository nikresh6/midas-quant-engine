import test from "node:test";
import assert from "node:assert/strict";
import {portfolios,signals,signalStatus,decisionFor,chartData,seriesSegments,auditPath,safeSourceURL,percent,money} from "../lib/fund-workspace.mjs";
test("missing values are not fictional capital or zero returns",()=>{
 assert.equal(money(undefined),"Unavailable");assert.equal(percent(null),"Unavailable");
 assert.equal(portfolios(null,"quant")[0].ledger,undefined);
 assert.equal(portfolios({}, "alternative").length,1);
});
test("only recorded backend registry defines available shadows",()=>{
 const s={research_registry:{"a":{family:"alternative",kind:"challenger"},"b":{family:"quant",kind:"challenger"}},shadow_portfolios:{a:{equity:10000}}};
 assert.deepEqual(portfolios(s,"alternative").map(x=>x.id),["alternative-primary","a"]);
});
test("signals deduplicate discovery, assessed and journal versions",()=>{
 const s={discovery_events:[{id:"x",symbol:"X"}],events:[{id:"x",assessment:{score:60}}],signal_registry:{alternative:{signals:[{signal_id:"x",source_assessment:{opportunity_score:80,qualified:true,status:"candidate"},decisions:{"alternative-primary":"score_or_evidence_gate"}}]}}};
 const r=signals(s,"alternative");assert.equal(r.length,1);assert.equal(signalStatus(r[0]),"candidate");
 assert.equal(decisionFor(r[0],"alternative-primary"),"score_or_evidence_gate");assert.equal(signalStatus({research_only:true}),"research_only");
});
test("common baseline and incomplete mark gaps are retained",()=>{
 const f={history:[{session:"1",equity:10000,complete:true},{session:"2",equity:9000,complete:false},{session:"3",equity:10500,complete:true},{session:"4",equity:10600,complete:true,gap_before:true}]};
 const b={history:[{session:"1",equity:20000,complete:true},{session:"2",equity:20000,complete:true},{session:"3",equity:21000,complete:true},{session:"4",equity:22000,complete:true}]};
 const rows=chartData(f,b);assert.equal(rows[0].fund,100);assert.equal(rows[2].benchmark,105);assert.equal(rows[1].fund,null);
 assert.equal(seriesSegments(rows,"fund").length,3);
 assert.deepEqual(chartData(null,b),[]);
});
test("audit paths and external provenance links are allowlisted",()=>{
 assert.equal(auditPath("ensemble","SPY"),"/v1/research/etf-ensemble/SPY");
 assert.equal(auditPath("ensemble","../../overview"),null);
 assert.equal(auditPath("forward","quant","2026-02-31"),null);
 assert.equal(auditPath("forward","quant","2026-12-08"),"/v1/research/forward-evidence/quant/2026-12-08");
 assert.equal(safeSourceURL("https://www.sec.gov.evil.example/Archives/x"),null);
 assert.equal(safeSourceURL("javascript:alert(1)"),null);
 assert.equal(safeSourceURL("https://www.sec.gov/Archives/x"),"https://www.sec.gov/Archives/x");
});

test("unscored invalid numeric evidence and unavailable ETF signals remain unscored",()=>{
 assert.equal(signalStatus({assessment:{score:NaN,decision:"buy"}}),"unscored");
 assert.equal(signalStatus({strategy_id:"etf-ensemble-risk-v1",decision:"no_verified_forward_decision"}),"unscored");
 assert.equal(decisionFor({source:"matching",decision:"evaluation_blocked"},"etf-primary"),"evaluation_blocked");
});
