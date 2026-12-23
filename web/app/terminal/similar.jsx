"use client";
import {useState} from "react";
import {REGIME_KEYS, closeness, day, finite, num, pct, share} from "../../lib/v5.mjs";
import {path, ticks, useWidth} from "./charts";
import {Cell} from "./parts";
import {Depth, Quiet, Segments} from "./ui";

const ENDS = {month: ["Falling", "Rising"], quarter: ["Falling", "Rising"], year: ["Falling", "Rising"], average: ["Below it", "Above it"], jumpy: ["Calm", "Wild"], below: ["Far below", "At its high"], change: ["Calming", "Getting wilder"]};
const BEFORE = 126, AFTER = 63;
const alike = (a, b) => { const d = Math.abs(a - b); return d < .5 ? "Alike" : d < 1 ? "A little different" : "Different"; };

function Overlay({s, m, open, all}) {
  const [ref, width] = useWidth(720), H = width < 560 ? 280 : 360, right = 54, w = width - right, h = H - 30;
  const rel = p => p.map(v => finite(v) ? v - 1 : null), now = rel(s.now.path), old = rel(m.path), before = old.slice(0, m.before + 1), after = old.slice(m.before);
  const others = all && open ? s.matches.filter(x => x.date !== m.date).map(x => rel(x.path).slice(x.before)) : [];
  const usual = open ? [s.usual["21"], s.usual["63"]] : [], values = [...now, ...before, ...(open ? after : []), ...others.flat(), ...usual.flatMap(u => [u.low, u.high]), 0].filter(finite);
  const low = Math.min(...values) - .01, high = Math.max(...values) + .01, x = d => 2 + (d + BEFORE) / (BEFORE + AFTER) * (w - 4), y = v => 8 + (high - v) / (high - low) * (h - 16);
  const line = (v, from) => path(v, i => x(from + i), y), end = after.at(-1);
  return <div ref={ref} className="overlay-chart"><svg width={width} height={H} role="img" aria-label={`${s.symbol} over the last six months, laid over the six months before ${day(m.date, true)}.${open ? ` In the three months after, it moved ${pct(end, 1)}.` : " What happened next is hidden."}`}>
    {ticks(low, high).map(v => <g key={v}><line className="grid" x1="0" x2={w} y1={y(v)} y2={y(v)} /><text className="axis" x={w + 8} y={y(v) + 4}>{pct(v, 0)}</text></g>)}
    {open ? <g className="next-in"><path className="usual" d={`M${x(0)} ${y(0)}L${x(21)} ${y(s.usual["21"].high)}L${x(63)} ${y(s.usual["63"].high)}L${x(63)} ${y(s.usual["63"].low)}L${x(21)} ${y(s.usual["21"].low)}Z`} />
      {others.map((v, i) => <path key={i} className="other" d={line(v, 0)} />)}<path className="old next" pathLength="1" d={line(after, 0)} /></g>
      : <g className="veil"><rect x={x(0)} y="0" width={w - x(0)} height={h} />{w - x(0) > 120 && <text x={(x(0) + w) / 2} y={h / 2} textAnchor="middle">What happened next?</text>}</g>}
    <path className="old" key={m.date} d={line(before, -m.before)} /><path className="today" d={line(now, 1 - now.length)} />
    <line className="edge" x1={x(0)} x2={x(0)} y1="0" y2={h} /><circle className="today-dot" cx={x(0)} cy={y(0)} r="5" />
    <text className="axis" x="2" y={H - 6}>Six months before</text><text className="axis" x={x(0)} y={H - 6} textAnchor="middle">Today</text><text className="axis" x={w} y={H - 6} textAnchor="end">+3 months</text></svg></div>;
}

