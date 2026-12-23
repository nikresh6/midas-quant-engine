"use client";
import {useMemo, useRef, useState} from "react";
import {ETF_NAMES, about, day, decisions, etfReason, finite, fundRace, owned, pct, share, tone, usd, watched} from "../../lib/v5.mjs";
import Stage, {fade, narrow} from "./stage";
import {Cell, Term, Trail} from "./parts";
import {SinceSwitch} from "./fund";
import {Quiet, Roll, Segments, useApp} from "./ui";

const LINES = {alt: ["Alt data fund", "gold"], etf: ["ETF fund", "ink"], spy: ["SPY", "spy"]};
const TOKEN = {alt: "--gold", etf: "--ivory", spy: "--spy"};
export const VERB = {Bought: "acted", Sold: "acted", Added: "acted", Trimmed: "acted", Stronger: "up", Weaker: "down", News: ""};
const cash = l => l && finite(l.cash) && finite(l.equity) ? l.cash / l.equity : null;

function Race({race, moves}) {
  const {go} = useApp(), [range, setRange] = useState(0), [focus, setFocus] = useState(null), [tip, setTip] = useState(null), near = useRef(null);
  const marks = useMemo(() => moves.filter(m => m.verb === "Bought" || m.verb === "Sold").map(m => ({...m, i: race.dates.indexOf(m.date)})).filter(m => m.i >= 0 && finite(race.values[m.fund][m.i])), [race, moves]);
  const n = race.dates.length, from = range ? Math.max(0, n - 1 - range) : 0;
  const options = {
    dates: race.dates, right: narrow() ? 10 : 116, top: 18, bare: true, bleed: 9, range: (a, b) => ["alt", "etf", "spy"].flatMap(k => race.values[k].slice(a, b + 1)),
    paint(c, g, C) {
      const y = c.Y(10000); g.strokeStyle = C.edge; g.lineWidth = 1; g.setLineDash([2, 5]); g.beginPath(); g.moveTo(0, y); g.lineTo(c.W, y); g.stroke(); g.setLineDash([]);
      // Shade the lead over SPY, or the shortfall, for the fund in focus.
      const k = focus && focus !== "spy" ? focus : "alt", A = race.values[k], S = race.values.spy;
      for (const [ahead, color] of [[true, k === "alt" ? C.gold : C.ink], [false, C.down]]) {
        g.fillStyle = fade(color, ahead ? .16 : .1);
        const side = i => [A[i], A[i - 1], S[i], S[i - 1]].every(finite) && (A[i] + A[i - 1] >= S[i] + S[i - 1]) === ahead;
        for (let i = Math.max(1, Math.ceil(c.a)); i <= c.last(); i++) { if (!side(i)) continue; const s = i - 1; while (i < c.last() && side(i + 1)) i++; g.beginPath(); g.moveTo(c.X(s), c.Y(A[s])); for (let q = s + 1; q <= i; q++) g.lineTo(c.X(q), c.Y(A[q])); for (let q = i; q >= s; q--) g.lineTo(c.X(q), c.Y(S[q])); g.fill(); }
      }
      for (const k of ["spy", "etf", "alt"]) { g.globalAlpha = focus && focus !== k ? .2 : 1; c.line(race.values[k], C[LINES[k][1]], k === "spy" ? 1.8 : 2.4, k === "spy" ? [5, 6] : [], {glow: k === "alt" ? 14 : 0}); }
      for (const m of marks) { if (m.i < c.a) continue; const on = near.current?.key === m.key; g.globalAlpha = focus && focus !== m.fund ? .2 : 1; g.beginPath(); g.arc(c.X(m.i), c.Y(race.values[m.fund][m.i]), on ? 7 : 3.6, 0, 7); g.fillStyle = on || m.verb === "Bought" ? C[LINES[m.fund][1]] : C.bg; g.strokeStyle = C[LINES[m.fund][1]]; g.lineWidth = 2; g.fill(); g.stroke(); }
      g.globalAlpha = 1;
    },
    after(c, g, C) {
      if (c.reveal < 1 || narrow()) return;
      const ends = Object.keys(LINES).map(k => ({k, y: c.Y(race.last[k])})).sort((a, b) => a.y - b.y);
      for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 20);
      for (const {k, y} of ends) c.text(LINES[k][0], c.W + 14, y, C[LINES[k][1]], "left", 14, 500);
    },
    onHover(i, c) {
      near.current = null;
      if (i === null) { setTip(null); return; }
      if (finite(c.mx)) { let best = 24; for (const m of marks) { if (m.i < c.a) continue; const q = Math.hypot(c.X(m.i) - c.mx, (c.Y(race.values[m.fund][m.i]) - c.my) * .6); if (q < best) { best = q; near.current = m; } } }
      const at = near.current ? near.current.i : i, x = c.X(at);
      setTip({i: at, m: near.current, left: x + 300 > c.W ? Math.max(0, x - 288) : x + 18});
    },
    onClick() { const m = near.current; if (m?.ref) go(m.ref.page, m.ref.id); }};
  return <><div className="race-head"><ul className="reads">{Object.entries(LINES).map(([k, [name]]) => <li key={k} onPointerEnter={() => setFocus(k)} onPointerLeave={() => setFocus(null)}>
      <span className="read-name"><i className={`swatch ${k === "spy" ? "dash" : ""}`} style={{color: `var(${TOKEN[k]})`}} />{name}</span><Roll className="read-value" text={usd(race.last[k], 0)} /><span className={`read-change ${tone(race.last[k] / 1e4 - 1)}`}>{pct(race.last[k] / 1e4 - 1, 1)}</span></li>)}</ul>
      {n > 30 && <Segments small label="Time range" value={range} onChange={setRange} options={[{value: 21, label: "1 month"}, ...(n > 70 ? [{value: 63, label: "3 months"}] : []), {value: 0, label: "Since start"}]} />}</div>
    <div className="race"><Stage reveal options={options} from={from} label={`Value of the alt data fund, the ETF fund and the same money in SPY since ${day(race.base, true)}. Latest ${usd(race.last.alt, 0)}, ${usd(race.last.etf, 0)} and ${usd(race.last.spy, 0)}.`} />
      {tip && <div className="tip" style={{left: tip.left}} aria-live="polite">{tip.m ? <><b>{tip.m.verb} {tip.m.symbol}</b><p>{tip.m.text}</p><small>{day(tip.m.date)}, {LINES[tip.m.fund][0]}{tip.m.ref ? ". Click to open" : ""}</small></> : <><b>{day(race.dates[tip.i], true)}</b>{Object.keys(LINES).map(k => <span key={k} className="tip-row"><i className={`swatch ${k === "spy" ? "dash" : ""}`} style={{color: `var(${TOKEN[k]})`}} />{LINES[k][0]}<b>{finite(race.values[k][tip.i]) ? usd(race.values[k][tip.i], 0) : "No value"}</b></span>)}</>}</div>}</div>
    <p className="hint">Dots mark a new position or a full sale. Filled is a buy, hollow is a sale. The shading shows the gap between the {focus === "etf" ? "ETF" : "alt data"} fund and SPY.</p></>;
}

