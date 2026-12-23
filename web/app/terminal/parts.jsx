"use client";
import {Fragment, useId, useRef, useState} from "react";
import {finite, pct} from "../../lib/v5.mjs";
import {Deepen} from "./ui";

const TERMS = {
  spy: ["SPY, the line to beat", "SPY is one fund that holds 500 of the largest US companies. Anyone can buy it and do nothing. If MiDAS cannot beat it, the cleverness is not paying off."],
  edge: ["Expected gain over SPY", "MiDAS's best guess of how much more the stock will return than SPY over the next 20 trading days, before costs."],
  chance: ["Confidence", "How sure MiDAS is that ideas like this gain more than SPY, on average, after trading costs. It is about the average of many ideas like this one, not a promise about this one."],
  independent: ["Independent evidence", "Two signs are independent when neither could have caused or copied the other. Two reports of the same news are not."],
  history: ["Historical simulation", "A replay on old prices. It is good for rejecting ideas. It cannot prove one, because whoever chose the rules had seen the past."],
  experiment: ["Experiment", "A model with its own pretend $10,000. To reach a fund it must pass on past prices, then in a live trial, then in a small pilot. A brand-new strategy also needs your approval."],
  similar: ["Similar markets", "MiDAS compares today's trend, swings and recent fall with every past day, keeps the closest twelve, and looks at what each simple rule earned next."],
  swings: ["Price swings", "How much the price usually moves in a day. Bigger swings mean bigger surprises, in both directions."],
  overfit: ["Why MiDAS does not pick the best setting", "Try enough settings and one always looks brilliant by luck. So MiDAS fixes the setting first and tests it afterwards."],
};
/** A word that explains itself when pressed. */
export function Term({name, children}) {
  const id = useId(), ref = useRef(null), [title, text] = TERMS[name];
  const place = e => { const p = ref.current, b = e.currentTarget.getBoundingClientRect(); p.togglePopover(); if (!p.matches(":popover-open")) return; const q = p.getBoundingClientRect(); p.style.left = Math.max(16, Math.min(innerWidth - q.width - 16, b.left)) + "px"; p.style.top = (b.bottom + q.height + 14 < innerHeight ? b.bottom + 10 : Math.max(10, b.top - q.height - 10)) + "px"; };
  return <><button type="button" className="term" aria-describedby={id} onClick={place}>{children}</button><span popover="auto" ref={ref} id={id} className="pop" role="note"><b>{title}</b><span>{text}</span></span></>;
}
/** One area of the deck. Hairlines divide areas, so nothing floats in its own box. */
export function Cell({title, note, action, children, className = ""}) {
  const id = useId();
  return <section className={`cell ${className}`} aria-labelledby={title ? id : undefined}>{title && <header><div><h2 id={id}>{title}</h2>{note && <p>{note}</p>}</div>{action}</header>}<Deepen>{children}</Deepen></section>;
}
export function Trail({values, width = 84, height = 34}) {
  const v = values.filter(finite); if (v.length < 2) return <span />;
  const low = Math.min(...v), high = Math.max(...v), d = v.map((x, i) => `${i ? "L" : "M"}${(2 + i / (v.length - 1) * (width - 6)).toFixed(1)} ${(height - 4 - (x - low) / (high - low || 1) * (height - 8)).toFixed(1)}`).join("");
  return <svg className="trail" width={width} height={height} aria-hidden="true"><path d={d} /></svg>;
}
/** Returns side by side from one zero line, so a loss never looks like a gain. */
export function Versus({title, rows}) {
  const known = rows.map(r => r.value).filter(finite), lo = Math.min(0, ...known), hi = Math.max(0, ...known), span = Math.max(.005, hi - lo), x = v => (v - lo) / span * 100;
  return <div className="versus">{title && <p>{title}</p>}{rows.map(r => <Fragment key={r.key}><span>{r.label}</span><i>{finite(r.value) && <i className={r.value < 0 ? "neg" : ""} style={{left: `${x(Math.min(0, r.value))}%`, width: `${Math.abs(r.value) / span * 100}%`, background: `var(${r.token})`}} />}<u style={{left: `${x(0)}%`}} /></i><b>{finite(r.value) ? pct(r.value, 1) : "No price"}</b></Fragment>)}</div>;
}
/** A dial from 0 to 100% with the bar it must clear. */
export function Chance({value, need = .7, small}) {
  return <span className={`chance ${small ? "small" : ""} ${value >= need ? "pass" : ""}`} role="img" aria-label={`${Math.round(value * 100)}% confidence, ${Math.round(need * 100)}% needed`}><i style={{width: `${Math.max(0, Math.min(1, value)) * 100}%`}} /><u style={{left: `${need * 100}%`}} /></span>;
}
export function useStep(count, start = 0) {
  const [step, set] = useState(start);
  return [step, n => set(Math.max(0, Math.min(count - 1, n)))];
}