export default function Similar({data: d}) {
  const s = d.similar, [at, setAt] = useState(0), [open, setOpen] = useState(false), [all, setAll] = useState(false);
  if (!s?.matches?.length) return <Cell title="Similar moments in history"><Quiet>No comparable moments are saved yet.</Quiet></Cell>;
  const m = s.matches[Math.min(at, s.matches.length - 1)], close = closeness(m.distance), rose = s.matches.filter(x => x.after["63"] > 0).length, regime = d.regimes[REGIME_KEYS[m.regime]];
  const same = d.features.map((f, i) => ({...f, now: s.now.features[i], then: m.features[i]})), differ = same.filter(f => alike(f.now, f.then) === "Different"), near = same.filter(f => alike(f.now, f.then) === "Alike");
  const ranked = Object.entries(s.strategies).sort((a, b) => b[1].average - a[1].average), scale = Math.max(.1, ...ranked.map(([, r]) => Math.abs(r.average)));
  const low = t => t.label[0].toLowerCase() + t.label.slice(1);
  return <Cell title="Similar moments in history" note={`Out of ${s.searched.toLocaleString("en-US")} past days since ${s.from.slice(0, 4)}, these looked most like ${d.name} today. Pick one and compare.`}>
    <ul className="moments" role="group" aria-label="Similar moments">{s.matches.map((x, i) => <li key={x.date}><button aria-pressed={i === at} onClick={() => { setAt(i); setOpen(false); setAll(false); }}><b>{day(x.date, true)}</b><small>{closeness(x.distance)}</small></button></li>)}</ul>
    <div className="moment"><div><div className="stage-top"><p className="legend-row"><span className="legend"><i className="swatch" style={{color: "var(--violet)"}} />{s.symbol} now</span><span className="legend"><i className="swatch" style={{color: "var(--gold)"}} />{day(m.date, true)}</span>{open && <span className="legend"><i className="swatch band" />Usual range, 8 times in 10</span>}</p>
        <div className="step-buttons">{open && <button className="button quiet-button" aria-pressed={all} onClick={() => setAll(!all)}>{all ? "Hide the others" : `Show all ${s.matches.length}`}</button>}<button className={`button ${open ? "quiet-button" : ""}`} onClick={() => { setOpen(!open); setAll(false); }}>{open ? "Hide what happened" : "Reveal what happened next"}</button></div></div>
      <Overlay s={s} m={m} open={open} all={all} />
      <p className="moment-after" aria-live="polite">{open ? <><b className={m.after["63"] < 0 ? "down" : "up"}>{pct(m.after["63"], 1)}</b> three months later, and {pct(m.after["21"], 1)} after one. {rose} of these {s.matches.length} moments ended higher. On any normal day the chance is {share(s.usual["63"].rose)}.</> : "Guess first. Then reveal it."}</p></div>
      <div className="alike"><p className="verdict">{close === "Very close" || close === "Close" ? `${close} match.` : close === "Loose" ? "Only a loose match." : "A weak match. Read little into it."}</p>
        <p>{near.length ? `Alike in ${near.length} of 7 ways.` : "It is not truly alike in any one way."} {differ.length ? `Different in ${differ.map(low).join(" and ")}.` : ""} MiDAS would have called it a {regime.label.toLowerCase()}.</p>
        <ul>{same.map(f => <li key={f.key}><span>{f.label}</span><small>{alike(f.now, f.then)}</small><i aria-hidden="true">{[["then", f.then], ["now", f.now]].map(([k, v]) => <u key={k} className={k} style={{left: `${(Math.max(-3, Math.min(3, v)) + 3) / 6 * 100}%`}} />)}</i><em aria-hidden="true"><span>{ENDS[f.key][0]}</span><span>{ENDS[f.key][1]}</span></em></li>)}</ul></div></div>
    <div className="learn-split"><div><h3>How each strategy did in conditions like these</h3><ul className="mini-bars wide-bars">{ranked.map(([k, r]) => <li key={k}><span>{d.strategies[k].label}</span><i><i className={r.average < 0 ? "neg" : ""} style={{"--w": Math.abs(r.average) / scale}} /></i><b>{share(r.wins)} won</b></li>)}</ul><p className="note">The bar is the average result of the 80 most comparable past trades. A strategy can win less than half the time and still pay, if its wins are bigger than its losses.</p></div>
      <div><h3>Does this change what the fund does?</h3><p className="lead small">A little. It is one of six opinions, and it carries {share(d.voice?.similar)} of the say.</p><p className="note strong">History like this is a way to think, not a forecast. MiDAS tested it {d.similar_test.tests.toLocaleString("en-US")} times. Guessing the next month from similar moments was worse than guessing the plain average, so it gets no more than its small share.</p>
        <Depth from="analyst"><p className="formula">Out-of-sample R² against the plain average: {num(d.similar_test.r2)}. Distance is the root mean square over seven measures, {num(m.distance)} here. Days from the last year are left out, and matches are at least three months apart.</p></Depth></div></div>
  </Cell>;
}