export function Holding({symbol, name, why, value, gain, spy, page, id, trail, stale}) {
  const {go} = useApp(), Tag = page ? "button" : "div";
  return <li><Tag className="holding" onClick={page ? () => go(page, id) : undefined}>
    <span className="holding-main"><b>{symbol}</b>{name && <i>{name}</i>}<span>{why}</span></span>{trail ? <Trail values={trail} /> : <span />}
    <span className="holding-value"><b>{finite(value) ? usd(value, 0) : "No price"}</b>{finite(gain) && <span className={tone(gain)}>{pct(gain, 1)}</span>}{finite(spy) && <small>SPY {pct(spy, 1)}</small>}{stale && <small>Last known price</small>}</span></Tag></li>;
}
export function Moves({rows}) {
  const {go} = useApp();
  return <ol className="moves">{rows.map(m => { const Tag = m.ref ? "button" : "div"; return <li key={m.key}><Tag onClick={m.ref ? () => go(m.ref.page, m.ref.id) : undefined}><time>{day(m.date)}</time><b className={`verb ${VERB[m.verb]}`}>{m.verb}</b><span><b>{m.symbol}</b> {m.text}</span></Tag></li>; })}</ol>;
}
export const etfWhy = p => finite(p.weight) ? `${share(p.weight)} of the fund. Its share depends on how much its price swings.` : etfReason(p.reason);
const moving = (v5, k) => !v5?.waiting || !(k in v5.waiting) ? "" : v5.waiting[k] === "waiting_for_complete_prices" ? "Its new strategy waits until every holding has a trusted price." : "It moves to its new strategy at the next completed close.";
export const planned = l => Object.entries(l?.pending || {});

