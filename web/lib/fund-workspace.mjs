// Read-only presentation adapters. Never impute a missing return or score.
export const number=v=>typeof v==="number"&&Number.isFinite(v);
export const money=v=>number(v)?new Intl.NumberFormat("en-US",{style:"currency",currency:"USD",maximumFractionDigits:2}).format(v):"Unavailable";
export const percent=v=>number(v)?(v>0?"+":"")+(v*100).toFixed(2)+"%":"Unavailable";
export const weight=v=>number(v)?(v*100).toFixed(1)+"%":"Unavailable";
export const decimal=v=>number(v)?v.toFixed(2):"Unavailable";
export const human=v=>typeof v==="string"&&v?v.replaceAll("_"," ").replaceAll("-"," "):"Not recorded";
export const LABELS={
 "alternative-primary":"Primary alternative fund","etf-primary":"Primary ETF fund",
 "alternative-65-v1":"Fixed score 65","alternative-55-v1":"Fixed score 55",
 "alternative-contract-v2":"Government contracts","alternative-insider-v2":"Insider conviction",
 "alternative-multi-v2":"Multi-catalyst","alternative-risk-v1":"Risk-managed alternative",
 "etf-trend-20-80-v1":"Trend 20/80","etf-ensemble-majority-v1":"Diversified majority",
 "etf-ensemble-regime-v1":"Regime-aware ensemble","etf-ensemble-risk-v1":"Risk-managed ensemble",
 "alternative-benchmark-v1":"SPY passive control","etf-benchmark-v1":"Five-ETF passive control"
};
export const label=id=>LABELS[id]||human(id);
export const primaryId=f=>f==="quant"?"etf-primary":"alternative-primary";
export const benchmarkId=f=>f==="quant"?"etf-benchmark-v1":"alternative-benchmark-v1";
export function portfolios(state,family){
 const primary=primaryId(family),bench=benchmarkId(family);
 return [{id:primary,kind:"Primary",ledger:state?.[family]} ,
 ...Object.entries(state?.research_registry||{}).filter(([id,p])=>p.family===family&&p.kind==="challenger").map(([id,p])=>({id,kind:"Research challenger",ledger:state?.shadow_portfolios?.[id],policy:p.policy})),
 ...(state?.research_registry?.[bench]||state?.benchmarks?.[bench]?[{id:bench,kind:"Passive control",ledger:state?.benchmarks?.[bench]}]:[])];
}
export function signals(state,family){
 if(family==="quant")return (state?.signal_registry?.quant?.signals||[]).map(e=>({...e,id:e.signal_id}));
 const found=new Map();
 for(const e of [...(state?.discovery_events||[]),...(state?.events||[])])if(e?.id)found.set(e.id,e);
 for(const e of state?.signal_registry?.alternative?.signals||[])if(e.signal_id)found.set(e.signal_id,{...found.get(e.signal_id),...e,id:e.signal_id});
 return [...found.values()];
}
export function signalStatus(e){
 const a=e.source_assessment;
 if(a?.status==="research_only"||e.research_only)return "research_only";
 if(a)return !number(a.opportunity_score)?"unscored":a.qualified?"candidate":a.status==="watch"?"watch":"pass";
 if(number(e.assessment?.score))return e.assessment.decision==="buy"?"candidate":e.assessment.decision==="watch"?"watch":"pass";
 if(e.strategy_id||e.signal_id&&e.source==="matching")return e.decision==="buy_planned"?"candidate":e.decision==="no_verified_forward_decision"?"unscored":"watch";
 return "unscored";
}
export function decisionFor(e,id){
 return e.decisions?.[id]??(e.strategy_id===id||id==="etf-primary"&&e.source==="matching"?e.decision:null);
}
export function safeSourceURL(value){
 try{const u=new URL(value);if(u.protocol!=="https:"||u.username||u.password||u.port)return null;
 const allowed={"www.sec.gov":"/Archives/","data.sec.gov":"/api/xbrl/","www.usaspending.gov":"/award/","disclosures-clerk.house.gov":"/","efdsearch.senate.gov":"/","quantengines.com":"/api-docs","site.financialmodelingprep.com":"/developer/docs"};
 return allowed[u.hostname]&&u.pathname.startsWith(allowed[u.hostname])?u.href:null;
 }catch{return null}
}
export function chartData(fund,benchmark,range="all"){
 const a=new Map((fund?.history||[]).filter(r=>typeof r.session==="string").map(r=>[r.session,r]));
 const b=new Map((benchmark?.history||[]).filter(r=>typeof r.session==="string").map(r=>[r.session,r]));
 let dates=[...new Set([...a.keys(),...b.keys()])].sort();
 if(!a.size)return [];
 dates=dates.filter(d=>d>=[...a.keys()].sort()[0]);
 if(range!=="all")dates=dates.slice(-Number(range));
 // Normalize both series at a common complete close, including pre-entry cash if available.
 const valid=r=>r?.complete===true&&number(r.equity)&&r.equity>0;
 const base=dates.find(d=>valid(a.get(d))&&valid(b.get(d)))??dates.find(d=>valid(a.get(d)));
 if(!base)return [];
 const av=a.get(base).equity,bv=valid(b.get(base))?b.get(base).equity:null;
 return dates.filter(d=>d>=base).map(d=>({date:d,
  fund:valid(a.get(d))?100*a.get(d).equity/av:null,
  benchmark:bv!==null&&valid(b.get(d))?100*b.get(d).equity/bv:null,
  gap:!!(a.get(d)?.gap_before||b.get(d)?.gap_before)}));
}
export function seriesSegments(rows,key){
 const result=[];let group=[];
 for(let i=0;i<rows.length;i++){const r=rows[i];if(r.gap||!number(r[key])){if(group.length)result.push(group);group=[];}
 if(number(r[key]))group.push({i,value:r[key]});}
 if(group.length)result.push(group);return result;
}
export function auditPath(kind,key,session){
 const validDate=v=>typeof v==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&!Number.isNaN(Date.parse(v))&&new Date(v+"T00:00:00Z").toISOString().slice(0,10)===v;
 if(kind==="ensemble"&&["SPY","QQQ","IWM","TLT","GLD"].includes(key))return "/v1/research/etf-ensemble/"+key;
 if(kind==="history"&&validDate(key))return "/v1/research/alternative-history/"+key;
 if(kind==="forward"&&["alternative","quant"].includes(key)&&validDate(session))return "/v1/research/forward-evidence/"+key+"/"+session;
 return null;
}
