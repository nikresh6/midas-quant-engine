"use client";
import {ETFS, REGIMES, SLEEVES, bp, day, finite, num, pct, plural, share} from "../../lib/v5.mjs";
import {Interval, Lines} from "./charts";
import {Change, Depth, Evidence, Quiet, Regime, Section, Segments, Table, useApp} from "./ui";

const TABS = [{value: "rules", label: "Rules"}, {value: "learning", label: "Learning"}, {value: "trials", label: "Attempts"}];
const TOKENS = ["--c1", "--c2", "--c3", "--c4", "--ivory-2"];

function Rules({lab}) {
  const r = lab.report;
  if (!r) return <Quiet>The first report is written with the first recorded close and refreshed weekly.</Quiet>;
  const w = r.walk_forward, versus = w.versus_risk_matched_static, same = Math.abs(versus.annual_excess) < 5e-5 && Math.abs(versus.high - versus.low) < 1e-6;
  const rows = [["Adaptive model", w.strategy], ["Same portfolio, no timing", w.static_control], ["Equal-weight hold", w.buy_hold]];
  const cell = Object.fromEntries(r.sleeves.map(s => [s.sleeve + s.symbol, s]));
  const dates = w.curve.map(c => c.date);
  return <>
    <Section title={same ? "Timing has not changed the result" : versus.low > 0 ? "Timing helped in this replay" : versus.high < 0 ? "Timing hurt in this replay" : "Timing made no clear difference"} aside={<Evidence kind="history" />} note="Each day uses only what was known the day before. It is still a replay: the person choosing the rules had seen this history.">
      <Lines dates={dates} series={[{key: "s", label: "Adaptive model", token: "--c1", values: w.curve.map(c => c.strategy * 100)}, {key: "c", label: "No timing", token: "--c3", values: w.curve.map(c => c.static * 100)}, {key: "b", label: "Equal-weight hold", token: "--ivory-3", dashed: true, values: w.curve.map(c => c.buy_hold * 100)}]} baseline={100} height={320} label="Historical replay" />
      <Table label="Historical replay results" head={["", {label: "Yearly return", num: true}, {label: "Deepest fall", num: true}, {label: "Volatility", num: true}, {label: "Sharpe", num: true}]}>{rows.map(([n, m]) => <tr key={n}><td><b>{n}</b></td><td className="n">{pct(m.annual_return, 1)}</td><td className="n">{pct(m.max_drawdown, 1)}</td><td className="n">{share(m.annual_volatility, 1)}</td><td className="n">{num(m.sharpe)}</td></tr>)}</Table>
      <p>{same ? "The adaptive model and its control are identical here because no rule earned enough trust to act." : `Against the same portfolio without timing, the yearly difference was ${pct(versus.annual_excess, 1)}, with a likely range of ${pct(versus.low, 1)} to ${pct(versus.high, 1)}.`} {w.sessions_to_detect ? `At this size it would take about ${Math.round(w.sessions_to_detect / 252)} years of forward data to tell skill from luck.` : ""}</p>
      <Depth from="analyst"><dl className="facts"><div><dt>Chance the true Sharpe is above zero</dt><dd>{share(w.probabilistic_sharpe)}</dd></div><div><dt>Same, after counting {w.deflated_sharpe.trials} attempts</dt><dd>{share(w.deflated_sharpe.probability)}</dd></div><div><dt>Yearly turnover</dt><dd>{num(w.annual_turnover, 1)} times</dd></div><div><dt>Yearly cost</dt><dd>{share(w.cost_drag_annual, 2)}</dd></div></dl></Depth>
      <Depth from="math"><p className="note">Deflated Sharpe (Bailey and López de Prado, 2014). Hurdle after {w.deflated_sharpe.trials} attempts: {num(w.deflated_sharpe.hurdle_sharpe)}. Ranges use a stationary block bootstrap, {versus.draws} draws, average block {versus.block_sessions} sessions.</p></Depth>
      <Depth from="analyst"><details className="as-table"><summary>Year by year</summary><Table label="Yearly results" head={["Year", {label: "Adaptive", num: true}, {label: "No timing", num: true}, {label: "Hold", num: true}, {label: "Sessions", num: true}]}>{w.years.map(y => <tr key={y.year}><td>{y.year}</td>{[y.strategy, y.static, y.buy_hold].map((v, i) => <td key={i} className="n"><Change value={v}>{pct(v, 1)}</Change></td>)}<td className="n">{y.sessions}</td></tr>)}</Table></details></Depth>
    </Section>
    <Section title="Each rule on its own" aside={<Evidence kind="history" />} note="Sharpe ratio after costs if you had followed only that rule. Around zero means no reward for the risk.">
      <Table label="Rule results by market" head={["Rule", ...ETFS.map(s => ({label: s, num: true}))]}>{Object.keys(SLEEVES).map(s => <tr key={s}><td><b>{SLEEVES[s]}</b><Depth from="simple"><small>{lab.sleeves[s].horizon}</small></Depth></td>{ETFS.map(e => { const v = cell[s + e]?.sharpe; return <td key={e} className="n diverge" style={{"--v": finite(v) ? Math.max(-1, Math.min(1, v)) : 0}} data-sign={v < 0 ? "neg" : "pos"}>{num(v)}</td>; })}</tr>)}</Table>
      <div className="rule-notes">{Object.entries(lab.sleeves).map(([k, s]) => <details key={k}><summary>{s.label}</summary><p>{s.plain}</p><p>{s.why}</p><p className="note">Source: {s.source}</p></details>)}</div>
    </Section>
    <Section title="When does stepping aside pay?" note="What the model believes each rule saves by moving to cash, by market state. The band is its uncertainty. A band across the line means it does not know.">
      <Table label="Belief by market state" head={["Rule", ...Object.keys(REGIMES).map(k => <Regime key={k} name={k} />)]}>{Object.keys(SLEEVES).map(s => <tr key={s}><td><b>{SLEEVES[s]}</b></td>{Object.keys(REGIMES).map(g => { const b = r.belief[s][g]; return <td key={g}><Interval scale={1.4} low={b.saved_sharpe - b.uncertainty} value={b.saved_sharpe} high={b.saved_sharpe + b.uncertainty} token={b.saved_sharpe - b.uncertainty > 0 ? "--c1" : "--ivory-2"} /><Depth from="analyst"><small>{num(b.saved_sharpe)} ± {num(b.uncertainty)}</small></Depth></td>; })}</tr>)}</Table>
    </Section>
    <Depth from="analyst"><Section title="Trust over time" note="A rule can only reduce a position in proportion to this. It starts at zero and must be earned."><Lines dates={r.trust_path.dates} series={Object.entries(SLEEVES).map(([k, label], i) => ({key: k, label, token: TOKENS[i], values: r.trust_path[k].map(v => v * 100)}))} format={v => `${v.toFixed(0)}%`} baseline={0} floor={0} ceiling={20} label="Trust in each rule" height={240} /></Section></Depth>
    <p className="note">{r.warning} Report from {day(r.generated_at, true)}, prices through {day(r.asof, true)}.</p>
  </>;
}

