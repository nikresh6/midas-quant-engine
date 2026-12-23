"use client";
import {Fragment, useState} from "react";
import {TIERS, bp, num, patternName, plural, share} from "../../lib/v5.mjs";
import {Interval} from "./charts";
import {Decisions, Rules, Trials} from "./evidence";
import Funds from "./funds";
import {Pattern} from "./learn";
import Model from "./markets";
import System from "./system";
import {Depth, Quiet, Section, Segments, Table, useApp, useResource} from "./ui";

const TABS = {experiments: ["Experiments", "New models with their own $10,000. They never trade your funds."], relationships: ["Relationships", "Every pattern being tested, and the evidence for each."], decisions: ["Decisions", "What happened after MiDAS said yes, and after it said no."], rules: ["Rule tests", "Each market rule replayed on old prices, against a fair rival."],
  model: ["Market model", "The five-rule model on each market, with every level it computed."], attempts: ["Attempts", "Every idea tried so far, including the ones that failed."], system: ["System", "What ran, what did not, and what each number means."]};
const KINDS = [{value: "all", label: "All"}, {value: "pair", label: "Pairs"}, {value: "context", label: "Circumstances"}, {value: "condition", label: "Pairs in context"}, {value: "signal", label: "Single signs"}];

function Relationships() {
  const {data: r, error, loading} = useResource("/api/v5/relationships"), [kind, setKind] = useState("all"), [open, setOpen] = useState(null), [all, setAll] = useState(false);
  if (!r) return loading ? <p className="pulse">Loading the tests</p> : <Quiet>{error}</Quiet>;
  const order = Object.keys(TIERS), rows = r.rows.filter(x => kind === "all" || x.kind === kind).sort((a, b) => order.indexOf(a.tier) - order.indexOf(b.tier) || b.forward.effective - a.forward.effective);
  return <><Section title={`${r.tested} tests, one shared standard`} note={`With this many tests, some would look real by luck. The rule allows at most ${share(r.false_discovery_limit)} of announced patterns to be false, on average. It also asks for ${r.needs.cases} independent cases, ${r.needs.companies} companies and ${r.needs.days} separate days.`} aside={<Segments small label="Kind of pattern" value={kind} onChange={setKind} options={KINDS} />}>
      <Table label="Relationship tests" head={["Pattern", "Status", "Belief", {label: "Live cases", num: true}, {label: "Past cases", num: true}, {label: "Evidence", num: true}]}>{(all ? rows : rows.slice(0, 15)).map(x => <Fragment key={x.key}><tr><td><button className="row-button" aria-expanded={open === x.key} onClick={() => setOpen(open === x.key ? null : x.key)}>{patternName(x)}</button></td><td><span className={`tier ${x.tier}`}>{TIERS[x.tier].label}</span></td><td><Interval scale={160} low={x.effect_bp - x.sd_bp} value={x.effect_bp} high={x.effect_bp + x.sd_bp} prior={x.start_bp} token={x.tier === "supported" ? "--gold" : "--ivory-3"} /><Depth from="analyst"><small>{bp(x.effect_bp)} ± {num(x.sd_bp, 0)}</small></Depth></td><td className="n">{num(x.forward.effective, 1)}</td><td className="n">{x.historical ? num(x.historical.effective, 0) : "None"}</td><td className="n">{num(Math.max(x.forward.e, x.historical?.e || 0), 1)}</td></tr>{open === x.key && <tr className="opened"><td colSpan="6"><Pattern row={x} needs={r.needs} first={r.live.first_threshold} /></td></tr>}</Fragment>)}</Table>{rows.length > 15 && <button className="more" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${rows.length}`}</button>}
      <p className="note">Evidence above 1 favours a real effect, below 1 favours none. The first pattern to be announced needs {num(r.live.first_threshold, 0)}.</p></Section>
    <Section title="How it guards against rare flukes"><ul className="plain"><li><b>Shared learning.</b> Rare pairs borrow from what all pairs have shown, so three lucky cases cannot carry one.</li><li><b>Doubt first.</b> Every pair starts at zero. A positive pair counts for nothing until it passes. A negative one counts at once.</li><li><b>Honest counting.</b> Events on one day share that day's market. Overlapping cases at one company count as less than one.</li><li><b>Checked where the truth is known.</b> In 240 simulated worlds it announced nothing false. Ordinary regression announced about 15 false patterns in each large world. The price is patience: a very large effect took about 460 cases to find, and a modest one was never found.</li></ul>
      <Depth from="math"><p className="formula">excess return = x′β + shared day shock + noise,  β ~ N(prior, τ² by level)</p><p className="note">Levels: single sign, circumstance, any pair, this pair, this pair in context. Evidence is a Savage–Dickey Bayes factor, used as an e-value with the e-BH rule. {r.history ? `Past events enter at ${share(r.history_weight)} weight.` : "No past-event study is loaded, so only live cases count."}</p></Depth></Section>
    <p className="note">{plural(r.live.events, "event")} resolved, worth about {num(r.live.effective, 0)} independent ones. {plural(r.live.pending, "event")} still being followed.</p></>;
}
export default function Lab({id, v5, legacy, laboratory, labError, legacyError}) {
  const {go} = useApp(), [tab, rest] = (id || "").split("/"), view = Object.hasOwn(TABS, tab) ? tab : "experiments", wait = labError ? <Quiet>{labError}</Quiet> : <p className="pulse">Loading the record</p>;
  return <div className="deck lab"><nav className="lab-tabs" aria-label="Lab sections">{Object.entries(TABS).map(([k, [name]]) => <button key={k} aria-current={k === view ? "page" : undefined} onClick={() => go("lab", k)}>{name}</button>)}</nav>
    <div className="lab-body" key={view}><header className="lab-head"><h1>{TABS[view][0]}</h1><p>{TABS[view][1]}</p></header>
      {view === "experiments" ? <Funds id={rest} v5={v5} legacy={legacy} /> : view === "relationships" ? <Relationships /> : view === "system" ? <System v5={v5} legacy={legacy} error={legacyError} /> : view === "model" ? <Model id={rest} v5={v5} laboratory={laboratory} /> : !laboratory ? wait : view === "rules" ? <Rules lab={laboratory} /> : view === "decisions" ? <Decisions lab={laboratory} /> : <Trials lab={laboratory} />}</div></div>;
}
