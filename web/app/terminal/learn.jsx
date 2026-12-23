"use client";
import {useMemo, useState} from "react";
import {TIERS, bp, day, finite, num, patternName, pct, plural, share, tone} from "../../lib/v5.mjs";
import {EdgeDistribution, Interval} from "./charts";
import {Cell, Term} from "./parts";
import Stage, {fade} from "./stage";
import {Depth, Quiet, Segments, useApp, useResource} from "./ui";

const LESSONS = [["found", "What MiDAS has worked out", "Live"], ["together", "Do two good signs beat one?", "Lesson"], ["luck", "Why luck looks like skill", "Lesson"], ["average", "How a trend strategy works", "Lesson"], ["chance", "When is a guess worth acting on?", "Lesson"]];
const KIND = {signal: ["Single signs", "What one kind of event is worth by itself"], context: ["Circumstances", "When a sign matters more, or less"], pair: ["Pairs", "Two different signs at one company"], condition: ["Pairs in context", "When a pair matters: close together, large, or independent"], repeat: ["Repeats", "The same news arriving twice"]};

// ---------- what it has worked out ----------
export function Pattern({row, needs, first}) {
  const f = row.forward, h = row.historical, scale = Math.max(120, Math.abs(row.effect_bp) + row.sd_bp);
  const wants = [["Cases", f.effective, needs.cases], ["Companies", f.companies, needs.companies], ["Separate days", f.days, needs.days]];
  return <div className="pattern" key={row.key} aria-live="polite"><p className={`tier ${row.tier}`}>{TIERS[row.tier].label}</p><h3>{patternName(row)}</h3><p>{row.meaning}</p>
    <ul className="progress">{wants.map(([n, v, need]) => <li key={n}><span>{n}</span><i><i style={{width: `${Math.min(1, v / need) * 100}%`}} /></i><b>{v < 10 && v % 1 ? num(v, 1) : Math.round(v)} of {need}</b></li>)}</ul>
    <p>{row.tier === "unproven" ? row.start_bp ? `It starts from published research, and MiDAS's own cases have not confirmed it.` : "It started at zero. Too few cases have arrived to move it." : TIERS[row.tier].plain}</p>
    <Depth from="analyst"><div className="belief"><Interval scale={scale} low={row.effect_bp - row.sd_bp} value={row.effect_bp} high={row.effect_bp + row.sd_bp} prior={row.start_bp} /><span>{bp(row.effect_bp)} ± {num(row.sd_bp, 0)}, started at {bp(row.start_bp)}</span></div><p className="note">Live cases alone say {bp(f.effect_bp)} ± {num(f.sd_bp, 0)}.{h ? ` Past events alone say ${bp(h.effect_bp)} ± ${num(h.sd_bp, 0)}, from ${h.cases.toLocaleString("en-US")} cases.` : ""}</p></Depth>
    <Depth from="math"><p className="formula">e-value {f.e < 100 ? num(f.e) : f.e.toExponential(1)}{h ? ` live, ${h.e < 100 ? num(h.e) : h.e.toExponential(1)} past` : ""}. The first to pass needs {num(first, 0)}.</p></Depth></div>;
}
function Found() {
  const {go} = useApp(), {data: r, error, loading} = useResource("/api/v5/relationships"), [pick, setPick] = useState(null);
  if (!r) return loading ? <p className="pulse">Reading what it has learned</p> : <Quiet>{error}</Quiet>;
  const chosen = r.rows.find(x => x.key === pick) || r.rows.find(x => x.tier === "supported" && x.kind !== "signal") || r.rows.find(x => x.key === "pair:contract+insider") || r.rows[0], held = r.rows.filter(x => x.tier === "supported"), h = String(r.horizon);
  const s = r.live.scores, groups = [["verdict:candidate", "Cleared every test"], ["verdict:rejected", "Passed on"], ["verdict:watching", "Only watched"]].map(([k, label]) => ({label, ...r.outcomes[k]?.[h]})).filter(g => finite(g.mean_excess));
  const yes = groups.find(g => g.label === "Cleared every test"), no = groups.find(g => g.label === "Passed on"), sure = yes && no && finite(yes.low) && finite(no.low);
  const verdict = !yes || !no ? "" : no.mean_excess > yes.mean_excess ? sure && no.low > yes.high ? "So far they have, and the ranges do not overlap. That is evidence against its tests." : "So far they have, but the ranges overlap." : sure && yes.low > no.high ? "So far its choices have done better, and the ranges do not overlap." : "So far its choices have done better, but the ranges overlap.";
  return <><h1>{held.length ? `${held.length} of ${r.tested} patterns ${held.length === 1 ? "has" : "have"} held up.` : `MiDAS is testing ${r.tested} patterns. None has held up yet.`}</h1>
    <p className="lead">It does not ask whether insider buying is good. It asks when it matters, for which companies, and whether a contract nearby changes anything. A second sign counts for nothing until enough past cases show it should.</p>
    <div className="lattice-wrap"><div className="lattice">{Object.entries(KIND).map(([k, [name, text]]) => <section key={k} aria-label={name}><header><h3>{name}</h3><p>{text}</p></header><div>{r.rows.filter(x => x.kind === k).map(x => <button key={x.key} className={`tile ${x.tier}`} aria-pressed={x.key === chosen.key} aria-label={`${patternName(x)}: ${TIERS[x.tier].label}`} title={patternName(x)} onClick={() => setPick(x.key)} style={{"--fill": Math.min(1, x.forward.effective / r.needs.cases)}} />)}</div></section>)}
      <p className="lattice-key">{Object.entries(TIERS).map(([k, t]) => <span key={k}><i className={`tile ${k}`} />{t.label} {r.tiers[k] || 0}</span>)}</p><p className="hint">Each tile is one pattern. It fills as cases arrive.</p></div>
      <Pattern row={chosen} needs={r.needs} first={r.live.first_threshold} /></div>
    <div className="learn-split"><div><h2>Learning from what it passed on</h2><p>Every event is followed for {r.horizon} trading days, bought or not. If the ones it passed on keep doing better, the tests are wrong.{verdict && <b> {verdict}</b>}</p>{groups.length ? <ul className="outcome-bars">{groups.map(g => <li key={g.label}><span><b>{g.label}</b><small>{plural(g.events, "event")} on {plural(g.decision_days, "day")}</small></span><Interval scale={Math.max(.04, ...groups.flatMap(x => [Math.abs(x.low || 0), Math.abs(x.high || 0)]))} low={g.low ?? g.mean_excess} value={g.mean_excess} high={g.high ?? g.mean_excess} /><b className={tone(g.mean_excess)}>{pct(g.mean_excess, 1)}</b></li>)}</ul> : <Quiet>The first results arrive about a month after release.</Quiet>}<p className="note">Average against SPY. The band is the likely range. If it crosses the middle, the result could be luck.</p></div>
      <div><h2>Is all this helping it predict?</h2><p>{s.cases < 1 ? "No outcomes have arrived yet." : s.full > Math.max(s.nothing, s.signals) ? "Yes, so far. Predictions that use relationships have been the best of the three." : s.signals > s.nothing ? "Partly. Single signs help, but relationships have not added to them yet." : "Not yet. So far a plain guess of no effect has predicted as well as anything MiDAS has learned."}</p>
        <Depth from="analyst"><dl className="facts"><div><dt>Guessing no effect</dt><dd>{num(s.nothing, 1)}</dd></div><div><dt>Single signs only</dt><dd>{num(s.signals, 1)}</dd></div><div><dt>Signs and relationships</dt><dd>{num(s.full, 1)}</dd></div></dl><p className="note">Log score over {num(s.cases, 0)} independent cases. Each was scored before it was learned from. Higher is better.</p></Depth>
        <h2>What it changed its mind about</h2>{r.discoveries.length ? <ol className="moves">{r.discoveries.slice(0, 6).map((d, i) => <li key={i}><div><time>{day(d.session)}</time><b className="verb">{TIERS[d.to].label}</b><span>{d.label}</span></div></li>)}</ol> : <Quiet>Nothing yet. A change in either direction is recorded here.</Quiet>}</div></div>
    {r.history && <p className="note">Past events count for {share(r.history_weight)} of their weight, because old data can flatter an idea. {r.history.note}</p>}
    <p><button className="more" onClick={() => go("lab", "relationships")}>See every test in the lab</button></p></>;
}

