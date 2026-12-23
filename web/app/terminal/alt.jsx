"use client";
import {useEffect, useMemo, useRef, useState} from "react";
import {GROUPS, about, bp, day, decisions, finite, num, owned, pct, plural, share, soloRace, tone, usd, watched} from "../../lib/v5.mjs";
import {safeSourceURL} from "../../lib/fund-workspace.mjs";
import {EdgeDistribution, useWidth} from "./charts";
import {FundHero, FundRules} from "./fund";
import {Connections as Web, Large, Learning, Sources} from "./signals";
import {Holding, Moves, orderWords} from "./home";
import {Cell, Chance, Term, Versus, useStep} from "./parts";
import Stage, {ease, fade, narrow, still} from "./stage";
import {Check, Depth, Evidence, Quiet, Roll, Segments, useApp, useResource} from "./ui";

const SOURCE = {"SEC Form 4": "Insider purchase", USAspending: "Federal funding", "Congressional disclosures": "Lawmaker's purchase", "SEC 13D": "New large owner", "SEC 8-K": "Company report"};
const LINK = {supported: "Proven together", possible: "Possibly connected", no_effect: "Adds nothing", unproven: "Connection unproven", same: "Same news, counted once", type: "Same kind of record"};

/** The confidence an idea needed, by the kind of position it could open. */
const NEED = {full: .7, explore: .5, large_insider: .3}, TRACK = {explore: "a small test position", large_insider: "a small test of large insider purchases"}, needed = t => NEED[t.assessment?.track || t.track] ?? .7;
// ---------- how the pieces fit ----------
function relation(t, link) {
  if (link.kind === "same_information") return {tier: "same", why: link.why, line: "Two reports of one event are one piece of evidence. MiDAS counts it once."};
  if (!link.pair) return {tier: "type", why: link.why, line: "It is already part of how the main signal is weighed."};
  const r = t.assessment.relations?.find(x => x.key === "pair:" + link.pair), seen = Object.values(t.evidence).flat().find(x => x.key === "pair:" + link.pair);
  const tier = r?.tier || "unproven", cases = seen?.cases ?? null, on = r && !r.held_back;
  if (!finite(cases)) return {tier, why: link.why, line: link.effect || "", estimate: r?.estimate_bp, counted: r ? r.counted_bp : 0, on};
  const past = cases ? `MiDAS has followed ${cases === 1 ? "one past case" : `${cases.toLocaleString("en-US")} past cases`} where these appeared together.` : "MiDAS has never followed a case where these appeared together.";
  return {tier, why: link.why, line: `${past} ${{supported: "The combination held up, so it counts.", possible: "It leans one way, but that could still be luck.", no_effect: "Together they told it nothing extra.", unproven: !cases ? "" : cases < 30 ? "That is too few to say anything." : "They gave no clear answer."}[tier]}`, estimate: r?.estimate_bp, counted: r ? r.counted_bp : 0, on};
}
function Connections({t}) {
  const [ref, width] = useWidth(720), wide = width > 560;
  const later = (t.updates || []).flatMap(u => u.new.map(n => ({...n, later: u.session})));
  const nodes = [...(t.links || []), ...later].filter((x, i, all) => all.findIndex(y => y.other === x.other) === i).slice(0, 5).map(x => ({...x, ...relation(t, x), date: x.acted || x.public}));
  const [open, setOpen] = useState(0), chosen = nodes[open];
  const own = t.timeline.find(e => /Trade|Contract|Passed/.test(e.label))?.date || t.session;
  if (!nodes.length) return <p className="lead small">Only one kind of record so far. MiDAS looks 45 days back for anything else about {t.symbol}, and keeps looking while the idea is alive.</p>;
  const times = [own, ...nodes.map(n => n.date)].map(d => +new Date(d)), low = Math.min(...times), span = Math.max(...times) - low || 1;
  const x = d => 80 + (+new Date(d) - low) / span * (width - 190), mid = 150;
  const last = {0: -999, 1: -999}, placed = [...nodes.keys()].sort((a, b) => nodes[a].date < nodes[b].date ? -1 : 1).reduce((o, i) => {
    const want = Math.max(80, Math.min(width - 90, x(nodes[i].date))), lane = want - last[0] >= 172 ? 0 : want - last[1] >= 172 ? 1 : last[0] <= last[1] ? 0 : 1; const at = Math.min(width - 90, Math.max(want, last[lane] + 172)); last[lane] = at; return {...o, [i]: {x: at, y: lane ? 262 : 38}}; }, {});
  return <div className="links"><div ref={ref}>
    {wide ? <div className="link-map" style={{height: 304}}><svg width={width} height="304" aria-hidden="true">{nodes.map((n, i) => { const a = placed[i], b = x(own); return <path key={n.other} className={`tie ${n.tier} ${i === open ? "on" : ""}`} d={`M${a.x} ${a.y + (a.y < mid ? 26 : -26)}C${a.x} ${mid},${b} ${a.y < mid ? 60 : 240},${b} ${mid + (a.y < mid ? -26 : 26)}`} />; })}</svg>
      <span className="node self" style={{left: x(own), top: mid}}><b>{SOURCE[t.source]}</b><small>{day(own)}</small></span>
      {nodes.map((n, i) => <button key={n.other} className={`node ${n.tier}`} aria-pressed={i === open} style={{left: placed[i].x, top: placed[i].y}} onClick={() => setOpen(i)}><b>{SOURCE[n.source]}</b><small>{day(n.date)}{n.later ? ", known later" : ""}</small></button>)}</div>
      : <ul className="link-list">{nodes.map((n, i) => <li key={n.other}><button className={`node ${n.tier}`} aria-pressed={i === open} onClick={() => setOpen(i)}><b>{SOURCE[n.source]}</b><small>{day(n.date)}</small></button></li>)}</ul>}</div>
    <div className="link-detail" key={chosen.other} aria-live="polite"><p className={`tier ${chosen.tier}`}>{LINK[chosen.tier]}</p><h3>{SOURCE[t.source]} and {SOURCE[chosen.source].toLowerCase()}</h3>
      <dl className="plain-facts"><div><dt>How far apart</dt><dd>{finite(chosen.gap_days) ? chosen.gap_days ? plural(chosen.gap_days, "day") : "The same day" : "Unknown"}</dd></div><div><dt>Could one have caused the other?</dt><dd>{chosen.why}</dd></div><div><dt>What past cases say</dt><dd>{chosen.line}</dd></div>
        <div><dt>Effect on this decision</dt><dd>{!finite(chosen.counted) || Math.abs(chosen.counted) < .5 ? "None. The decision would be the same without it." : `${bp(chosen.counted)} of expected gain.${chosen.counted < 0 && chosen.tier !== "supported" ? " A warning counts before it is proven. A good sign does not." : ""}`}{chosen.on === false && Math.abs(chosen.estimate || 0) >= .5 ? <Depth from="analyst"> The raw estimate is {bp(chosen.estimate)}, held back until it is proven.</Depth> : null}</dd></div></dl></div></div>;
}
function Groups({t}) {
  const [all, setAll] = useState({});
  return <div className="groups">{Object.entries(GROUPS).map(([k, g]) => { const rows = t.evidence[k] || [], shown = all[k] ? rows : rows.slice(0, 3); return <section key={k} className={`group ${k}`} aria-label={g.label}><header><i aria-hidden="true" /><div><h3>{g.label}</h3><p>{g.plain}</p></div></header>
    <ul>{shown.map((r, i) => { const url = safeSourceURL(r.url); return <li key={(r.key || "") + i}>{r.label && <b>{r.label}</b>}<span>{r.text}{url && <> <a href={url} target="_blank" rel="noreferrer">Source</a></>}</span>{r.date && <small>{day(r.date)}{r.public && r.public !== r.date ? `, public ${day(r.public)}` : ""}</small>}<Depth from="analyst">{finite(r.bp) && Math.abs(r.bp) >= .5 && <em> {bp(r.bp)}</em>}</Depth></li>; })}{!rows.length && <li className="none">{k === "supported" ? "Nothing yet. No pattern used here has been confirmed by enough past cases." : "Nothing recorded."}</li>}</ul>
    {rows.length > 3 && <button className="more" onClick={() => setAll({...all, [k]: !all[k]})}>{all[k] ? "Show fewer" : `Show ${rows.length - 3} more`}</button>}</section>; })}</div>;
}

