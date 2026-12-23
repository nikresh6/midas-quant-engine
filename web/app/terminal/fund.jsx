"use client";
import {day, finite, pct, plural, share, stamp, usd} from "../../lib/v5.mjs";
import {Cell, Versus} from "./parts";
import {Check, Depth, Evidence, useApp} from "./ui";

const versus = fund => {
  const s = fund.since_handover;
  return [{key: "own", label: "Your fund", value: s.fund, token: fund.family === "quant" ? "--ivory" : "--gold"}, {key: "old", label: "Its old rules", value: s.old_rules, token: "--c3"}, {key: "spy", label: "SPY", value: s.spy, token: "--spy"}];
};
/** Has the change of strategy helped? Both funds, from their own recorded closes since the switch. */
export function SinceSwitch({v5}) {
  const {go} = useApp(), rows = [["alternative", "Alt data fund", "alt"], ["quant", "ETF fund", "etfs"]].map(([k, name, page]) => ({name, page, fund: v5?.funds?.[k]})).filter(r => r.fund);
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
    alt ? [true, "Small, spread-out positions", `At most ${share(fund.limits.position)} in one company, ${share(fund.limits.industry)} in one industry and ${fund.limits.positions} companies.`] : null].filter(Boolean);
  return <Cell title="How this fund decides" note={fund.strategy.policy}>
    <div className="learn-split"><div><h3>Its safety rules</h3><ul className="checks-list">{rules.map(([ok, title, text]) => <li key={title}><Check passed={ok} /><span><b>{title}</b><small>{text}</small></span></li>)}</ul></div>
      <div><h3>Who has run it</h3><ol className="moves">{fund.strategies.map((s, i) => <li key={s.id + s.from}><div><time>{day(s.from)}</time><b className={`verb ${i === fund.strategies.length - 1 ? "acted" : ""}`}>{i === fund.strategies.length - 1 ? "Now" : "Before"}</b><span><b>{s.label}</b> {usd(s.equity, 0)} at the start. {s.decided_by}.</span></div></li>)}</ol>
        {last?.why && <p className="note">{last.why}</p>}</div></div>
    {alt && o && <p className="cash-line"><span>Before the open</span>On {stamp(o.recorded_at)} it read {plural(o.read, "new event")} and {o.ordered.length ? `ordered ${o.ordered.join(", ")}` : "ordered nothing"}{o.exits.length ? `, and marked ${o.exits.join(", ")} for sale` : ""}.</p>}
    {fund.gaps.length > 0 && <p className="note warn">{plural(fund.gaps.reduce((n, x) => n + x.sessions.length, 0), "close")} passed without a decision. Values were filled from official prices, and no trades were added afterwards.</p>}
    <Depth from="analyst"><p className="note">One account since {day(fund.history[0]?.session, true)}. Results before {day(fund.handover, true)} use raw prices without dividends. Later ones include dividends. Neither is ever recalculated.</p></Depth></Cell>;
}

/** Same-day trading: past prices, live trial, pilot, then a tenth of the fund at most. */
export function SameDay({fund, intraday}) {
  const {go} = useApp(), s = fund?.sleeve; if (!s) return null;
  const order = ["history", "trial", "pilot", "full"], at = s.stage === "failed" ? 0 : s.stage === "stopped" ? 2 : order.indexOf(s.stage), study = s.study, r = study?.result;
  const steps = [["Past prices", r ? r.passed ? `Passed on ${r.sessions.toLocaleString("en-US")} days.` : `Failed on ${r.sessions.toLocaleString("en-US")} days. It returned ${pct(r.strategy?.total_return ?? null, 1)} after costs.` : `Being replayed with the real 16-minute delay, about a month at a time overnight. ${share(study?.done || 0)} done.`],
    ["Live trial", `${s.trial.sessions} of ${s.needs} days with its own $10,000. It must make money after costs and never fall 10%.`], ["Small pilot", "2.5% of this fund for 60 more days."], ["In use", `At most ${share(s.most)} of this fund. It is removed if it clearly loses.`]];
  return <Cell title="Same-day trading, earning its place" note="Buys SPY or QQQ only after an unusual move, and sells before the close. It has no money from your fund until it passes each step." action={<button className="more" onClick={() => go("lab", "experiments/intraday")}>See its trades</button>}>
    <ol className="stages">{steps.map(([title, text], i) => <li key={title} className={i < at || s.stage === "full" ? "done" : ""}>{i < at || s.stage === "full" ? <Check passed /> : i === at && ["failed", "stopped"].includes(s.stage) ? <Check passed={false} /> : <i className="unknown" />}<h3>{title}</h3><p>{text}</p></li>)}</ol>
    {r && <Depth from="analyst"><ul className="checks-list">{r.checks.map(c => <li key={c.label}><Check passed={c.passed} /><span><b>{c.label}</b></span></li>)}</ul></Depth>}
    <p><Evidence kind={r ? "history" : "live"} />{intraday?.missed ? ` ${plural(intraday.missed, "live day")} had to be closed out late.` : ""}</p></Cell>;
}
