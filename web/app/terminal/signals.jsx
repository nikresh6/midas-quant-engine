"use client";
import {useState} from "react";
import {about, day, finite, pct, plural, share, tone} from "../../lib/v5.mjs";
import {Interval, useWidth} from "./charts";
import {Cell} from "./parts";
import {Depth, Evidence, Quiet, Segments, useApp} from "./ui";

export const SHORT = {"SEC Form 4": "Insider purchase", USAspending: "Federal contract", "Congressional disclosures": "Lawmaker's trade", "SEC 13D": "New large owner", "SEC 8-K": "Company report", "Defense contract announcements": "Defence announcement", "SAM.gov award notices": "Award notice", "Issuer press releases": "Press release"};
const STATE = {working: ["Working", "ok"], problem: ["Not answering", "bad"], refused: ["Refuses access", "bad"], not_reported: ["Not checked yet", ""]};
const MATTERS = {supported: "Held up, so it counts", possible: "Leaning one way, not proven", no_effect: "Tested, no effect found", unproven: "Not proven yet"};
const ago = (a, b) => Math.round((new Date(b) - new Date(a)) / 864e5);

/** Every source: is it answering, what did it bring, and has any of it mattered? */
export function Sources({rows}) {
  const down = rows.filter(r => ["problem", "refused"].includes(r.status)), fine = rows.filter(r => r.status === "working").length;
  return <Cell title="Where the information comes from" note={`${fine} of ${rows.length} free, public sources answered at the last check.${down.length ? ` ${down.map(r => r.label).join(" and ")} did not.` : ""}`}>
    <ul className="sources">{rows.map(r => <li key={r.key}><div><b>{r.label}</b><small>{r.plain}</small>{r.why && <small className="why">{r.why}{r.latest_list ? ` Its newest list is from ${day(r.latest_list)}.` : ""}{r.last_answer ? ` Last usable answer: ${day(r.last_answer)}.` : ""}</small>}</div><span className={`light ${STATE[r.status]?.[1] || ""}`}>{STATE[r.status]?.[0] || r.status}</span>
      <span className="source-n"><b>{r.recent}</b><small>lately</small></span><span className="source-n"><b>{r.learned}</b><small>followed to the end</small></span>
      <span className="source-is"><b>{r.held ? `Behind ${plural(r.held, "holding")}` : r.trades ? "Can lead to a trade" : "Only watched"}</b><small>{r.learned ? MATTERS[r.counts] || MATTERS.unproven : "Nothing to judge yet"}{r.result && r.learned >= 5 ? `. ${pct(r.result.mean_excess, 1)} against SPY so far` : ""}</small></span></li>)}</ul>
    <Depth from="analyst"><table className="small-table"><thead><tr><th>Source</th><th className="n">Average against SPY</th><th className="n">Likely range</th><th className="n">Beat SPY</th><th>Last answer</th></tr></thead><tbody>{rows.map(r => <tr key={r.key}><td>{r.label}</td><td className="n">{r.result ? pct(r.result.mean_excess, 2) : "None"}</td><td className="n">{r.result && finite(r.result.low) ? `${pct(r.result.low, 1)} to ${pct(r.result.high, 1)}` : "None"}</td><td className="n">{r.result ? share(r.result.hit_rate) : "None"}</td><td>{r.checked_at ? `${day(r.checked_at)}, ${r.detail}` : "None"}</td></tr>)}</tbody></table></Depth></Cell>;
}