// ---------- lessons ----------
function Together() {
  const {data: r} = useResource("/api/v5/relationships"), [world, setWorld] = useState("same"), W = {same: [40, 40, "One event, seen twice. A contract is signed, then the spending record appears. Adding them would count the same news two times."], apart: [60, 60, "Two separate facts. Each says its own part, so together they are worth the sum and no more."], more: [60, 100, "Each makes the other more believable. Executives buy with their own money, and separately a large contract arrives. This is rare, and it is easy to imagine when it is not there."]}[world];
  const bars = [["Insider purchase alone", 40, "gold"], ["Contract alone", world === "same" ? 40 : 20, "spy"], ["Both", W[1], "both"]], pairs = (r?.rows || []).filter(x => x.kind === "pair").sort((a, b) => b.forward.effective - a.forward.effective).slice(0, 5);
  return <><h1>Do two good signs beat one?</h1><p className="lead">An insider buys. The same company wins a contract. It feels like twice the evidence. It might be, or it might be the same news arriving twice.</p>
    <Segments label="What could be true" value={world} onChange={setWorld} options={[{value: "same", label: "Same news twice"}, {value: "apart", label: "Unrelated"}, {value: "more", label: "Stronger together"}]} />
    <div className="lesson-stage"><ul className="tall-bars">{bars.map(([n, v, c]) => <li key={n}><span className="tall"><i className={c} style={{height: `${v}%`}} /></span><b>{n}</b></li>)}</ul><p className="lesson-text" aria-live="polite">{W[2]}</p></div><p className="hint">An illustration, not data.</p>
    <h2>What MiDAS does about it</h2><ol className="reasoned"><li><b>Assumes the second sign adds nothing.</b> It starts at zero, with doubt.</li><li><b>Asks if they are separate.</b> Same people, same award, or one copying the other? Then it counts once.</li><li><b>Follows every case, bought or not.</b> It waits to see what happened when both were there.</li><li><b>Lets it count only after it holds up.</b> The bar rises with the number of patterns being tested.</li></ol>
    {pairs.length > 0 && <><h2>Where it stands today</h2><ul className="progress wide">{pairs.map(p => <li key={p.key}><span>{p.label}</span><i><i style={{width: `${Math.min(1, p.forward.effective / r.needs.cases) * 100}%`}} /></i><b>{num(p.forward.effective, p.forward.effective < 10 ? 1 : 0)} of {r.needs.cases} cases</b></li>)}</ul><p className="note">Overlapping cases count as less than one. Reaching {r.needs.cases} is the start of the test, not the end.</p></>}</>;
}
const noise = seed => { let a = seed * 2654435761 >>> 0; return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; };
function Luck() {
  const [n, setN] = useState(1), days = 250, all = useMemo(() => Array.from({length: 200}, (_, k) => { const r = noise(k + 11), v = [100]; for (let i = 1; i < days; i++) v.push(v[i - 1] * (1 + (r() < .5 ? -.0075 : .0075))); return v; }), []);
  const best = all.slice(0, n).reduce((b, v) => v.at(-1) > b.at(-1) ? v : b), dates = useMemo(() => Array.from({length: days}, (_, i) => new Date(Date.UTC(2001, 0, 1 + i)).toISOString().slice(0, 10)), []);
  const options = {dates, bare: true, months: false, right: 74, range: () => [70, 145], paint(c, g, C) { for (const v of all.slice(0, n)) if (v !== best) c.line(v, fade(C.ink, n > 60 ? .08 : .16), 1); c.line(best, C.gold, 2.6, [], {glow: 14}); }, after(c, g, C) { c.text(pct(best.at(-1) / 100 - 1, 0), c.W + 10, c.Y(best.at(-1)), C.gold, "left", 15, 500); }};
  return <><h1>Why luck looks like skill</h1><p className="lead">These strategies flip a coin every day. None of them knows anything. Try more of them and watch the best one.</p>
    <Stage options={options} from={0} className="lesson-chart unlabelled" label={`${n} coin-flip strategies. The best returned ${pct(best.at(-1) / 100 - 1, 0)}.`} />
    <label className="slide"><span>Strategies tried: <b>{n}</b></span><input type="range" min="1" max="200" value={n} onChange={e => setN(+e.target.value)} /></label><p className="verdict" aria-live="polite">The best made {pct(best.at(-1) / 100 - 1, 0)}. {n > 20 ? "It would look brilliant in an advert." : "Now try a hundred."}</p><p className="hint">Simulated coin flips, not market data.</p>
    <h2>What MiDAS does about it</h2><p>It writes down every idea it tries, including the failures, and raises the bar with each one. The <Term name="overfit">best setting</Term> is never picked after the fact.</p></>;
}
function Average() {
  const {data: m} = useResource("/api/v5/market/SPY"), [w, setW] = useState(100);
  if (!m) return <p className="pulse">Loading SPY prices</p>;
  const sum = m.close.reduce((a, v) => [...a, a.at(-1) + v], [0]), avg = m.close.map((_, i) => i + 1 < w ? null : (sum[i + 1] - sum[i + 1 - w]) / w), start = 200;
  let got = 1; for (let i = start; i < m.close.length - 1; i++) { const on = m.close[i] > avg[i], was = i > start && m.close[i - 1] > avg[i - 1]; got *= (on ? (i + 2 < m.open.length ? m.open[i + 2] : m.close[i + 1]) / m.open[i + 1] : 1) * (on !== was ? .999 : 1); }
  const hold = m.close.at(-1) / m.open[start + 1] - 1, options = {dates: m.dates, min: start, pan: true, format: v => v.toFixed(0), range: (a, b) => [...m.close.slice(a, b + 1), ...avg.slice(a, b + 1)], paint(c, g, C) { for (let i = Math.ceil(c.a); i < c.last(); i++) if (m.close[i] > avg[i]) { g.fillStyle = fade(C.gold, .1); g.fillRect(c.X(i), 0, c.step + .5, c.H); } c.line(m.close, C.ink, 2); c.line(avg, C.gold, 2.4, [], {glow: 10}); }};
  return <><h1>How a trend strategy works</h1><p className="lead">Draw the average price of the last few months. While today's price is above it, stay in. When it drops below, step aside.</p>
    <Stage options={options} from={start} className="lesson-chart" label={`SPY closing prices with a ${w}-day average.`} /><p className="hint">Shaded days are days in the market.</p>
    <label className="slide"><span>Days in the average: <b>{w}</b></span><input type="range" min="10" max="200" step="5" value={w} onChange={e => setW(+e.target.value)} /></label>
    <p className="verdict" aria-live="polite">This setting returned {pct(got - 1, 1)}. Holding returned {pct(hold, 1)}.</p><h2>Slide it slowly</h2><p>The result jumps around, although the idea never changed. That is why a single good number proves little. MiDAS fixes the setting first, then tests it. Nothing you do here changes a fund.</p><p className="note">A replay on saved prices, after 0.1% cost for each switch.</p></>;
}
function Chances() {
  const [edge, setEdge] = useState(60), [sd, setSd] = useState(90), t = (edge - 20) / sd, erf = x => { const k = 1 / (1 + .3275911 * Math.abs(x)), y = 1 - (((((1.061405429 * k - 1.453152027) * k) + 1.421413741) * k - .284496736) * k + .254829592) * k * Math.exp(-x * x); return x < 0 ? -y : y; }, p = .5 * (1 + erf(t / Math.SQRT2));
  return <><h1>When is a guess worth acting on?</h1><p className="lead">MiDAS never knows what a stock will do. It has a best guess, and it knows how unsure it is. Both matter.</p>
    <EdgeDistribution edge={edge} sd={sd} cost={20} probability={p} needed={.7} />
    <div className="slides"><label className="slide"><span>Best guess: <b>{pct(edge / 1e4)}</b></span><input type="range" min="-50" max="200" step="5" value={edge} onChange={e => setEdge(+e.target.value)} /></label><label className="slide"><span>How unsure: <b>± {(sd / 100).toFixed(2)}%</b></span><input type="range" min="20" max="200" step="5" value={sd} onChange={e => setSd(+e.target.value)} /></label></div>
    <p className="verdict" aria-live="polite">{share(p)} chance of beating the 0.2% cost. {p >= .7 ? "The new model would buy." : "The new model would pass. It needs 70%."}</p><h2>Notice this</h2><p>A big guess with big doubt can be worse than a small guess you trust. When MiDAS finds a second sign it does not understand, its doubt grows. So an unproven pair can make it less likely to buy, not more.</p></>;
}
const PAGE = {found: Found, together: Together, luck: Luck, average: Average, chance: Chances};
export default function Learn({id}) {
  const {go} = useApp(), view = Object.hasOwn(PAGE, id || "") ? id : "found", View = PAGE[view];
  return <div className="deck learn"><nav aria-label="Lessons">{LESSONS.map(([k, name, kind]) => <button key={k} aria-current={k === view ? "page" : undefined} onClick={() => go("learn", k)}><b>{name}</b><small>{kind === "Live" ? "Updated daily" : "Lesson"}</small></button>)}</nav><Cell key={view} className="lesson">{<View />}</Cell></div>;
}
