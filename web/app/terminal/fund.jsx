"use client";
import {useState} from "react";
import {FUNDS, day, finite, missedNote, orderStory, pct, plural, share, stamp, usd, valuesFrom} from "../../lib/v5.mjs";
import {Cell, Term, Versus} from "./parts";
import Race from "./race";
import {Check, Depth, Evidence, Quiet, useApp, useOrderTime} from "./ui";

export const orderWords = l => Object.entries(l?.pending || {}).map(([s, p]) => ({symbol: s, ...p, verb: p.side === "buy" ? p.now > .0005 ? "Add to" : "Buy" : p.target > .0005 ? "Trim" : "Sell"}));
/** What the fund has decided, and how far each trade has got: planned, waiting for its price to be saved, or late. */
export function Orders({ledger, text, idle}) {
  const time = useOrderTime(), orders = orderWords(ledger), t = time(orders[0]?.session || ledger?.last_session), busy = ["due", "late"].includes(t.phase);
  if (!orders.length) return <>{ledger && <p className="lead small">{busy ? `No trades ${t.today ? "today" : `on ${t.when}`}. It decides again after the close.` : t.phase === "planned" ? `No trades planned for ${t.own}.` : "No trades planned for the next open."}</p>}{idle}</>;
  const story = orderStory(t), steps = [["Decided", `After the ${day(t.decided)} close`], ["Opening price", t.phase === "unknown" ? "Next trading day" : `${t.today ? "Today" : t.when}, ${t.opens}`], ["Saved", t.phase === "late" ? "Still trying" : "After 4:30 PM ET"]], done = busy ? 2 : 1;
  return <div className={`orders ${t.phase}`}><p className="order-state"><b>{story.title}</b><span>{story.state}</span></p>
    <ul className="next-list">{orders.map(o => <li key={o.symbol}><b>{o.verb} {o.symbol}</b><span>{text(o)}</span></li>)}</ul>
    <ol className="order-steps" aria-label="How far these trades have got">{steps.map(([title, when], i) => <li key={title} className={i < done ? "done" : i === done ? "next" : ""} aria-current={i === done ? "step" : undefined}><b>{title}</b><span>{when}</span></li>)}</ol>
    <p className="note">{story.note}</p></div>;
}
/** The day the numbers on a page belong to. During a trading day that is still the last saved close. */
export function ValuesFrom({last, valued}) {
  const {sessions, now} = useApp(), v = valuesFrom(last, sessions, now || Date.now());
  if (!last) return null;
  if (valued) return <p className="values-from">Values are from the {day(last)} close. It decides again after the next close.</p>;
  return <p className="values-from">Values are from the {day(last)} close.{v.waiting && (v.waiting.phase === "late" ? ` The ${day(v.waiting.date)} close is not saved yet.` : ` ${v.waiting.today ? "Today's" : `Those for ${v.waiting.when}`} are saved after 4:30 PM ET.`)}</p>;
}

