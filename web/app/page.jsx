"use client";
import {useCallback, useEffect, useMemo, useRef, useState} from "react";
import {flushSync} from "react-dom";
import "./terminal/terminal.css";
import {ETFS, ETF_NAMES, PAGES, day, parseRoute, routeHash, stamp} from "../lib/v5.mjs";
import {App, Drawer, Icon, Segments, transition, useResource} from "./terminal/ui";
import Today from "./terminal/today";
import Funds from "./terminal/funds";
import Markets from "./terminal/markets";
import Ideas from "./terminal/ideas";
import EvidencePage from "./terminal/evidence";
import System from "./terminal/system";

const NAMES = {today: "Today", funds: "Funds", markets: "Markets", ideas: "Ideas", evidence: "Evidence", system: "System"};
const LEVELS = [{value: "simple", label: "Simple"}, {value: "analyst", label: "Analyst"}, {value: "math", label: "Math"}];

function Palette({open, onClose, go, v5, setTheme, theme}) {
  const ref = useRef(null), [query, setQuery] = useState(""), [index, setIndex] = useState(0);
  useEffect(() => { const d = ref.current; if (open && !d.open) { setQuery(""); setIndex(0); d.showModal(); } if (!open && d.open) d.close(); }, [open]);
  const items = useMemo(() => [...PAGES.map(p => ({label: NAMES[p], hint: "Page", run: () => go(p)})), ...ETFS.map(s => ({label: `${s} ${ETF_NAMES[s]}`, hint: "Market", run: () => go("markets", s)})),
    ...(v5?.thesis?.recent || []).slice(0, 80).map(c => ({label: c.title, hint: day(c.session), run: () => go("ideas", c.id)})), {label: theme === "dark" ? "Switch to light theme" : "Switch to dark theme", hint: "Setting", run: () => setTheme(theme === "dark" ? "light" : "dark")}]
    .filter(i => i.label.toLowerCase().includes(query.trim().toLowerCase())).slice(0, 9), [query, v5, go, theme, setTheme]);
  const pick = i => { if (!items[i]) return; ref.current.close(); items[i].run(); };
  return <dialog ref={ref} className="palette" onClose={onClose} onClick={e => e.target === ref.current && ref.current.close()} aria-label="Go to">
    <div><label><Icon name="search" /><span className="sr">Search pages, markets and ideas</span><input autoFocus value={query} placeholder="Search pages, markets and ideas" role="combobox" aria-expanded="true" aria-controls="palette-list" aria-activedescendant={items.length ? `palette-${index}` : undefined}
      onChange={e => { setQuery(e.target.value); setIndex(0); }} onKeyDown={e => { if (e.key === "ArrowDown") { e.preventDefault(); setIndex(i => Math.min(items.length - 1, i + 1)); } if (e.key === "ArrowUp") { e.preventDefault(); setIndex(i => Math.max(0, i - 1)); } if (e.key === "Enter") { e.preventDefault(); pick(index); } }} /></label>
      <ul id="palette-list" role="listbox" aria-label="Results">{items.map((i, n) => <li key={i.label + n} id={`palette-${n}`} role="option" aria-selected={n === index} onPointerMove={() => setIndex(n)} onClick={() => pick(n)}><span>{i.label}</span><small>{i.hint}</small></li>)}{!items.length && <li className="none">Nothing matches</li>}</ul></div>
  </dialog>;
}

export default function Terminal() {
  const [route, setRoute] = useState({page: "today", id: null}), [theme, applyTheme] = useState("dark"), [level, applyLevel] = useState("simple"), [palette, setPalette] = useState(false), [detail, setDetail] = useState(null);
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
    if (!same || page === "markets") scrollTo({top: 0});
    else if (page === "ideas" && matchMedia("(max-width: 900px)").matches) scrollTo({top: 0});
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
  const refresh = () => { v5.reload(); legacy.reload(); lab.reload(); };
  const busy = v5.loading || legacy.loading, page = route.page, shared = {id: route.id, v5: v5.data, legacy: legacy.data, laboratory: lab.data};
  const status = v5.error && !v5.data ? "off" : v5.data ? "ok" : "wait";
  return <App.Provider value={context}><div className="terminal">
    <a className="skip" href="#content" onClick={e => { e.preventDefault(); document.getElementById("content").focus(); }}>Skip to content</a>
    <aside className="rail"><button className="brand" onClick={() => go("today")} aria-label="MiDAS, go to Today"><span className="mark" aria-hidden="true">M<i>.</i></span><span>MiDAS</span></button>
      <nav aria-label="Main">{PAGES.map(p => <button key={p} aria-current={p === page ? "page" : undefined} onClick={() => go(p)}>{p === page && <span className="nav-thumb" aria-hidden="true" />}<Icon name={p} /><span>{NAMES[p]}</span></button>)}</nav>
      <p className="rail-note"><i className={status} />Paper money only</p></aside>
    <div className="stage">
      <header className="top"><button className="find" onClick={() => setPalette(true)}><Icon name="search" /><span>Search</span><kbd>Ctrl K</kbd></button>
        <Segments small label="Depth of explanation" value={level} onChange={setLevel} options={LEVELS} />
        <button className="icon-button" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}><Icon name={theme === "dark" ? "sun" : "moon"} /></button>
        <button className={`icon-button ${busy ? "busy" : ""}`} onClick={refresh} disabled={busy} aria-label="Refresh"><Icon name="refresh" /></button></header>
      <main id="content" tabIndex={-1}>
        {v5.data?.fixture?.synthetic && <p className="banner" role="note"><b>Demonstration data.</b> Prices, companies' events and results on this page are invented for testing. None of it is market evidence.</p>}
        {v5.error && <p className="banner warn" role="status">{v5.data ? `Could not refresh. Showing values fetched ${stamp(v5.at)}.` : v5.error === "Not recorded yet" ? "The engine is running an older version without the v5 models. The original funds still work." : `The engine did not answer. ${v5.error}. Nothing is estimated while it is away.`} <button className="text-button" onClick={refresh}>Try again</button></p>}
        {!v5.data && !v5.error ? <div className="waking"><span className="pulse">Reading the saved research</span><p>The free server sleeps between jobs. The first visit can take up to a minute.</p></div> : <div className="page" data-page={page}>
          {page === "today" ? <Today {...shared} /> : page === "funds" ? <Funds {...shared} /> : page === "markets" ? <Markets {...shared} /> : page === "ideas" ? <Ideas {...shared} /> : page === "evidence" ? <EvidencePage {...shared} error={lab.error} /> : <System {...shared} error={legacy.error} />}</div>}
        <footer>{v5.data?.etf?.last_session ? `Last recorded close ${v5.data.etf.last_session}. ` : ""}Research, not investment advice.</footer>
      </main></div>
    <Drawer open={Boolean(detail)} onClose={() => setDetail(null)} title={detail?.title || "Detail"}>{detail?.body}</Drawer>
    <Palette open={palette} onClose={() => setPalette(false)} go={go} v5={v5.data} theme={theme} setTheme={setTheme} />
  </div></App.Provider>;
}
