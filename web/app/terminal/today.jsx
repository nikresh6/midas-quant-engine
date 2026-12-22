"use client";
import {ETF_NAMES, SLEEVES, REGIMES, brief, day, finite, legacyCurve, pct, plural, rebase, share, usd} from "../../lib/v5.mjs";
import {Lines, Spark} from "./charts";
import {Change, Depth, Evidence, Quiet, Regime, Roll, Section, useApp} from "./ui";

export function fundSeries(family, v5, legacy) {
  const etf = family === "etf", state = etf ? v5?.etf : v5?.thesis;
  const old = legacy?.experimental_funds?.[etf ? "quant" : "alternative"];
  const model = etf ? state?.portfolios?.["adaptive-etf-v5"] : state?.portfolio, bench = etf ? state?.portfolios?.["equal-hold-v5"] : state?.benchmark;
  const list = [];
  const c = old && legacyCurve(old);
  if (c?.dates.length > 1) list.push({key: "primary", label: "Main fund", token: "--c1", ...c});
  if (model?.curve.dates.length > 1) list.push({key: "v5", label: etf ? "Adaptive model" : "Thesis model", token: "--c2", dates: model.curve.dates, values: model.curve.equity});
  if (bench?.curve.dates.length > 1) list.push({key: "bench", label: etf ? "Equal-weight hold" : "SPY hold", token: "--ivory-3", dashed: true, dates: bench.curve.dates, values: bench.curve.equity});
  return {old, model, bench, list};
}

function Fund({family, v5, legacy}) {
  const {go} = useApp(), {old, model, list} = fundSeries(family, v5, legacy);
  const etf = family === "etf", change = old && finite(old.equity) ? old.equity / old.capital - 1 : null;
  const aligned = rebase(list);
  return <article className="fund">
    <header><h2>{etf ? "ETF fund" : "Company fund"}</h2><button className="text-button" onClick={() => go("funds", etf ? "etf" : "company")}>Open fund</button></header>
    <p className="fund-what">{etf ? "Systematic strategies across five markets." : "Public filings and contracts about single companies."}</p>
    <div className="fund-value"><Roll className="value" text={usd(old?.equity)} />{old ? <Change value={change}>{pct(change)} since start</Change> : <span className="faint">Fund record unavailable</span>}</div>
    {aligned.dates.length > 1 ? <Lines dates={aligned.dates} series={aligned.series} baseline={100} height={190} label={`${etf ? "ETF" : "Company"} fund, every line starts at 100 on ${day(aligned.base)}`} /> : <Quiet>The comparison starts once the new model has two recorded closes.</Quiet>}
    {model && <p className="fund-model">The new {etf ? "adaptive" : "thesis"} model is running beside it: <Change value={model.total_return}>{pct(model.total_return)}</Change> over {plural(model.sessions, "session")}. <Evidence kind="live" /></p>}
  </article>;
}

const KIND = {fill: "Trade", regime: "Market", thesis: "Idea", learning: "Learning", gap: "Recovery"};
export function Feed({items, limit = 9}) {
  const {go} = useApp();
  if (!items?.length) return <Quiet>Trades, market changes and lessons appear here after each close.</Quiet>;
  const groups = Object.entries(Object.groupBy ? Object.groupBy(items.slice(0, limit), i => i.session) : items.slice(0, limit).reduce((a, i) => ({...a, [i.session]: [...(a[i.session] || []), i]}), {}));
  return <ol className="feed">{groups.map(([session, rows]) => <li key={session}><time dateTime={session}>{day(session)}</time><ul>{rows.map((r, i) => {
    const target = r.symbol && ETF_NAMES[r.symbol] ? ["markets", r.symbol] : r.ref ? ["ideas", r.ref] : r.kind === "learning" ? ["evidence", "learning"] : null;
    const body = <><span className={`kind ${r.kind}`}>{KIND[r.kind] || r.kind}</span><span><b>{r.title}</b>{r.detail && <small>{r.detail}</small>}</span></>;
    return <li key={i}>{target ? <button onClick={() => go(...target)}>{body}</button> : <div>{body}</div>}</li>;
  })}</ul></li>)}</ol>;
}