export default function Home({v5, legacy}) {
  const {go} = useApp(), f = legacy?.experimental_funds, race = useMemo(() => fundRace(legacy), [legacy]), moves = useMemo(() => decisions(legacy, v5), [legacy, v5]);
  const spy = f?.benchmarks?.["alternative-benchmark-v1"], alt = useMemo(() => owned(f?.alternative, spy), [f, spy]), etf = useMemo(() => owned(f?.quant, spy), [f, spy]), living = useMemo(() => watched(v5), [v5]);
  const words = v => `${v < 0 ? "down" : "up"} ${usd(Math.abs(v), 0)}`;
  const latest = moves.find(m => ["Stronger", "Weaker", "News"].includes(m.verb)), adaptive = v5?.etf?.portfolios?.["adaptive-etf-v5"], waiting = [...planned(f?.alternative), ...planned(f?.quant)];
  return <div className="deck">
    <section className="hero">{race ? <><h1>Your two funds are {words(race.funds)}. <span>The same money in <Term name="spy">SPY</Term> would be {words(race.spy)}.</span></h1><Race race={race} moves={moves} /></>
      : <><h1>{f ? "Your two funds have just started." : "The fund record could not be read."}</h1><p className="lead">{f ? "The comparison with SPY appears after two recorded closes." : "Nothing is estimated while it is away. The saved history is not affected."}</p></>}</section>
    <div className="cells two">
      <Cell title="Alt data fund" note={v5?.funds?.alternative ? "Learns from public filings and contracts. It buys only when the odds clear 70%." : `Reads public filings and contracts, then backs a few companies. ${moving(v5, "alternative")}`} action={<button className="more" onClick={() => go("alt")}>Open fund</button>}>
        {alt.length ? <ul className="holdings">{alt.map(p => { const t = living.get(`${p.symbol}:${p.since}`); return <Holding key={p.symbol} symbol={p.symbol} why={t?.title ? about(p.symbol, t.title) + "." : p.reason.title || "No reason was stored."} {...p} page={t ? "alt" : null} id={t?.id} />; })}</ul> : <Quiet>{f?.alternative ? v5?.funds?.alternative ? "It owns nothing. No idea has cleared its 70% bar, so it waits in cash." : "It owns nothing. No company has met its rules." : "What it owns cannot be shown until the fund record can be read."}</Quiet>}
        {finite(cash(f?.alternative)) && <p className="cash-line"><span>Cash</span>{share(cash(f.alternative))} of the fund, {usd(f.alternative.cash, 0)}</p>}</Cell>
      <Cell title="ETF fund" note={v5?.funds?.quant ? "Holds five markets, less of whatever swings more." : `Looks for past markets like today's, then follows what worked. ${moving(v5, "quant")}`} action={<button className="more" onClick={() => go("etfs")}>Open fund</button>}>
        {etf.length ? <ul className="holdings">{etf.map(p => <Holding key={p.symbol} {...p} name={ETF_NAMES[p.symbol]} why={etfWhy(p)} trail={v5?.etf?.trails?.[p.symbol]?.slice(-40)} page="etfs" id={p.symbol} />)}</ul> : <Quiet>{f?.quant ? v5?.funds?.quant ? "It owns nothing. Its first orders fill at the next open." : "It owns nothing. After markets like today's, no simple rule paid enough to act." : "What it owns cannot be shown until the fund record can be read."}</Quiet>}
        {finite(cash(f?.quant)) && <p className="cash-line"><span>Cash</span>{share(cash(f.quant))} of the fund, {usd(f.quant.cash, 0)}</p>}</Cell>
    </div>
    <SinceSwitch v5={v5} />
    <div className="cells wide">
      <Cell title="Recent decisions">{moves.length ? <Moves rows={moves.slice(0, 7)} /> : <Quiet>{f ? "No trades recorded yet." : "Not available right now."}</Quiet>}{waiting.length > 0 && <p className="cash-line"><span>Next open</span>{waiting.map(([s, p]) => `${p.side === "buy" ? p.now > .0005 ? "Add to" : "Buy" : p.target > .0005 ? "Trim" : "Sell"} ${s}`).join(", ")}</p>}</Cell>
      <Cell title="Worth learning today"><button className="lesson-card" onClick={() => go("learn", "together")}><Two /><b>Do two good signs beat one?</b><p>{latest ? `${latest.symbol} just had new information on ${day(latest.date)}. ` : ""}Sometimes two signs are the same news twice. See how MiDAS tells the difference.</p></button>
        {adaptive && <button className="lab-line" onClick={() => go("lab", "experiments")}><b>Running beside your funds</b><span>The old rules, the plain rivals and a same-day trading trial keep their own $10,000. They show whether your funds' strategies are worth it.</span></button>}</Cell>
    </div></div>;
}
const Two = () => <svg viewBox="0 0 320 96" aria-hidden="true" className="two-art"><g fill="none" strokeWidth="2"><circle cx="48" cy="48" r="26" stroke="var(--gold)" /><circle cx="78" cy="48" r="26" stroke="var(--ivory-3)" /><path d="M150 20v56" stroke="var(--line)" /><circle cx="210" cy="48" r="26" stroke="var(--gold)" /><circle cx="276" cy="48" r="26" stroke="var(--gold)" strokeDasharray="4 6" /><path d="M236 48h14" stroke="var(--ivory-3)" strokeDasharray="2 5" /></g></svg>;