/** The top of every fund page: how it is doing, in one sentence and one chart, and how it works for whoever asks. */
export function FundHero({k, ledger, benchmark, race, moves, question, tag, steps, children}) {
  const [open, setOpen] = useState(false);
  if (!ledger) return <section className="hero"><p className="ticker">{FUNDS[k].label}</p><h1>The fund record could not be read.</h1><p className="lead">Nothing is estimated while it is away. The saved history is not affected.</p></section>;
  const gain = ledger.equity / ledger.capital - 1, spy = benchmark ? benchmark.equity / benchmark.capital - 1 : null, cash = ledger.cash / ledger.equity, lead = finite(spy) ? gain - spy : null;
  return <section className="hero fund-top" style={{"--own": `var(${FUNDS[k].token})`}}><p className="ticker"><i className="fund-mark" />{FUNDS[k].label}{tag && <span>{tag}</span>}</p>
    <h1>{usd(ledger.equity, 0)}, {gain < 0 ? "down" : "up"} {share(Math.abs(gain), 1)}. {finite(spy) && <span><Term name="spy">SPY</Term> is {spy < 0 ? "down" : "up"} {share(Math.abs(spy), 1)}.</span>}</h1><ValuesFrom last={ledger.last_session} valued={ledger.valued} />
    <div className="fund-intro"><p className="lead">{question}</p><button className="button quiet-button" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Close" : "Explain strategy"}</button></div>
    {open && <ol className="explain">{steps.map(([title, text]) => <li key={title}><h3>{title}</h3><p>{text}</p></li>)}</ol>}
    {race ? <Race race={race} moves={moves} solo={k} /> : <Quiet>The chart starts after two recorded closes.</Quiet>}
    <dl className="glance"><div><dt>Against SPY</dt><dd>{finite(lead) ? `${share(Math.abs(lead), 1)} ${lead < 0 ? "behind" : "ahead"}` : "Not known"}</dd></div><div><dt>In cash</dt><dd>{share(cash)}</dd></div><div><dt>Evidence</dt><dd>Paper trades, live since {day(ledger.history?.[0]?.session || ledger.since, true)}</dd></div></dl>{children}</section>;
}

const versus = fund => {
  const s = fund.since_handover;
  return [{key: "own", label: "Your fund", value: s.fund, token: fund.family === "quant" ? "--ivory" : "--gold"}, {key: "old", label: "Its old rules", value: s.old_rules, token: "--c3"}, {key: "spy", label: "SPY", value: s.spy, token: "--spy"}];
};
/** Has the change of strategy helped? Both funds, from their own recorded closes since the switch. */
export function SinceSwitch({v5}) {
  const {go} = useApp(), rows = [["alternative", "Alternative Data", "alt"], ["quant", "Balanced ETF", "etfs"]].map(([k, name, page]) => ({name, page, fund: v5?.funds?.[k]})).filter(r => r.fund);
  if (!rows.length) return null;
  const n = Math.min(...rows.map(r => r.fund.since_handover.sessions));
  return <Cell title="Did changing strategy help?" note="Both funds now run newer strategies. The old rules carry on with their own money, so you can see what would have happened." className="sunken">
    {n < 1 ? <p className="quiet">The switch was made on {day(rows[0].fund.handover, true)}. The comparison starts with the next close.</p>
      : <div className="learn-split">{rows.map(({name, page, fund}) => <div key={name}><h3>{name}, since {day(fund.handover)}</h3><Versus rows={versus(fund)} /><button className="more" onClick={() => go(page)}>How it decides</button></div>)}</div>}
    <p className="note">{plural(n, "trading day")} so far. {n < 252 ? "This is far too short to show skill. It mostly shows luck." : ""}</p></Cell>;
}

