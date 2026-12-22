"use client";
import {day, finite, plural, stamp} from "../../lib/v5.mjs";
import {Evidence, Quiet, Section, Table} from "./ui";

const JOBS = {"v5:etf": "ETF model", "v5:thesis": "Company theses", "v5:intraday": "Intraday experiment", "v5:ownership": "New large owners", funds: "Main funds", daily: "Daily research", hourly: "Hourly research", midday: "Midday research"};
const jobName = k => Object.entries(JOBS).find(([p]) => k?.startsWith(p))?.[1] || k;
const WORD = {completed: "Done", failed: "Failed", running: "Running", ok: "Working", partial: "Partly working", failing: "Failing", unavailable: "Unavailable", unhealthy: "Not working"};
const good = s => ["completed", "ok", "connected", "operational"].includes(s);
export default function System({v5, legacy, error}) {
  const h = legacy?.research_health, op = legacy?.operations, own = v5?.ownership,
    sources = [...Object.entries(legacy?.experimental_funds?.sources || {}), ...(own ? [[own.source, {status: own.status, checked_at: own.checked_at, note: own.last ? `${plural(own.last.initial, "new large owner")} filed ${day(own.last.day)}, ${own.last.read} matched to a listed company` : "No day finished yet"}]] : [])];
  const lights = [["Engine", legacy ? "Answering" : "Not reachable", Boolean(legacy)], ["Saved research", legacy?.research_ready ? "Readable" : "Unverified", Boolean(legacy?.research_ready)],
    ["Scheduler", h?.last_tick ? `Last woke ${stamp(h.last_tick)}` : "No tick recorded", h && !["stale", "stalled", "missing"].includes(h.status)], ["Alpaca paper account", legacy?.broker_status === "connected" ? "Connected" : "Not connected", legacy?.broker_status === "connected"]];
  return <><div className="page-head"><div><h1>System</h1><p>What ran, what did not, and what each number means.</p></div></div>
    <ul className="lights">{lights.map(([n, t, ok]) => <li key={n}><i className={ok ? "ok" : "off"} /><span><b>{n}</b><small>{t}</small></span></li>)}</ul>
    {error && <p className="note warn" role="status">{error}. Saved values are shown where they exist.</p>}
    <div className="split even">
      <Section title="Recent jobs">{legacy?.jobs?.length ? <ul className="jobs">{legacy.jobs.slice(0, 10).map(j => <li key={j.key}><i className={good(j.status) ? "ok" : "off"} /><span><b>{jobName(j.key)}</b><small>{j.key}</small></span><span>{WORD[j.status] || j.status}</span><time>{stamp(j.started_at + (/[Z+]/.test(j.started_at?.slice(10) || "") ? "" : "Z"))}</time></li>)}</ul> : <Quiet>No job results were returned.</Quiet>}{h?.issues?.map(i => <p key={i.key} className="note warn">{i.key}: {i.reason}</p>)}</Section>
      <Section title="Data sources" note="An empty or failed feed is never read as no news.">{sources.length ? <ul className="jobs">{sources.map(([n, s]) => <li key={n}><i className={good(s.status) ? "ok" : "off"} /><span><b>{n}</b><small>{s.note || (finite(s.count) ? plural(s.count, "record") : "No count")}</small></span><span>{WORD[s.status] || s.status?.replaceAll("_", " ") || "Not checked"}</span><time>{s.checked_at ? stamp(s.checked_at) : ""}</time></li>)}</ul> : <Quiet>No source check is recorded.</Quiet>}</Section>
    </div>
    <Section title="Three kinds of result" note="They are never added together or shown as the same thing."><dl className="kinds">
      <div><dt><Evidence kind="live" /></dt><dd>Decided before the outcome was known and filled in software at the next open with a cost. This is the evidence that counts.</dd></div>
      <div><dt><Evidence kind="history" /></dt><dd>A replay on old prices. Useful for rejecting ideas. It cannot prove one, because the rules were chosen by someone who had seen the past.</dd></div>
      <div><dt><Evidence kind="broker" /></dt><dd>An order Alpaca's paper account confirmed. Version 5 sends none. {legacy?.paper_execution_enabled === false ? "Broker orders are switched off." : legacy?.paper_execution_enabled ? "The older paper path is switched on." : "Broker status is unknown."}</dd></div></dl></Section>
    <div className="split even"><Section title="Safety"><p>Paper money only. Version 5 contains no code that can place an order, at Alpaca or anywhere else.</p>{legacy?.paper_execution_blocker && <p className="note">{legacy.paper_execution_blocker}</p>}</Section>
      <Section title="Free-tier limits"><dl className="facts"><div><dt>Peak engine memory</dt><dd>{finite(op?.process?.peak_memory_bytes) ? `${Math.round(op.process.peak_memory_bytes / 1048576)} of 512 MB` : "Not reported"}</dd></div><div><dt>Database size</dt><dd>{finite(op?.database?.bytes) ? `${(op.database.bytes / 1048576).toFixed(1)} MB` : "Not reported"}</dd></div></dl></Section></div>
    <Section title="Versions"><dl className="facts">{Object.entries(v5?.model || {}).map(([k, v]) => <div key={k}><dt>{{etf: "ETF model", thesis: "Company model", intraday: "Intraday experiment"}[k]}</dt><dd>{v}</dd></div>)}<div><dt>v5 recording since</dt><dd>{v5?.etf?.since ? day(v5.etf.since, true) : "Not started"}</dd></div></dl><p><a href="/classic">Open the v4 workspace</a> with every earlier strategy, portfolio and audit.</p></Section>
  </>;
}