// ---------- the story on the chart ----------
function story(t, m) {
  const at = d => { const i = m.dates.findIndex(x => x >= d); return i < 0 ? m.dates.length - 1 : i; }, rows = [];
  const push = (date, title, text, more = "", kind = "event") => { if (date && date >= m.dates[0]) rows.push({date, i: at(date), late: date > m.dates.at(-1), title, text, more, kind}); };
  for (const l of t.links || []) push(l.public || l.acted, SOURCE[l.source], t.evidence.facts.find(f => f.source === l.source && f.public === l.public)?.text || `${SOURCE[l.source]} recorded.`, l.why);
  const known = t.timeline.find(e => e.label === "Made public")?.date || t.timeline.find(e => e.label === "MiDAS saw it")?.date || t.session;
  push(known, SOURCE[t.source], t.title + ".", "This is the event the idea is built on.");
  push(t.session, "Judged", `MiDAS gave it ${share(t.assessment.probability)} confidence.`, t.why_not?.[0] ? `It fell short of a test: ${t.why_not[0]}` : "Every test passed.", "judge");
  const own = t.main ? {who: "Your fund", session: t.main.entry_session, price: t.main.entry_price, exit: t.main.exit} : (() => { const b = t.fills?.findLast(f => f.side === "buy"), s = t.fills?.find(f => f.side === "sell" && b && f.session > b.session); return b ? {who: "The model's test book", session: b.session, price: b.price, exit: s ? {session: s.session, price: s.price, reason: s.reason?.title} : null} : null; })();
  if (own) push(own.session, "Bought", `${own.who} bought at ${usd(own.price)}, the first opening price after the decision.`, "It always buys at the first open after deciding, so it never uses a price it could not have had.", "buy");
  for (const u of t.updates || []) if (u.new.length) push(u.session, u.new[0].distress ? "Bad news" : "New information", u.new.map(n => n.text).join(" "), u.new[0].effect + ` Confidence is now ${share(u.probability)}.`, "news");
  if (own?.exit) push(own.exit.session, "Sold", `${own.who} sold at ${usd(own.exit.price)}.`, own.exit.reason || "", "sell");
  if (!rows.some(r => r.late)) push(m.dates.at(-1), "Latest", own?.exit ? "The idea is closed." : t.now ? `MiDAS would give the same idea ${share(t.now.probability)} confidence today.` : "The latest recorded close.", own?.exit ? `MiDAS stopped re-judging it when it was sold.${t.now ? ` Its last estimate was ${share(t.now.probability)}.` : ""} The price is still shown so the sale can be judged too.` : "", "now");
  const order = {event: 0, judge: 1, buy: 2, news: 3, sell: 4, now: 5};
  return {own, rows: rows.sort((a, b) => a.i - b.i || a.late - b.late || (a.late ? a.date.localeCompare(b.date) : 0) || order[a.kind] - order[b.kind]).filter((r, i, all) => i === 0 || r.title !== all[i - 1].title || r.i !== all[i - 1].i || r.text !== all[i - 1].text)};
}
function Timeline({t, m, spy}) {
  const {own, rows} = useMemo(() => story(t, m), [t, m]), [step, go] = useStep(rows.length, rows.length - 1), [playing, setPlaying] = useState(false), chart = useRef(null), stop = useRef(null), rail = useRef(null);
  const entry = own ? m.dates.indexOf(own.session) : -1, spyAt = useMemo(() => new Map((spy?.dates || []).map((d, i) => [d, i])), [spy]);
  const same = useMemo(() => { const s = entry >= 0 ? spyAt.get(m.dates[entry]) : undefined; return s === undefined ? null : m.dates.map((d, i) => { const k = spyAt.get(d); return i < entry || k === undefined ? null : m.open[entry] * spy.close[k] / spy.open[s]; }); }, [m, spy, entry, spyAt]);
  const e = rows[step], end = m.dates.length - 1, from = Math.max(0, narrow() ? Math.min(Math.max(rows[0].i - 4, end - 55), (entry >= 0 ? entry : rows[0].i) - 12) : Math.min(rows[0].i - 8, end - 40));
  useEffect(() => { const c = chart.current; if (!c) return; stop.current?.(); const a = c.cut ?? end; stop.current = ease(650, v => { c.cut = a + (e.i - a) * v; c.draw(); }); const r = rail.current, b = r?.children[step]; if (b) r.scrollTo({left: b.offsetLeft - r.clientWidth / 2 + 60, behavior: still() ? "auto" : "smooth"}); }, [step, e.i, end]);
  const stops = rows.some(r => r.late) ? day(m.dates[end]) : null;
  useEffect(() => { if (!playing) return; if (step >= rows.length - 1) { setPlaying(false); return; } const id = setTimeout(() => go(step + 1), 2800); return () => clearTimeout(id); }, [playing, step, rows.length, go]);
  const options = {dates: m.dates, future: 1, top: 46, pan: true, format: v => usd(v, 0), range: (a, b) => [...m.low.slice(a, b + 1), ...m.high.slice(a, b + 1).map(v => v * 1.01), ...(same?.slice(a, b + 1) || [])],
    paint(c, g, C) {
      const cut = c.cut ?? end;
      if (entry >= 0 && cut >= entry) { const x = c.X(entry), y = c.Y(m.open[entry]), stopAt = own.exit ? Math.min(cut, m.dates.indexOf(own.exit.session)) : cut, G = g.createLinearGradient(0, 0, 0, c.H); G.addColorStop(0, fade(C.gold, 0)); G.addColorStop(1, fade(C.gold, .14)); g.fillStyle = G; g.fillRect(x, 0, c.X(stopAt) - x, c.H); g.strokeStyle = fade(C.gold, .5); g.lineWidth = 1; g.setLineDash([4, 4]); g.beginPath(); g.moveTo(x, y); g.lineTo(c.X(stopAt), y); g.stroke(); g.setLineDash([]); if (same) c.line(same, C.spy, 1.8, [6, 5], {to: Math.floor(stopAt)}); }
      c.candles(m, cut);
      const stack = {};
      rows.forEach((r, k) => {
        if (r.late || r.i > cut + .01 || r.kind === "now") return;
        if (r.kind === "buy") { c.arrow(r.i, m.low[r.i], true, "Bought", C.gold); return; } if (r.kind === "sell") { c.arrow(r.i, m.high[r.i], false, "Sold", C.gold); return; }
        const near = Object.keys(stack).find(i => Math.abs(c.X(i) - c.X(r.i)) < 24), key = near ?? r.i, n = stack[key] = (stack[key] || 0) + 1, on = k === step, X = c.X(r.i), base = c.Y(m.high[r.i]), y = Math.max(16, base - 6 - n * 26);
        g.strokeStyle = on ? C.gold : C.edge; g.lineWidth = 1.4; if (n === 1) { g.beginPath(); g.moveTo(X, base - 4); g.lineTo(X, y + 11); g.stroke(); }
        g.beginPath(); g.arc(X, y, 11, 0, 7); g.fillStyle = on ? C.gold : C.raised; if (on) { g.shadowColor = fade(C.gold, .6); g.shadowBlur = 16; } g.fill(); g.shadowBlur = 0; if (!on) g.stroke(); c.text(String(k + 1), X, y + 1, on ? C.goldInk : C.ink, "center", 13, 500);
      });
    }, onClick(i) { if (i === null) return; const k = rows.reduce((b, r, k) => Math.abs(r.i - i) < Math.abs(rows[b].i - i) ? k : b, 0); if (Math.abs(rows[k].i - i) <= 2) { setPlaying(false); go(k); } }};
  // What the stock and SPY did after this moment, from recorded closes.
  const out = own?.exit ? m.dates.indexOf(own.exit.session) : -1, sinceSale = out >= 0 && e.kind === "now" ? {i: out, v: m.open[out], s: spy?.open[spyAt.get(m.dates[out])], to: end, label: "Since it was sold"} : null;
  const base = sinceSale || (e.late ? null : ["buy", "sell", "now"].includes(e.kind) && entry >= 0 ? {i: entry, v: m.open[entry], s: spy?.open[spyAt.get(m.dates[entry])], to: out >= 0 ? out : end, close: out < 0, label: out >= 0 ? "While it was held" : "Since it was bought"} : e.i > 0 && e.kind !== "now" ? {i: e.i - 1, v: m.close[e.i - 1], s: spy?.close[spyAt.get(m.dates[e.i - 1])], to: Math.min(end, e.i + 4), label: e.i + 4 <= end ? "The five days that followed" : "Since then"} : null);
  const at = base?.close === false ? "open" : "close", mine = base ? m[at][base.to] / base.v - 1 : null, theirs = base && base.s ? spy[at][spyAt.get(m.dates[base.to])] / base.s - 1 : null;
  return <><div className="stage-top"><span className="legend"><i className="swatch dash" style={{color: "var(--spy)"}} />Same money in SPY</span><button className="button quiet-button" onClick={() => { if (playing) { setPlaying(false); return; } if (step === rows.length - 1) go(0); setPlaying(true); }}>{playing ? "Pause" : "Play the story"}</button></div>
    <Stage handle={chart} options={options} from={from} className="story-chart" label={`${t.symbol} daily prices with ${rows.length} numbered moments.`} />
    <div className="step"><div aria-live="polite" key={step}><h3>{e.text}</h3><p>{e.more}</p>{e.late && <p className="hint">Recorded prices for {t.symbol} stop on {stops}, before this happened, so it is not on the chart.</p>}</div>
      {base && finite(mine) ? <Versus title={base.label} rows={[{key: "own", label: t.symbol, value: mine, token: "--gold"}, {key: "spy", label: "SPY", value: theirs, token: "--spy"}]} /> : <span />}
      <div className="step-buttons"><button className="button quiet-button" disabled={step === 0} onClick={() => { setPlaying(false); go(step - 1); }}>Back</button><button className="button" disabled={step === rows.length - 1} onClick={() => { setPlaying(false); go(step + 1); }}>Next event</button></div></div>
    <ol className="rail-steps" ref={rail}>{rows.map((r, k) => <li key={k} className={k < step ? "past" : ""}><button aria-current={k === step ? "step" : undefined} onClick={() => { setPlaying(false); go(k); }}>{r.title}<small>{day(r.date)}</small></button></li>)}</ol></>;
}