const TRIAL = {alternative: "SPY, at the same amount invested", quant: "the same mix with no timing"};
/** The rules a main fund runs under, with their current state. */
export function FundRules({fund}) {
  if (!fund) return null;
  const alt = fund.family === "alternative", g = fund.guard, t = fund.trial, last = fund.strategies.at(-1), o = fund.overnight;
  const rules = [
    [!g.on, g.on ? "The loss limit is on" : "Loss limit not reached", `${g.text} Now ${finite(g.fall) ? share(Math.abs(g.fall), 1) : "0%"} below its high.`],
    [!t?.trailing, t?.trailing ? "The strategy has clearly fallen behind" : "Not clearly behind its fair rival", `Compared with ${TRIAL[fund.family]}, over ${plural(t?.sessions || 0, "trading day")}. If it falls clearly behind, ${alt ? "the fund stops buying" : "the fund drops timing"} without waiting for anyone.`],
    alt ? [true, "Small, spread-out positions", `At most ${share(fund.limits.position)} in one company, ${share(fund.limits.industry)} in one industry and ${fund.limits.positions} companies.`] : null,
    alt && fund.limits.explore ? [true, "Tests stay small", `A test position is ${share(fund.limits.small)} of the fund. All tests together stay under ${share(fund.limits.tests)}.`] : null].filter(Boolean);
  return <Cell title="Its safety rules" note={fund.strategy.policy}>
    <div className="learn-split"><div><ul className="checks-list">{rules.map(([ok, title, text]) => <li key={title}><Check passed={ok} /><span><b>{title}</b><small>{text}</small></span></li>)}</ul></div>
      <div><h3>Who has run it</h3><ol className="moves">{fund.strategies.map((s, i) => <li key={s.id + s.from}><div><time>{day(s.from)}</time><b className={`verb ${i === fund.strategies.length - 1 ? "acted" : ""}`}>{i === fund.strategies.length - 1 ? "Now" : "Before"}</b><span><b>{s.label}</b> {usd(s.equity, 0)} at the start. {s.decided_by}.</span></div></li>)}</ol>
        {last?.why && <p className="note">{last.why}</p>}</div></div>
    {alt && o && <p className="cash-line"><span>Before the open</span>On {stamp(o.recorded_at)} it read {plural(o.read, "new event")} and {o.ordered.length ? `ordered ${o.ordered.join(", ")}` : "ordered nothing"}{o.exits.length ? `, and marked ${o.exits.join(", ")} for sale` : ""}.</p>}
    {missedNote(fund) && <Depth from="analyst"><p className="note">{missedNote(fund)}</p></Depth>}
    <Depth from="analyst"><p className="note">One account since {day(fund.history[0]?.session, true)}. Results before {day(fund.handover, true)} use raw prices without dividends. Later ones include dividends. Neither is ever recalculated.</p></Depth></Cell>;
}

/** Same-day trading: a small slice of the Adaptive Quant fund, sold every night. */
export function SameDay({side, intraday}) {
  const {go} = useApp(); if (!side) return null;
  const r = side.study?.result, live = side.live || {sessions: 0, total: 0}, stopped = side.stage === "stopped", full = side.stage === "full";
  const steps = [["Small start", `It began with 5% of the fund on ${day(side.since, true)}.`, true], ["Past prices", r ? r.passed ? `Passed on ${r.sessions.toLocaleString("en-US")} days.` : `Did not pass on ${r.sessions.toLocaleString("en-US")} days. It returned ${pct(r.strategy?.total_return ?? null, 1)} after costs.` : `Being replayed overnight, with the real 16-minute delay. ${share(side.study?.done || 0)} done.`, r ? r.passed : null],
    ["Live days", `${live.sessions} of ${side.needs} days${live.sessions ? `, ${pct(live.total, 1)} so far` : ""}. It is removed if it falls 10%.`, live.sessions >= side.needs ? live.total > 0 : null], ["In use", stopped ? `Stopped on ${day(side.stopped, true)}. ${side.why}` : `At most ${share(side.most)} of the fund, only after passing both.`, full ? true : stopped ? false : null]];
  return <Cell title="Same-day trading" note="One strategy that buys SPY or QQQ after an unusual move and sells before the close. It never holds overnight." action={<button className="more" onClick={() => go("lab", "experiments/intraday")}>See its trades</button>}>
    <p className="lead small">{side.label}.</p><ol className="stages">{steps.map(([title, text, ok]) => <li key={title} className={ok ? "done" : ""}>{ok === null ? <i className="unknown" /> : <Check passed={ok} />}<h3>{title}</h3><p>{text}</p></li>)}</ol>
    {r && <Depth from="analyst"><ul className="checks-list">{r.checks.map(c => <li key={c.label}><Check passed={c.passed} /><span><b>{c.label}</b></span></li>)}</ul></Depth>}
    {intraday?.missed > 0 && <p className="note">{plural(intraday.missed, "live day")} had to be closed out late.</p>}</Cell>;
}
