"use client";
import {useCallback, useEffect, useMemo, useRef, useState} from "react";
import {flushSync} from "react-dom";
import "./terminal/terminal.css";
import {ETFS, ETF_NAMES, PAGES, day, mainFunds, parseRoute, routeHash, stamp} from "../lib/v5.mjs";
import {App, Drawer, Icon, Segments, transition, useResource} from "./terminal/ui";
import Home from "./terminal/home";
import Alt from "./terminal/alt";
import Etfs from "./terminal/etfs";
import Learn from "./terminal/learn";
import Lab from "./terminal/lab";

const VIEWS = {home: ["Home", Home], alt: ["Alt data", Alt], etfs: ["ETFs", Etfs], learn: ["Learn", Learn], lab: ["Lab", Lab]};
const PLACES = [["Relationship tests", "lab", "relationships"], ["Experiments", "lab", "experiments"], ["Rule tests", "lab", "rules"], ["System and data sources", "lab", "system"], ["Lesson: do two good signs beat one?", "learn", "together"], ["Lesson: why luck looks like skill", "learn", "luck"], ["Lesson: how a trend strategy works", "learn", "average"], ["Lesson: when is a guess worth acting on?", "learn", "chance"]];
const LEVELS = [{value: "simple", label: "Simple"}, {value: "analyst", label: "Analyst"}, {value: "math", label: "Math"}];

function Palette({open, onClose, go, v5, setTheme, theme}) {
  const ref = useRef(null), [query, setQuery] = useState(""), [index, setIndex] = useState(0);
  useEffect(() => { const d = ref.current; if (open && !d.open) { setQuery(""); setIndex(0); d.showModal(); } if (!open && d.open) d.close(); }, [open]);
  const items = useMemo(() => [...PAGES.map(p => ({label: VIEWS[p][0], hint: "Page", run: () => go(p)})), ...ETFS.map(s => ({label: `${s} ${ETF_NAMES[s]}`, hint: "Market", run: () => go("etfs", s)})),
    ...(v5?.thesis?.recent || []).slice(0, 80).map(c => ({label: c.title, hint: day(c.session), run: () => go("alt", c.id)})), ...PLACES.map(([label, page, id]) => ({label, hint: page === "lab" ? "Lab" : "Learn", run: () => go(page, id)})), {label: theme === "dark" ? "Switch to light theme" : "Switch to dark theme", hint: "Setting", run: () => setTheme(theme === "dark" ? "light" : "dark")}]
    .filter(i => i.label.toLowerCase().includes(query.trim().toLowerCase())).slice(0, 9), [query, v5, go, theme, setTheme]);
  const pick = i => { if (!items[i]) return; ref.current.close(); items[i].run(); };
  return <dialog ref={ref} className="palette" onClose={onClose} onClick={e => e.target === ref.current && ref.current.close()} aria-label="Go to">
    <div><label><Icon name="search" /><span className="sr">Search pages, markets and companies</span><input autoFocus value={query} placeholder="Search pages, markets and companies" role="combobox" aria-expanded="true" aria-controls="palette-list" aria-activedescendant={items.length ? `palette-${index}` : undefined}
      onChange={e => { setQuery(e.target.value); setIndex(0); }} onKeyDown={e => { if (e.key === "ArrowDown") { e.preventDefault(); setIndex(i => Math.min(items.length - 1, i + 1)); } if (e.key === "ArrowUp") { e.preventDefault(); setIndex(i => Math.max(0, i - 1)); } if (e.key === "Enter") { e.preventDefault(); pick(index); } }} /></label>
      <ul id="palette-list" role="listbox" aria-label="Results">{items.map((i, n) => <li key={i.label + n} id={`palette-${n}`} role="option" aria-selected={n === index} onPointerMove={() => setIndex(n)} onClick={() => pick(n)}><span>{i.label}</span><small>{i.hint}</small></li>)}{!items.length && <li className="none">Nothing matches</li>}</ul></div>
  </dialog>;
}