const KIND = {separate: "Two separate facts", same_information: "The same news twice", same_type: "Two of the same kind"};
const RESULT = {supported: "Past cases say this pair matters, so it counts.", possible: "Past cases lean one way, but it could be luck. A good sign does not count yet.", no_effect: "Past cases show this pair adds nothing.", unproven: "Too few past cases to say. It adds nothing to a decision until they arrive.", same: "It is counted once, not twice."};
/** Records about one company on one timeline. The dash runs from when it happened to when the public could know. */
function Web({c, from, to, pick, setPick}) {
  const {go} = useApp(), [ref, width] = useWidth(720), wide = width > 620, lanes = [...new Set(c.records.map(r => r.source))], left = wide ? 168 : 0, row = wide ? 62 : 74, H = lanes.length * row + 36, span = ago(from, to) || 1;
  const x = d => left + 12 + Math.max(0, Math.min(1, ago(from, d) / span)) * (width - left - 28), y = s => lanes.indexOf(s) * row + row / 2 + (wide ? 4 : 14), at = new Map(c.records.map(r => [r.id, {x: x(r.acted || r.public), y: y(r.source)}]));
  return <div ref={ref} className="web"><svg width={width} height={H} role="img" aria-label={`${c.symbol}: ${c.records.map(r => `${SHORT[r.source]} on ${day(r.acted || r.public)}`).join(", ")}.`}>
    {lanes.map(s => <g key={s}><line className="grid" x1={left} x2={width} y1={y(s)} y2={y(s)} /><text className="lane" x="0" y={wide ? y(s) + 5 : y(s) - 20}>{SHORT[s]}</text></g>)}
    {c.ties.map((t, i) => { const a = at.get(t.a), b = at.get(t.b); if (!a || !b) return null; const m = (a.x + b.x) / 2 + (Math.abs(a.x - b.x) < 30 ? 46 : 0); return <g key={i} className={`thread ${t.tier} ${i === pick ? "on" : ""}`}><path d={`M${a.x} ${a.y}C${m} ${a.y},${m} ${b.y},${b.x} ${b.y}`} /><path className="hit" d={`M${a.x} ${a.y}C${m} ${a.y},${m} ${b.y},${b.x} ${b.y}`} onClick={() => setPick(i)} /></g>; })}
    {c.records.map(r => { const p = at.get(r.id), t = c.ties[pick], on = t && [t.a, t.b].includes(r.id); return <g key={r.id} className={`record ${r.distress ? "bad" : ""} ${on ? "on" : ""} ${r.opens ? "opens" : ""}`} onClick={r.opens ? () => go("alt", r.id) : undefined}><title>{`${r.text}. ${r.acted ? `Happened ${day(r.acted)}, ` : ""}public ${day(r.public)}`}</title>{r.acted && r.acted !== r.public && <line x1={p.x} x2={x(r.public)} y1={p.y} y2={p.y} />}<circle cx={p.x} cy={p.y} r={on ? 9 : 7} /></g>; })}
    <text className="axis" x={left} y={H - 6}>{day(from)}</text><text className="axis" x={width} y={H - 6} textAnchor="end">{day(to)}</text></svg></div>;
}
export function Connections({data: d}) {
  const [at, setAt] = useState(0), [pick, setPick] = useState(0);
  const note = "Sometimes several things happen at one company within weeks. MiDAS draws them together and asks if the pairing has ever mattered.";
  if (!d?.companies?.length) return <Cell title="How the pieces connect" note={note}><Quiet>{d?.singles ? `${plural(d.singles, "company", "companies")} had one kind of record lately. None had two kinds close together.` : "No records are saved yet."}</Quiet></Cell>;
  const c = d.companies[Math.min(at, d.companies.length - 1)], from = c.records.map(r => r.acted || r.public).sort()[0], t = c.ties[pick], kinds = new Set(c.records.map(r => r.source)).size;
  return <Cell title="How the pieces connect" note={note} className="sunken"><ul className="moments companies" role="group" aria-label="Companies with more than one kind of record">{d.companies.map((x, i) => <li key={x.symbol}><button aria-pressed={i === at} onClick={() => { setAt(i); setPick(0); }}><b>{x.symbol}</b><small>{new Set(x.records.map(r => r.source)).size} kinds{x.held ? ", owned" : ""}</small></button></li>)}</ul>
    <div className="web-split"><div><Web key={c.symbol} c={c} from={from} to={d.to} pick={pick} setPick={setPick} /><p className="hint">A dot is when it happened. The dash runs to the day the public could know. Press a line between two dots.</p></div>
      <div className="link-detail" key={c.symbol + pick} aria-live="polite">{t ? <><p className={`tier ${t.tier}`}>{KIND[t.kind] || "Two records"}</p><h3>{SHORT[t.a_source]} and {SHORT[t.b_source].toLowerCase()}</h3><p>{finite(t.gap_days) ? t.gap_days ? `${plural(t.gap_days, "day")} apart. ` : "On the same day. " : ""}{t.why}</p><p><b>{RESULT[t.tier]}</b></p>
          {c.ties.length > 1 && <div className="step-buttons"><button className="button quiet-button" onClick={() => setPick((pick + c.ties.length - 1) % c.ties.length)}>Back</button><button className="button" onClick={() => setPick((pick + 1) % c.ties.length)}>Next connection</button></div>}</>
        : <><h3>{plural(kinds, "kind")} of record</h3><p>None of these pairs is one MiDAS tests, so they are shown and not counted.</p></>}</div></div>
    <p className="note">Close in time does not mean one caused the other, and nothing here suggests anyone did something wrong. {plural(d.total, "company", "companies")} had two or more kinds of record in the last {d.window} days. {plural(d.singles, "company", "companies")} had only one.</p></Cell>;
}

