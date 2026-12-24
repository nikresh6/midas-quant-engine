"use client";
import {createContext, useCallback, useMemo, useContext, useEffect, useId, useRef, useState} from "react";
import {REGIMES, marketMoment, orderTime, tone} from "../../lib/v5.mjs";

export const App = createContext({level: "simple", theme: "dark", go: () => {}, inspect: () => {}});
export const useApp = () => useContext(App);
/** Says which open an order belongs to, from the exchange calendar and the clock. */
export function useOrderTime() {
  const {sessions, now} = useApp();
  return useCallback(decided => orderTime(decided, sessions, now || Date.now()), [sessions, now]);
}
/** The time, moving only when the market opens, a record is overdue or the day changes. */
export function useMarketClock(sessions) {
  const [now, set] = useState(() => Date.now());
  useEffect(() => {
    const check = () => set(old => { const next = Date.now(); return marketMoment(sessions, old) === marketMoment(sessions, next) ? old : next; });
    check(); document.addEventListener("visibilitychange", check);
    const t = setInterval(check, 20000);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", check); };
  }, [sessions]);
  return now;
}
const RANK = {simple: 0, analyst: 1, math: 2};
/** Shows children from this depth of explanation upward. */
export function Depth({from, children}) {
  const {level, found} = useApp();
  useEffect(() => found?.(), [found]);
  return RANK[level] >= RANK[from] ? children : null;
}
/** A part of the page with its own depth. The button appears only where there is more to show. */
export function Deepen({children}) {
  const app = useApp(), [more, setMore] = useState(false), [open, setOpen] = useState(false), found = useCallback(() => setMore(true), []);
  const context = useMemo(() => app.whole ? app : {...app, level: open ? "math" : "simple", found}, [app, open, found]);
  return <App.Provider value={context}>{children}{more && !app.whole && <button className="more deepen" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide detailed analysis" : "View detailed analysis"}</button>}</App.Provider>;
}

const cache = new Map();
export function useResource(path, refreshMs = 0) {
  const [state, set] = useState(() => ({data: cache.get(path) || null, error: null, loading: true}));
  const load = useCallback(async () => {
    if (!path) return;
    set(s => ({...s, loading: true}));
    try {
      const r = await fetch(path, {cache: "no-store"});
      const body = await r.json();
      if (!r.ok && !(path === "/api/overview" && body.state === "degraded" && body.experimental_funds)) throw new Error(body.error || body.errors?.[0] || "Request failed");
      cache.set(path, body);
      set({data: body, error: null, loading: false, at: new Date().toISOString()});
    } catch (e) {
      set(s => ({...s, error: e.message || "Request failed", loading: false}));
    }
  }, [path]);
  useEffect(() => {
    set({data: cache.get(path) || null, error: null, loading: true});
    load();
    if (!refreshMs) return;
    const t = setInterval(() => document.visibilityState === "visible" && load(), refreshMs);
    return () => clearInterval(t);
  }, [path, load, refreshMs]);
  return {...state, reload: load};
}

/** Digits roll to their new value. Screen readers get the plain text once. */
export function Roll({text, className = ""}) {
  return <span className={`roll ${className}`}><span className="sr">{text}</span><span aria-hidden="true">
    {[...String(text)].map((c, i, all) => /\d/.test(c)
      ? <span className="roll-digit" key={all.length - i}><span style={{"--d": Number(c)}}>{"0123456789".split("").map(n => <i key={n}>{n}</i>)}</span></span>
      : <span key={all.length - i}>{c}</span>)}
  </span></span>;
}

export function Segments({label, options, value, onChange, small}) {
  const ref = useRef(null), index = Math.max(0, options.findIndex(o => o.value === value));
  // The thumb is measured, so each choice can be as wide as its own words.
  useEffect(() => {
    const el = ref.current, place = () => { const b = el.querySelectorAll("button")[index]; if (!b) return; el.style.setProperty("--x", b.offsetLeft + "px"); el.style.setProperty("--w", b.offsetWidth + "px"); if (b.offsetLeft < el.scrollLeft || b.offsetLeft + b.offsetWidth > el.scrollLeft + el.clientWidth) el.scrollLeft = b.offsetLeft - 12; };
    place();
    const watch = new ResizeObserver(place); watch.observe(el); document.fonts?.ready.then(place);
    return () => watch.disconnect();
  }, [index, options.length]);
  return <div ref={ref} className={`segments ${small ? "small" : ""}`} role="group" aria-label={label}>
    <span className="segments-thumb" aria-hidden="true" />
    {options.map(o => <button key={o.value} type="button" aria-pressed={o.value === value} onClick={() => onChange(o.value)}>{o.label}</button>)}
  </div>;
}

export function Change({value, children}) {
  return <span className={`change ${tone(value)}`}>{children}</span>;
}
export function Regime({name}) {
  const r = REGIMES[name];
  return r ? <span className="regime"><i style={{background: `var(${r.token})`}} />{r.label}</span> : <span className="faint">Not recorded</span>;
}
/** Says what kind of evidence a number is. Never omit it next to a result. */
export function Evidence({kind}) {
  const text = {live: "Forward simulation", history: "Historical simulation", broker: "Broker paper fill", signal: "Signal only", trial: "Experiment"}[kind];
  const meaning = {live: "Decided before the outcome was known, filled in software. Not a broker order.", history: "Replayed on past prices. Not forward evidence.", broker: "Confirmed by Alpaca's paper account.", signal: "Followed to learn from. The fund did not buy it.", trial: "Kept apart from the funds, with its own pretend money."}[kind];
  return <span className={`evidence ${kind}`} title={meaning}>{text}</span>;
}
export function Quiet({children}) { return <p className="quiet">{children}</p>; }
export function Section({title, aside, note, children, className = ""}) {
  const id = useId();
  return <section className={`section ${className}`} aria-labelledby={id}>
    <header><h2 id={id}>{title}</h2>{aside}</header>{note && <p className="note">{note}</p>}<Deepen>{children}</Deepen>
  </section>;
}
export function Table({head, children, label}) {
  return <div className="table" tabIndex={0} role="region" aria-label={label}><table><thead><tr>{head.map((h, i) => <th key={i} scope="col" className={h.num ? "n" : ""}>{h.label ?? h}</th>)}</tr></thead><tbody>{children}</tbody></table></div>;
}
export function Check({passed, delay = 0}) {
  return <svg className={`check ${passed ? "yes" : "no"}`} viewBox="0 0 20 20" role="img" aria-label={passed ? "Passed" : "Not passed"} style={{"--delay": `${delay}ms`}}>
    <circle cx="10" cy="10" r="8.5" />{passed ? <path pathLength="1" d="M6 10.4l2.8 2.8L14.2 7.4" /> : <path pathLength="1" d="M7 7l6 6M13 7l-6 6" />}</svg>;
}
/** Shared motion helper: only for changes the person asked for. */
export function transition(update) {
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) return update();
  const t = document.startViewTransition(update);
  // A second click cuts the first animation short. Its update still ran, so that is not an error.
  t.ready.catch(() => {});
  return t;
}
/** Somewhere the reader has already asked for detail, so nothing is held back. */
export function Everything({children}) {
  const app = useApp(), context = useMemo(() => ({...app, level: "math", whole: true}), [app]);
  return <App.Provider value={context}>{children}</App.Provider>;
}
export function Drawer({open, onClose, title, children}) {
  const ref = useRef(null);
  useEffect(() => {
    const d = ref.current;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return <dialog ref={ref} className="drawer" onClose={onClose} onClick={e => e.target === ref.current && ref.current.close()} aria-label={title}>
    <div className="drawer-body"><button className="icon-button drawer-close" onClick={() => ref.current.close()} aria-label="Close"><Icon name="close" /></button><Everything>{children}</Everything></div>
  </dialog>;
}
const ICONS = {
  home: "M4 11l8-7 8 7v8.5a.5.5 0 0 1-.5.5H15v-6H9v6H4.500a.5.5 0 0 1-.5-.5z", alt: "M7 3.500h7l4 4V20a.5.5 0 0 1-.5.5h-10.500a.5.5 0 0 1-.5-.5V4a.5.5 0 0 1 .5-.5zM9.500 12h5M9.500 16h5M14 3.500V8h4", etfs: "M7 4v3m0 8v4M5 7h4v8H5z M17 3v5m0 7v5M15 8h4v7h-4z",
  quant: "M4 17l5-6 4 3.500L20 6M15 6h5v5M4 20.500h16",
  learn: "M9.500 18.500h5M10.500 21h3M12 3a6 6 0 0 0-3.600 10.800c.7.6 1.100 1.300 1.100 2.200h5c0-.9.4-1.600 1.100-2.200A6 6 0 0 0 12 3z", lab: "M9.500 3.500h5M10.500 3.500v6L5 19a1 1 0 0 0 .9 1.500h12.200A1 1 0 0 0 19 19l-5.500-9.500v-6M7.800 15h8.400",
  close: "M6 6l12 12M18 6L6 18", refresh: "M20 11a8 8 0 1 0-2.3 6.3M20 5v6h-6", search: "M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5L20 20", sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4", moon: "M19.5 14A8 8 0 0 1 10 4.5 8 8 0 1 0 19.5 14z"};
export function Icon({name}) { return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[name]} /></svg>; }