export default function Terminal() {
  const [route, setRoute] = useState({page: "home", id: null}), [theme, applyTheme] = useState("dark"), [level, applyLevel] = useState("simple"), [palette, setPalette] = useState(false), [detail, setDetail] = useState(null);
  const v5 = useResource("/api/v5/overview", 120000), legacy = useResource("/api/overview", 300000), lab = useResource("/api/v5/laboratory");
  useEffect(() => {
    applyTheme(document.documentElement.dataset.theme || "dark"); applyLevel(document.documentElement.dataset.level || "simple"); setRoute(parseRoute(location.hash));
    const pop = () => { const next = parseRoute(location.hash); transition(() => flushSync(() => { setDetail(null); setRoute(next); })); };
    const key = e => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette(p => !p); } };
    addEventListener("popstate", pop); addEventListener("keydown", key);
    return () => { removeEventListener("popstate", pop); removeEventListener("keydown", key); };
  }, []);
  const go = useCallback((page, id = null) => {
    const next = routeHash(page, id), same = parseRoute(location.hash).page === page;
    if (location.hash !== next) history.pushState(null, "", next);
    transition(() => flushSync(() => { setDetail(null); setRoute({page, id}); }));
    // Changing the market keeps the chart where it is. Everything else is a new page.
    if (!same || page !== "etfs") scrollTo({top: 0});
  }, []);
  const setTheme = useCallback(next => {
    const apply = () => { document.documentElement.dataset.theme = next; flushSync(() => applyTheme(next)); };
    try { localStorage.setItem("midas-theme", next); } catch {}
    document.documentElement.classList.add("theme-change");
    const t = transition(apply);
    (t?.finished || Promise.resolve()).finally(() => document.documentElement.classList.remove("theme-change"));
  }, []);
  const setLevel = useCallback(next => { document.documentElement.dataset.level = next; try { localStorage.setItem("midas-level", next); } catch {} transition(() => flushSync(() => applyLevel(next))); }, []);
  const context = useMemo(() => ({level, theme, go, inspect: setDetail}), [level, theme, go]);
  const funds = useMemo(() => mainFunds(legacy.data, v5.data), [legacy.data, v5.data]);
  const refresh = () => { v5.reload(); legacy.reload(); lab.reload(); };
  const busy = v5.loading || legacy.loading, page = route.page, View = VIEWS[page][1], waking = (!v5.data && !v5.error) || (["home", "alt"].includes(page) && !legacy.data && !legacy.error && !v5.data?.funds?.quant);
  const nav = <nav aria-label="Main">{PAGES.map(p => <button key={p} aria-current={p === page ? "page" : undefined} onClick={() => go(p)}>{p === page && <span className="nav-thumb" aria-hidden="true" />}<Icon name={p} /><span>{VIEWS[p][0]}</span></button>)}</nav>;
  return <App.Provider value={context}><div className="terminal">
    <a className="skip" href="#content" onClick={e => { e.preventDefault(); document.getElementById("content").focus(); }}>Skip to content</a>
    <header className="top"><button className="brand" onClick={() => go("home")} aria-label="MiDAS, go to Home"><Mark /><span>MiDAS</span></button>{nav}
      <div className="tools"><button className="find" onClick={() => setPalette(true)} aria-label="Search"><Icon name="search" /><kbd aria-hidden="true">Ctrl K</kbd></button>
        <Segments small label="Depth of explanation" value={level} onChange={setLevel} options={LEVELS} />
        <button className="icon-button" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}><Icon name={theme === "dark" ? "sun" : "moon"} /></button>
        <button className={`icon-button refresh ${busy ? "busy" : ""}`} onClick={refresh} disabled={busy} aria-label="Refresh"><Icon name="refresh" /></button></div></header>
    <main id="content" tabIndex={-1}>
      {v5.data?.fixture?.synthetic && <p className="banner" role="note"><b>Demonstration data.</b> Prices, companies' events and results here are invented for testing. None of it is market evidence.</p>}
      {v5.error && <p className="banner warn" role="status">{v5.data ? `Could not refresh. Showing values fetched ${stamp(v5.at)}.` : v5.error === "Not recorded yet" ? "The engine is running an older version without the v5 models. The original funds still work." : `The engine did not answer. ${v5.error}. Nothing is estimated while it is away.`} <button className="text-button" onClick={refresh}>Try again</button></p>}
      {waking ? <div className="deck waking"><span className="pulse">Reading the saved research</span><p>The free server sleeps between jobs. The first visit can take up to a minute.</p></div>
        : <div className="page" data-page={page}><View id={route.id} v5={v5.data} legacy={funds} laboratory={lab.data} labError={lab.error} legacyError={legacy.error} /></div>}
      <footer><span>{v5.data?.etf?.last_session ? `Last recorded close ${day(v5.data.etf.last_session, true)}.` : ""}</span><span>Paper money only. Research, not investment advice.</span></footer>
    </main>
    <Drawer open={Boolean(detail)} onClose={() => setDetail(null)} title={detail?.title || "Detail"}>{detail?.body}</Drawer>
    <Palette open={palette} onClose={() => setPalette(false)} go={go} v5={v5.data} theme={theme} setTheme={setTheme} />
  </div></App.Provider>;
}
function Mark() { return <svg className="mark" viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="15" /><path d="M12 47l6-30h6l7 18 13-18h6l-6 30h-6l4-19-11 15h-3l-6-15-4 19z" /><circle cx="54" cy="44" r="4" /></svg>; }