const GROUPS = {all: "Every event", "verdict:candidate": "Cleared every test", "verdict:rejected": "Passed on", "verdict:watching": "Watched only", "blocked:edge": "Passed on: edge too uncertain", "blocked:market_agrees": "Passed on: price disagreed", "blocked:evidence": "Passed on: too little measured", "blocked:timely": "Passed on: seen too late", "blocked:liquid": "Passed on: hard to trade"};
function Learning({lab}) {
  const h = String(lab.horizon), rows = Object.keys(GROUPS).filter(k => lab.outcomes[k]?.[h]);
  const scale = Math.max(.03, ...rows.flatMap(k => [Math.abs(lab.outcomes[k][h].low || 0), Math.abs(lab.outcomes[k][h].high || 0)]));
  return <>
    <Section title="The cost of saying no" aside={<Evidence kind="live" />} note={`How events did against SPY over ${lab.horizon} sessions. If the ones it passed on do better than the ones it bought, the tests are wrong.`}>
      {rows.length ? <Table label="Outcomes by decision" head={["Group", {label: "Average against SPY", num: true}, "Likely range", {label: "Beat SPY", num: true}, {label: "Events", num: true}, {label: "Separate days", num: true}]}>{rows.map(k => { const o = lab.outcomes[k][h]; return <tr key={k}><td><b>{GROUPS[k]}</b></td><td className="n"><Change value={o.mean_excess}>{pct(o.mean_excess, 1)}</Change></td><td>{finite(o.low) ? <><Interval scale={scale} low={o.low} value={o.mean_excess} high={o.high} token={o.low > 0 || o.high < 0 ? "--c1" : "--ivory-2"} /><Depth from="analyst"><small>{pct(o.low, 1)} to {pct(o.high, 1)}</small></Depth></> : <span className="faint">Too few days</span>}</td><td className="n">{share(o.hit_rate)}</td><td className="n">{o.events}</td><td className="n">{o.decision_days}</td></tr>; })}</Table> : <Quiet>No event has reached {lab.horizon} sessions yet. The first results arrive about a month after release.</Quiet>}
      <p className="note">Events on the same day share the same market, so ranges use separate days, not events. A range that crosses the line is not evidence either way.</p>
    </Section>
    {Object.entries(lab.beliefs).map(([source, b]) => <Section key={source} title={source} note={`${plural(b.events, "resolved event")}, worth about ${Math.round(b.effective_events)} independent ones.${b.tradeable ? "" : " Research only: it starts with no assumed edge and cannot open a position."}`}>
      <ul className="beliefs">{b.factors.map(f => <li key={f.key}><span><b>{f.label}</b><Depth from="analyst"><small>{f.meaning}</small></Depth></span><Interval scale={160} low={f.belief_bp - f.uncertainty_bp} value={f.belief_bp} high={f.belief_bp + f.uncertainty_bp} prior={f.prior_bp} /><span className="belief-value"><b>{bp(f.belief_bp)}</b><small>± {f.uncertainty_bp.toFixed(0)}, started at {bp(f.prior_bp)}</small></span><span className="learned" title="How much of the starting uncertainty the evidence has removed">{share(Math.max(0, f.learned_share))} learned</span></li>)}</ul>
    </Section>)}
    <p className="note">The short tick marks the starting guess, taken from published research where it exists. The band shrinks only when outcomes arrive.</p>
    <Depth from="math"><p className="formula">belief ← Bayesian linear regression of {lab.horizon}-session return against SPY on the factors, starting uncertainty ±60 bp each</p></Depth>
  </>;
}
function Trials({lab}) {
  return <><Section title={`${lab.total_trials} attempts and counting`} note={`The more ideas you try on the same history, the better the best one looks by luck. ${lab.legacy_trials} attempts came from the earlier strategy search. All of them count against every new result.`}>
    <ol className="trials">{[...lab.trials].reverse().map(t => <li key={t.id}><time>{day(t.date, true)}</time><div><h3>{t.subject}</h3><p><b>Asked.</b> {t.question}</p><p><b>Found.</b> {t.result}</p><p><b>Decided.</b> {t.decision}</p><Depth from="analyst"><p className="note">Data: {t.data}. {plural(t.variants, "variant")} tried.</p></Depth></div></li>)}</ol></Section></>;
}
export default function EvidencePage({id, laboratory, error}) {
  const {go} = useApp(), view = TABS.some(t => t.value === id) ? id : "rules";
  return <><div className="page-head"><div><h1>Evidence</h1><p>What the results support, and what they do not.</p></div><Segments label="Evidence view" value={view} onChange={v => go("evidence", v)} options={TABS} /></div>
    {!laboratory ? <Quiet>{error ? `The evidence record could not be loaded. ${error}.` : <span className="pulse">Loading the evidence record</span>}</Quiet> : view === "learning" ? <Learning lab={laboratory} /> : view === "trials" ? <Trials lab={laboratory} /> : <Rules lab={laboratory} />}</>;
}