/** The owner's own question: are large insider purchases a good sign? */
export function Large({data: d}) {
  const [split, setSplit] = useState("sizes"), {go} = useApp(), l = d.large, s = d.study, live = l.live[String(d.horizon)], scale = .03;
  const rows = {sizes: s.sizes, eras: s.large_eras, who: [{label: "Any insider", ...s.large}, {label: "The chief executive", ...s.large_chief}, {label: "Several insiders together", ...s.large_together}]}[split];
  const bar = (label, sub, v, key = label) => <li key={key}><span><b>{label}</b><small>{sub}</small></span><Interval scale={scale} low={v.low ?? v.mean} value={v.mean} high={v.high ?? v.mean} /><b className={tone(v.mean)}>{pct(v.mean, 2)}</b></li>;
  return <Cell title="Are large insider purchases a good sign?" note="Some big purchases in MiDAS were followed by strong gains. So it checked every one since 2010, and now tests the idea with real, small paper positions.">
    <div className="learn-split"><div><p className="lead small">History says no, not by themselves. After {s.large.real.cases.toLocaleString("en-US")} purchases above half a million dollars, the shares beat SPY {share(s.large.real.beat)} of the time.</p>
      <ul className="outcome-bars">{bar("Since 2010", `${s.large.real.cases.toLocaleString("en-US")} purchases`, s.large.real)}{live ? bar("Live, in MiDAS", plural(live.events, "purchase"), {mean: live.mean_excess, low: live.low, high: live.high}) : null}</ul>
      <p className="note"><Evidence kind="history" /> and <Evidence kind="live" /> are kept apart. The bar is the average gain against SPY over the next month, after costs. The band is the likely range. If it crosses the middle, it could be luck.</p>
      <p>{!live ? `The live test has no finished cases yet. ${l.waiting ? `${plural(l.waiting, "purchase")} still being followed.` : ""}` : live.events < 30 ? `The live test has ${plural(live.events, "finished case")}. It needs far more before it can disagree with history.` : live.low > 0 ? "The live test now disagrees with history. That is worth watching." : "The live test has not contradicted history so far."}</p></div>
      <div><h3>Does the size, the time or the buyer matter?</h3><Segments small label="Compare by" value={split} onChange={setSplit} options={[{value: "sizes", label: "Size"}, {value: "who", label: "Who bought"}, {value: "eras", label: "When"}]} />
        <ul className="outcome-bars tight" aria-live="polite">{rows.map(r => bar(r.label, `${r.real.cases.toLocaleString("en-US")} purchases`, r.real))}</ul>
        <Depth from="analyst"><p className="note">The same companies six months later, as a check on the method: {rows.map(r => `${r.label.toLowerCase()} ${pct(r.later.mean, 1)}`).join(", ")}. A real effect of the news should be clearly bigger than these.</p></Depth></div></div>
    {l.recent.length > 0 && <><h3>The latest large purchases</h3><ul className="setups">{l.recent.slice(0, 5).map(c => { const h = ["20", "10", "5", "1"].find(k => finite(c.outcomes?.[k])); return <li key={c.id}><button onClick={() => go("alt", c.id)}><time>{day(c.session)}</time><span>{c.symbol}<small>{about(c.symbol, c.title)}</small></span><b className={h ? tone(c.outcomes[h]) : ""}>{h ? <>{pct(c.outcomes[h], 1)}<small>against SPY, {plural(Number(h), "day")}</small></> : <small>Too early</small>}</b></button></li>; })}</ul></>}
    <p className="note">A purchase this large can open a test of {share(d.limits.size)} of the fund even at {share(d.limits.large)} confidence, if nothing bad is known about the company. At most {d.limits.per_source} tests can come from one source.</p></Cell>;
}

/** Tests against full positions, and whether being surer has meant doing better. */
export function Learning({data: d}) {
  const h = String(d.horizon), T = Object.entries(d.tracks).map(([k, t]) => ({k, label: t.label, ...t.live[h]})), known = T.filter(t => t.events), scale = Math.max(.03, ...known.flatMap(t => [Math.abs(t.low || 0), Math.abs(t.high || 0)])), b = d.study.bands;
  return <Cell title="What has it learned?"><div className="learn-split"><div><h3>Do its trades do better than SPY?</h3>{known.length ? <ul className="outcome-bars">{known.map(t => <li key={t.k}><span><b>{t.label}</b><small>{plural(t.events, "finished case")}</small></span><Interval scale={scale} low={t.low ?? t.mean_excess} value={t.mean_excess} high={t.high ?? t.mean_excess} /><b className={tone(t.mean_excess)}>{pct(t.mean_excess, 1)}</b></li>)}</ul> : <Quiet>The first results arrive about a month after a trade.</Quiet>}<p className="note">MiDAS used to wait for {share(d.limits.full)} confidence and rarely bought. Now it also makes small tests above {share(d.limits.explore)}, so it learns faster and risks little.</p></div>
    <div><h3>Does being surer mean being right?</h3><p>Not in the past. In a replay of {d.study.events.toLocaleString("en-US")} events since {d.study.from.slice(0, 4)}, ideas beat SPY about half the time at every level of confidence.</p><ul className="mini-bars half-line">{b.map(x => <li key={x.low}><span>{x.low ? `${share(x.low)} to ${share(x.high)}` : `Under ${share(x.high)}`} sure</span><i><i style={{"--w": x.all.beat}} /></i><b>{share(x.all.beat)}</b></li>)}</ul><p className="note">Share that beat SPY. So confidence sets how much to risk. It does not tell you a stock's chances.</p></div></div></Cell>;
}
