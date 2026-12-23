"use client";
import {useMemo, useRef, useState} from "react";
import {FUNDS, FUND_PAGE, day, finite, pct, tone, usd} from "../../lib/v5.mjs";
import Stage, {fade, narrow} from "./stage";
import {Roll, Segments, useApp} from "./ui";

/** Funds against the same money in SPY, from recorded closes. Dots are the funds' own trades. */
export default function Race({race, moves = [], solo}) {
  const {go} = useApp(), [range, setRange] = useState(0), [focus, setFocus] = useState(null), [tip, setTip] = useState(null), near = useRef(null);
  const keys = Object.keys(FUNDS).filter(k => race.values[k]), funds = keys.filter(k => k !== "spy"), chosen = solo || (focus && focus !== "spy" ? focus : null);
  const marks = useMemo(() => moves.filter(m => ["Bought", "Sold"].includes(m.verb) && race.values[m.fund]).map(m => ({...m, i: race.dates.indexOf(m.date)})).filter(m => m.i >= 0 && finite(race.values[m.fund][m.i])), [race, moves]);
  const n = race.dates.length, from = range ? Math.max(0, n - 1 - range) : 0, faint = k => focus && focus !== k ? .18 : 1;
  const options = {
    dates: race.dates, right: narrow() ? 10 : 126, top: 18, bare: true, bleed: 9, range: (a, b) => keys.flatMap(k => race.values[k].slice(a, b + 1)),
    paint(c, g, C) {
      const y = c.Y(10000); g.strokeStyle = C.edge; g.lineWidth = 1; g.setLineDash([2, 5]); g.beginPath(); g.moveTo(0, y); g.lineTo(c.W, y); g.stroke(); g.setLineDash([]);
      // Shade the lead over SPY, or the shortfall, for the fund in focus.
      if (chosen) { const A = race.values[chosen], S = race.values.spy;
        for (const [ahead, color] of [[true, C[FUNDS[chosen].ink]], [false, C.down]]) {
          g.fillStyle = fade(color, ahead ? .16 : .1);
          const side = i => [A[i], A[i - 1], S[i], S[i - 1]].every(finite) && (A[i] + A[i - 1] >= S[i] + S[i - 1]) === ahead;
          for (let i = Math.max(1, Math.ceil(c.a)); i <= c.last(); i++) { if (!side(i)) continue; const s = i - 1; while (i < c.last() && side(i + 1)) i++; g.beginPath(); g.moveTo(c.X(s), c.Y(A[s])); for (let q = s + 1; q <= i; q++) g.lineTo(c.X(q), c.Y(A[q])); for (let q = i; q >= s; q--) g.lineTo(c.X(q), c.Y(S[q])); g.fill(); }
        } }
      for (const k of [...keys].reverse()) { const ink = C[FUNDS[k].ink]; g.globalAlpha = faint(k); c.line(race.values[k], ink, k === "spy" ? 1.8 : 2.4, k === "spy" ? [5, 6] : [], {glow: solo === k || !solo && k === "alt" ? 14 : 0});
        const first = race.values[k].findIndex(finite); if (first > 0 && first >= c.a) { g.beginPath(); g.arc(c.X(first), c.Y(race.values[k][first]), 4, 0, 7); g.fillStyle = ink; g.fill(); } }
      for (const m of marks) { if (m.i < c.a) continue; const on = near.current?.key === m.key, ink = C[FUNDS[m.fund].ink]; g.globalAlpha = faint(m.fund); g.beginPath(); g.arc(c.X(m.i), c.Y(race.values[m.fund][m.i]), on ? 7 : 3.4, 0, 7); g.fillStyle = on || m.verb === "Bought" ? ink : C.bg; g.strokeStyle = ink; g.lineWidth = 2; g.fill(); g.stroke(); }
      g.globalAlpha = 1;
    },
    after(c, g, C) {
      if (c.reveal < 1 || narrow()) return;
      const ends = keys.map(k => ({k, y: c.Y(race.last[k])})).sort((a, b) => a.y - b.y);
      for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 20);
      const over = ends.at(-1).y - (c.H - c.bot); if (over > 0) for (const e of ends) e.y -= over;
      for (const {k, y} of ends) c.text(FUNDS[k].label, c.W + 14, y, C[FUNDS[k].ink], "left", 14, 500);
    },
    onHover(i, c) {
      near.current = null;
      if (i === null) { setTip(null); return; }
      if (finite(c.mx)) { let best = 24; for (const m of marks) { if (m.i < c.a) continue; const q = Math.hypot(c.X(m.i) - c.mx, (c.Y(race.values[m.fund][m.i]) - c.my) * .6); if (q < best) { best = q; near.current = m; } } }
      const at = near.current ? near.current.i : i, x = c.X(at);
      setTip({i: at, m: near.current, left: x + 300 > c.W ? Math.max(0, x - 288) : x + 18});
    },
    onClick() { const m = near.current; if (m?.ref) go(m.ref.page, m.ref.id); }};
  const sample = k => <i className={`swatch ${k === "spy" ? "dash" : ""}`} style={{color: `var(${FUNDS[k].token})`}} />;
  return <><div className="race-head"><ul className="reads">{keys.map(k => { const Tag = !solo && k !== "spy" ? "button" : "div"; return <li key={k} onPointerEnter={() => !solo && setFocus(k)} onPointerLeave={() => setFocus(null)}><Tag onClick={Tag === "button" ? () => go(FUND_PAGE[k]) : undefined}>
      <span className="read-name">{sample(k)}{solo && k === "spy" ? "Same money in SPY" : FUNDS[k].label}</span><Roll className="read-value" text={usd(race.last[k], 0)} /><span className={`read-change ${tone(race.last[k] / 1e4 - 1)}`}>{pct(race.last[k] / 1e4 - 1, 1)}</span></Tag></li>; })}</ul>
      {n > 30 && <Segments small label="Time range" value={range} onChange={setRange} options={[{value: 21, label: "1 month"}, ...(n > 70 ? [{value: 63, label: "3 months"}] : []), {value: 0, label: "Since start"}]} />}</div>
    <div className="race"><Stage reveal options={options} from={from} label={`Value since ${day(race.base, true)}. Latest: ${keys.map(k => `${FUNDS[k].label} ${usd(race.last[k], 0)}`).join(", ")}.`} />
      {tip && <div className="tip" style={{left: tip.left}} aria-live="polite">{tip.m ? <><b>{tip.m.verb} {tip.m.symbol}</b><p>{tip.m.text}</p><small>{day(tip.m.date)}, {FUNDS[tip.m.fund].label}{tip.m.ref ? ". Click to open" : ""}</small></> : <><b>{day(race.dates[tip.i], true)}</b>{keys.map(k => <span key={k} className="tip-row">{sample(k)}{FUNDS[k].label}<b>{finite(race.values[k][tip.i]) ? usd(race.values[k][tip.i], 0) : k === "quant" && race.dates[tip.i] < race.since ? "Not open yet" : "No value"}</b></span>)}</>}</div>}</div>
    {!solo && race.since && <p className="hint">Adaptive Quant opened on {day(race.since, true)} with its own $10,000. The other two started earlier.</p>}</>;
}