// ---------- is it holding up ----------
const moved = v => plural(num(v * 100, 0), "point").replace(/^−1 points$/, "−1 point").replace(/^1 points$/, "1 point");
function Holding2({t}) {
  const need = needed(t), [ref, width] = useWidth(360), start = t.assessment.probability, points = [{d: t.session, p: start}, ...(t.updates || []).map(u => ({d: u.session, p: u.probability})), ...(t.now ? [{d: t.now.session, p: t.now.probability}] : [])];
  if (!t.now && !(t.updates || []).length) return <><p className="lead small">MiDAS keeps re-judging an idea only while a fund holds it.</p><p className="note">At the decision it had {share(start)} confidence in this one.</p></>;
  const now = points.at(-1).p, move = now - start, T = points.map(p => +new Date(p.d)), low = Math.min(need - .15, ...points.map(p => p.p)) - .05, high = Math.max(need + .1, ...points.map(p => p.p)) + .05, H = 128;
  const x = i => 6 + (T[i] - T[0]) / (T.at(-1) - T[0] || 1) * (width - 12), y = v => 8 + (high - v) / (high - low) * (H - 16);
  const learned = t.now?.from_learning, news = t.now?.from_developments;
  return <div ref={ref}><p className="lead small">{t.main?.exit ? Math.abs(move) < .02 ? "Yes. It ended about where it started." : move > 0 ? "Yes. It ended stronger than it started." : "Not fully. It had weakened by the time it was sold." : Math.abs(move) < .02 ? "Yes. Nothing since has changed it much." : move > 0 ? "Yes, and it is stronger than at the start." : now >= need - .15 ? "Partly. It is weaker than at the start." : "No. MiDAS would not make this case today."}</p>
    <svg width={width} height={H} role="img" aria-label={`Confidence went from ${share(start)} to ${share(now)}. It needed ${share(need)} to buy.`} className="holding-chart"><path className="need" d={`M0 ${y(need)}H${width}`} /><text x="0" y={y(need) + 17}>{share(need)} needed to buy</text><path className="walk" d={points.map((p, i) => i ? `H${x(i).toFixed(1)}V${y(p.p).toFixed(1)}` : `M${x(0)} ${y(p.p)}`).join("")} />{points.map((p, i) => <circle key={i} cx={x(i)} cy={y(p.p)} r={i === points.length - 1 ? 5 : 3.5} />)}</svg>
    <p className="from-to"><b>{share(start)}</b> at the decision, <b>{share(now)}</b> on {day(points.at(-1).d)}</p>
    {t.now && <ul className="split-why"><li><span>New events at the company</span><b className={tone(Math.abs(news) < .005 ? 0 : news)}>{Math.abs(news) < .005 ? "No change" : moved(news)}</b></li><li><span>What MiDAS learned elsewhere</span><b className={tone(Math.abs(learned) < .005 ? 0 : learned)}>{Math.abs(learned) < .005 ? "No change" : moved(learned)}</b></li></ul>}</div>;
}
function Position({t, m, spy}) {
  const p = t.main || (t.position ? {cost: t.position.basis, value: t.position.value, entry_session: t.position.opened} : null);
  if (!p) return <div className="position"><p className="muted">{t.fills?.length ? "The model's own test book has closed this." : "Your fund does not hold this."}</p><p className="lead small">{t.verdict === "watching" ? "MiDAS records this kind of event to learn from it. It does not trade on it." : t.verdict === "candidate" ? "It passed every test. The limits on size or industry decide the rest." : `MiDAS passed on it. ${t.why_not?.[0] || ""}`}</p>{finite(t.relative_return) && <p>Against SPY while held: <b className={tone(t.relative_return)}>{pct(t.relative_return, 1)}</b></p>}</div>;
  const worth = t.main?.exit ? t.main.exit.value : p.value, a = spy?.dates.indexOf(p.entry_session) ?? -1, endAt = t.main?.exit ? spy?.dates.indexOf(t.main.exit.session) : spy ? spy.dates.length - 1 : -1;
  const gain = worth / p.cost - 1, other = a >= 0 && endAt >= 0 ? (t.main?.exit ? spy.open[endAt] : spy.close[endAt]) / spy.open[a] - 1 : null;
  return <div className="position"><p className="muted">{t.main ? "Your fund" : "The model's own test book, not your fund,"} invested {usd(p.cost, 0)}. {t.main?.exit ? "It sold for" : "It is now worth"}</p><p className="worth"><Roll text={usd(worth, 0)} /><span className={tone(gain)}>{pct(gain, 1)}</span></p>
    <Versus rows={[{key: "own", label: t.symbol, value: gain, token: "--gold"}, {key: "spy", label: <Term name="spy">SPY</Term>, value: other, token: "--spy"}]} />
    <p className="note">Bought {day(p.entry_session, true)}. {t.main ? t.main.exit ? String(t.main.exit.reason || "Sold").replace(/\.$/, "") + "." : t.main.rule : "It closes after 20 sessions at the latest."}</p>
    {t.main?.strategy === "event-points-v1" && <p className="note">Your fund bought this under its old rules, which gave this {t.main.score} points. The model it uses now {t.assessment.probability >= needed(t) && !t.why_not?.length ? "agreed" : "would have passed"}, at {share(t.assessment.probability)} confidence.</p>}</div>;
}
function Weighing({t}) {
  const a = t.assessment, rows = [...a.contributions.map(c => ({label: c.label, note: c.meaning, bp: c.contribution_bp, math: finite(c.value) ? `${num(c.value)} × ${bp(c.belief_bp)}` : "Not measured"})), ...(a.relations || []).filter(r => Math.abs(r.estimate_bp) >= .5).map(r => ({label: r.label, note: r.held_back ? "Held back until it is proven." : r.meaning, bp: r.counted_bp, math: r.held_back ? `estimate ${bp(r.estimate_bp)}, counted 0` : bp(r.estimate_bp)}))], scale = Math.max(40, ...rows.map(r => Math.abs(r.bp || 0)));
  return <ul className="weighing">{rows.map((r, i) => <li key={i}><span><b>{r.label}</b><small>{r.note}</small><Depth from="math"><small className="formula">{r.math}</small></Depth></span><span className="weigh-bar" aria-hidden="true">{finite(r.bp) && <i className={r.bp < 0 ? "neg" : ""} style={{"--w": Math.abs(r.bp) / scale}} />}</span><b>{finite(r.bp) ? bp(r.bp) : "Unknown"}</b></li>)}<li className="total"><span><b>Expected gain over SPY in 20 days</b><small>100 bp is 1%.</small></span><span /><b>{bp(a.edge_bp)}</b></li></ul>;
}
function Thesis({id}) {
  const {go} = useApp(), {data: t, error, loading} = useResource(`/api/v5/thesis/${encodeURIComponent(id)}`), market = useResource(t?.has_chart ? `/api/v5/market/${t.symbol}` : null), spy = useResource("/api/v5/market/SPY");
  const back = <button className="back" onClick={() => go("alt")}>Alternative Data</button>;
  if (!t) return <div className="deck"><section className="hero">{back}{loading ? <p className="pulse">Opening the idea</p> : <><h1>This idea could not be opened.</h1><p className="lead">{error === "Not recorded yet" ? "It is not in the record." : error}</p></>}</section></div>;
  const a = t.assessment, m = market.data, url = safeSourceURL(t.url), lines = t.story.split(/(?<=\.)\s+(?=[A-Z0-9])/), verdict = [...new Set(lines)].filter(l => /MiDAS|Past cases|Together|Early cases|counts once/.test(l)), told = lines.filter(l => !verdict.includes(l));
  const lag = t.invalidation.find(r => r.key === "lag"), ahead = m && spy.data && t.main && !t.main.exit ? (() => { const i = m.dates.indexOf(t.main.entry_session), j = spy.data.dates.indexOf(t.main.entry_session); return i < 0 || j < 0 ? null : m.close.at(-1) / m.open[i] - spy.data.close.at(-1) / spy.data.open[j]; })() : null;
  return <article className="deck">
    <section className="hero thesis-hero"><div>{back}<p className="ticker">{t.symbol}<span>{SOURCE[t.source]}, {day(t.session, true)}{t.main && TRACK[a.track] ? `, ${TRACK[a.track].replace("a small", "small")}` : ""}</span></p><h1>{told.slice(0, 3).join(" ")}</h1>{verdict.length > 0 && <p className="lead">{verdict.join(" ")}</p>}{t.owners?.length > 0 && <p className="note">Filed by {t.owners.join(", ")}.</p>}{t.excerpt && <blockquote><p>{t.excerpt}</p><cite>The owner's stated purpose, from the filing</cite></blockquote>}</div><Position t={t} m={m} spy={spy.data} /></section>
    <div className="cells three">
      <Cell title="Why it looked worth buying"><ul className="reasons">{[...a.contributions].filter(c => (c.contribution_bp || 0) >= 1).sort((x, y) => y.contribution_bp - x.contribution_bp).slice(0, 3).map(c => <li key={c.key}><b>{c.label}</b><p>{c.meaning}</p></li>)}{!a.contributions.some(c => (c.contribution_bp || 0) >= 1) && <li><p>Nothing measured argued for buying.</p></li>}<li><b>Is it already in the price?</b><p>{t.pricing}</p></li></ul></Cell>
      <Cell title="What would prove it wrong"><ul className="reasons">{t.invalidation.map(r => <li key={r.key}><b>{{lag: "It falls behind SPY", distress: "Bad news from the company", reasoning: "The reasoning weakens", time: "Time runs out"}[r.key]}</b><p>{r.text}{r.key === "lag" && finite(ahead) ? ` It is ${share(Math.abs(ahead), 1)} ${ahead < 0 ? "behind" : "ahead"} now.` : ""}</p></li>)}</ul>{t.main?.strategy === "event-points-v1" && lag && <p className="note">It was bought under the old rules, so it is also sold after 28 days.</p>}</Cell>
      <Cell title={t.main?.exit ? "Did the reasoning hold up?" : "Is the reasoning holding up?"}><Holding2 t={t} /></Cell></div>
    <Cell title="How the pieces fit together" note="Two good signs are not twice the evidence. MiDAS checks if they are separate news, and if that pairing has ever mattered." className="sunken"><Connections t={t} /></Cell>
    <Cell title="How the story unfolded" note="Step through what was known, and when.">{m ? <Timeline key={t.id} t={t} m={m} spy={spy.data} /> : <Quiet>{market.loading && t.has_chart ? <span className="pulse">Loading prices</span> : `No price chart was saved for ${t.symbol}.`}</Quiet>}</Cell>
    <Cell title="What MiDAS knows, and how sure it is"><Groups t={t} /></Cell>
    <Cell title="Go deeper"><details className="deep"><summary>How each fact was weighed</summary><Weighing t={t} /></details>
      <details className="deep"><summary>Does the gain cover the cost?</summary><EdgeDistribution edge={a.edge_bp} sd={a.uncertainty_bp} cost={a.cost_bp} probability={a.probability} needed={needed(t)} /><p>The shaded area is the confidence, {share(a.probability)}. {TRACK[a.track] ? `It needed ${share(needed(t))} for ${TRACK[a.track]}.` : "It needed 70% for a full position."} It is about the average of many ideas like this one, not a promise about {t.symbol}.</p><p className="formula">P(gain &gt; cost) = Φ(({num(a.edge_bp, 1)} − {a.cost_bp}) / {num(a.uncertainty_bp, 1)}) = {num(a.probability, 3)}</p></details>
      <details className="deep"><summary>Every test it had to pass</summary><ul className="conditions">{a.gates.map((g, i) => <li key={g.key}><Check passed={g.passed} delay={i * 60} /><span>{g.text}</span></li>)}</ul></details>
      <details className="deep"><summary>Results and records</summary>{Object.keys(t.outcomes || {}).length > 0 && <ul className="outcomes">{Object.entries(t.outcomes).sort((x, y) => x[0] - y[0]).map(([h, v]) => <li key={h}><span>{plural(Number(h), "day")} later, against SPY</span><b className={tone(v)}>{pct(v, 1)}</b></li>)}</ul>}<p><Evidence kind="live" /> Written once on {day(t.recorded_at, true)} and never edited. Version {t.version}, digest {t.digest}.</p>{url && <p><a href={url} target="_blank" rel="noreferrer">Read the original filing</a></p>}</details></Cell>
  </article>;
}

// ---------- the fund ----------
const NOT = {already_held: "The fund already owns it", position_limit: "The fund already holds as many as it may", test_limit: "Enough small tests are running", source_limit: "Enough tests from this source are running", group_limit: "Enough money is in this industry", size_too_small: "Too little room was left"};
const FILTERS = {all: () => true, bought: c => ["open", "ordered", "closed"].includes(c.status), pairs: c => c.partners?.length > 0, passed: c => c.verdict !== "candidate"};
function Feed({rows, mine}) {
  const {go} = useApp(), [filter, setFilter] = useState("all"), [query, setQuery] = useState(""), [limit, setLimit] = useState(6);
  const shown = rows.filter(FILTERS[filter]).filter(c => `${c.symbol} ${c.title} ${SOURCE[c.source]}`.toLowerCase().includes(query.trim().toLowerCase()));
  return <><div className="feed-tools"><Segments small label="Show" value={filter} onChange={v => { setFilter(v); setLimit(6); }} options={[{value: "all", label: "All"}, {value: "bought", label: "Bought"}, {value: "pairs", label: "More than one sign"}, {value: "passed", label: "Passed"}]} /><label className="search"><span className="sr">Search events</span><input type="search" placeholder="Company or event" value={query} onChange={e => setQuery(e.target.value)} /></label></div>
    <p className="feed-head" aria-hidden="true"><span>Seen</span><span>What happened</span><span>Confidence</span><span>Decision</span></p><ul className="feed">{shown.slice(0, limit).map(c => <li key={c.id}><button onClick={() => go("alt", c.id)}><time>{day(c.session)}</time><span className="feed-main"><b>{c.symbol}</b> {about(c.symbol, c.title)}.{mine.has(c.id) && <small className="mine">In your fund</small>}{c.partners?.length > 0 && <small>Seen with: {c.partners.map(p => (SOURCE[p] || p).toLowerCase()).join(", ")}</small>}</span><span className="feed-chance"><Chance value={c.probability} need={needed(c)} small />{share(c.probability)}</span><span className={`feed-state ${c.verdict}`}>{{open: "Bought", ordered: "Will buy", closed: "Bought, sold", candidate: "Cleared", watching: c.verdict === "rejected" ? "Passed" : "Only watches"}[c.status]}</span></button></li>)}</ul>
    {!shown.length && <Quiet>Nothing matches.</Quiet>}{shown.length > limit && <button className="more" onClick={() => setLimit(limit + 24)}>Show more</button>}</>;
}
function CheckNow() {
  const [asking, setAsking] = useState(null);
  async function check() {
    setAsking("Asking the engine");
    try { const r = await fetch("/api/funds/check", {method: "POST", headers: {"X-Midas-Fund-Check": "1"}, cache: "no-store"}); if (!r.ok) throw 0; setAsking("Requested. New events appear once the job records them."); }
    catch { setAsking("The request was not accepted. The lab's System page shows which source is down."); }
  }
  return <span className="check-now">{asking && <small role="status">{asking}</small>}<button className="button quiet-button" onClick={check} disabled={asking === "Asking the engine"}>Check for new events</button></span>;
}
export default function Alt({id, v5, legacy}) {
  const f = legacy?.experimental_funds, fund = f?.alternative, spy = f?.benchmarks?.["alternative-benchmark-v1"], rows = useMemo(() => owned(fund, spy), [fund, spy]), living = useMemo(() => watched(v5), [v5]), moves = useMemo(() => decisions(legacy, v5, 200).filter(m => m.fund === "alt"), [legacy, v5]);
  const recent = v5?.thesis?.recent || [], main = v5?.funds?.alternative, orders = orderWords(main), race = useMemo(() => fund ? soloRace("alt", fund, spy) : null, [fund, spy]), {data: d, loading} = useResource("/api/v5/signals");
  const close = recent.filter(c => c.verdict === "candidate" && c.decision && !["buy_planned", "already_held"].includes(c.decision)).filter((c, i, all) => all.findIndex(x => x.symbol === c.symbol) === i).slice(0, 3);
  const limits = d?.limits, steps = [["Collect", "Every day it reads new public records about companies: insider purchases, contracts, lawmakers' trades and company reports."], ["Connect", "It looks for other records at the same company, and checks if they are separate facts or the same news twice."], ["Judge", "It estimates how much ideas like this have gained over SPY, and how sure it is. A good story counts for nothing without past results."], ["Buy", limits ? `Above ${share(limits.full)} confidence it takes a full position. Above ${share(limits.explore)} it takes a small test of ${share(limits.size)}.` : "The surer it is, the more it buys."], ["Learn", "Every idea is followed for a month, bought or not. The results change what it trusts next."]];
  if (id) return <Thesis key={id} id={id} />;
  return <div className="deck"><FundHero k="alt" ledger={fund} benchmark={spy} race={race} moves={moves} question="It reads public records about companies and asks if any of them say something useful about the share price." steps={steps} />
    <div className="cells two"><Cell title="What it owns, and why">{rows.length ? <ul className="holdings">{rows.map(p => { const t = living.get(`${p.symbol}:${p.since}`), now = t?.now?.probability ?? t?.probability, test = t?.track && t.track !== "full"; return <Holding key={p.symbol} symbol={p.symbol} why={<>{t ? about(p.symbol, t.title).replace(/^./, c => c.toUpperCase()) : p.reason.title || "No reason was stored"}.{test && <> <small className="mine">{t.track === "large_insider" ? "Large purchase test" : "Small test"}</small></>}{finite(now) && <span className="was-now"><Chance value={now} need={t ? needed(t) : .7} small />{share(t.probability)} sure at the start, {share(now)} now</span>}</>} {...p} page={t ? "alt" : null} id={t?.id} />; })}</ul> : <Quiet>{fund ? "Nothing right now. It is waiting in cash until an idea clears the bar." : "What it owns cannot be shown until the fund record can be read."}</Quiet>}{fund && <p className="cash-line"><span>Cash</span>{share(fund.cash / fund.equity)} of the fund, {usd(fund.cash, 0)}</p>}</Cell>
      <Cell title="What it is doing next">{orders.length ? <ul className="next-list">{orders.map(o => <li key={o.symbol}><b>{o.verb} {o.symbol}</b><span>{o.reason?.title || "At the next open"}</span></li>)}</ul> : <p className="lead small">No trades planned for the next open.</p>}
        {close.length > 0 && <><h3>Good enough, but not bought</h3><ul className="next-list">{close.map(c => <li key={c.id}><b>{c.symbol}</b><span>{NOT[c.decision] || "It did not fit the fund's limits"}</span></li>)}</ul></>}<h3>What changed lately</h3>{moves.length ? <Moves rows={moves.slice(0, 4)} /> : <Quiet>{fund ? "No trades recorded yet." : "Not available right now."}</Quiet>}</Cell></div>
    {d ? <><Web data={d.connections} /><Large data={d} /><Learning data={d} /><Sources rows={d.sources} /></> : <Cell title="How the pieces connect">{loading ? <p className="pulse">Reading the records</p> : <Quiet>The records could not be read right now.</Quiet>}</Cell>}
    <FundRules fund={v5?.funds?.alternative} />
    <Cell title="Everything it read" note="Every event is judged the same way, bought or not, and its result is kept. That is how MiDAS learns which signs matter." action={<CheckNow />}>{recent.length ? <Feed rows={recent} mine={new Set((v5.thesis.main || []).map(t => t.id))} /> : <Quiet>Events appear after the first daily session following release.</Quiet>}</Cell>
  </div>;
}