export function Planned({v5}) {
  const {go} = useApp();
  const rows = [["Adaptive ETF", v5?.etf?.portfolios?.["adaptive-etf-v5"], "markets"], ["Thesis book", v5?.thesis?.portfolio, "ideas"]].flatMap(([name, p, page]) =>
    Object.entries(p?.pending?.targets || {}).map(([symbol, target]) => ({name, symbol, target, now: p.holdings.find(h => h.symbol === symbol)?.weight || 0, reason: p.pending.reasons?.[symbol], to: page === "markets" ? [page, symbol] : [page, p.pending.reasons?.[symbol]?.thesis_id]})));
  if (!rows.length) return <Quiet>No orders are waiting. Doing nothing was the decision.</Quiet>;
  return <ul className="planned">{rows.map(r => <li key={r.name + r.symbol}><button onClick={() => go(...r.to)}><span><b>{r.target < r.now ? r.target ? "Trim" : "Sell" : "Buy"} {r.symbol}</b><small>{r.reason?.title}</small></span><span className="shift">{share(r.now, 1)} to <b>{share(r.target, 1)}</b></span></button></li>)}</ul>;
}

export default function Today({v5, legacy, laboratory}) {
  const {go} = useApp(), text = brief(v5), assets = v5?.etf?.decision?.assets || [];
  const checks = v5?.etf?.promotion?.checks || [], sessions = checks[0];
  return <>
    <div className="brief"><h1>{text.headline}</h1>{text.lines.map(l => <p key={l}>{l}</p>)}</div>
    <div className="funds-pair"><Fund family="etf" v5={v5} legacy={legacy} /><Fund family="company" v5={v5} legacy={legacy} /></div>
    {assets.length > 0 && <Section title="Five markets" note={`What each rule wanted at the ${day(v5.etf.last_session)} close. A full bar means fully in.`}>
      <div className="markets-list">{assets.map(a => <button key={a.symbol} onClick={() => go("markets", a.symbol)}>
        <span className="name"><b>{a.symbol}</b><small>{ETF_NAMES[a.symbol]}</small></span>
        <Spark values={v5.etf.trails?.[a.symbol]} token={REGIMES[a.regime]?.up ? "--c1" : "--ivory-3"} />
        <Regime name={a.regime} />
        <span className="votes" aria-label={a.sleeves.map(s => `${SLEEVES[s.sleeve]} ${share(s.position)}`).join(", ")}>{a.sleeves.map(s => <i key={s.sleeve} title={`${SLEEVES[s.sleeve]}: ${share(s.position)} in`}><i style={{height: `${s.position * 100}%`}} /></i>)}</span>
        <span className="holding"><b>{share(a.target_weight)}</b><small>of the model</small></span>
      </button>)}</div>
    </Section>}
    <div className="split">
      <Section title="Next open" note="Written down before the outcome is known. Simulated, never sent to a broker."><Planned v5={v5} /></Section>
      <Section title="What happened"><Feed items={v5?.feed} /></Section>
    </div>
    <Section title="What is still unproven" className="unproven">
      <ul>
        <li><b>Can timing rules beat simply balancing risk?</b><p>{laboratory?.report ? `Not shown. In the historical replay the adaptive model ${Math.abs(laboratory.report.walk_forward.versus_risk_matched_static.annual_excess) < 5e-5 ? "matched its no-timing control exactly" : `differed from its no-timing control by ${pct(laboratory.report.walk_forward.versus_risk_matched_static.annual_excess, 1)} a year, with a range of ${pct(laboratory.report.walk_forward.versus_risk_matched_static.low, 1)} to ${pct(laboratory.report.walk_forward.versus_risk_matched_static.high, 1)}`}.` : "The first report is written after the first recorded close."}</p><button className="text-button" onClick={() => go("evidence", "rules")}>See the test</button></li>
        <li><b>Do the company signals carry any edge?</b><p>{laboratory ? `${plural(laboratory.outcomes?.all?.["20"]?.events || 0, "event")} reached the full ${laboratory.horizon} sessions so far, counting the ones MiDAS passed on.` : "Loading the outcome record."}</p><button className="text-button" onClick={() => go("evidence", "learning")}>See what was learned</button></li>
        <li><b>Is there enough forward evidence?</b><p>{sessions ? sessions.passed ? `${sessions.value} forward sessions recorded, past the ${sessions.target} needed. ${checks.every(c => c.passed) ? "The model may now be reviewed by a person." : "It still fails another check, so nothing changes."}` : `${sessions.value} of ${sessions.target} forward sessions recorded. Too few to review the model.` : "The count starts with the first recorded close."}</p><Depth from="analyst"><button className="text-button" onClick={() => go("funds", "etf")}>See the review checklist</button></Depth></li>
      </ul>
    </Section>
  </>;
}
