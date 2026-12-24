"use client";
import {useMemo} from "react";
import {FUNDS, day, decisions, etfReason, finite, fundRace, owned, pct, share, tone, usd} from "../../lib/v5.mjs";
import {Cell, Term, Trail} from "./parts";
import Race from "./race";
import {ValuesFrom, orderWords} from "./fund";
import {Quiet, useApp, useOrderTime} from "./ui";

export const VERB = {Bought: "acted", Sold: "acted", Added: "acted", Trimmed: "acted", Stronger: "up", Weaker: "down", News: ""};

export function Holding({symbol, name, why, value, gain, spy, page, id, trail, stale}) {
  const {go} = useApp(), Tag = page ? "button" : "div";
  return <li><Tag className="holding" onClick={page ? () => go(page, id) : undefined}>
    <span className="holding-main"><b>{symbol}</b>{name && <i>{name}</i>}<span>{why}</span></span>{trail ? <Trail values={trail} /> : <span />}
    <span className="holding-value"><b>{finite(value) ? usd(value, 0) : "No price"}</b>{finite(gain) && <span className={tone(gain)}>{pct(gain, 1)}</span>}{finite(spy) && <small>SPY {pct(spy, 1)}</small>}{stale && <small>Last known price</small>}</span></Tag></li>;
}
export function Moves({rows, fund}) {
  const {go} = useApp();
  return <ol className="moves">{rows.map(m => { const Tag = m.ref ? "button" : "div"; return <li key={m.key}><Tag onClick={m.ref ? () => go(m.ref.page, m.ref.id) : undefined}><time>{day(m.date)}</time><b className={`verb ${VERB[m.verb]}`}>{m.verb}</b><span>{fund && <i className="fund-dot" title={FUNDS[m.fund].label} style={{background: `var(${FUNDS[m.fund].token})`}}><span className="sr">{FUNDS[m.fund].label}:</span></i>}<b>{m.symbol}</b> {m.text}</span></Tag></li>; })}</ol>;
}
export const etfWhy = p => finite(p.weight) ? `${share(p.weight)} of the fund. Its share depends on how much its price swings.` : etfReason(p.reason);
const moving = (v5, k) => !v5?.waiting || !(k in v5.waiting) ? "" : v5.waiting[k] === "waiting_for_complete_prices" ? " Its new strategy waits until every holding has a trusted price." : " It moves to its new strategy at the next completed close.";

function FundCard({k, page, question, ledger, spy, count, next, empty}) {
  const {go} = useApp(), time = useOrderTime(), gain = ledger ? ledger.equity / ledger.capital - 1 : null, orders = orderWords(ledger), t = time(orders[0]?.session), busy = orders.length > 0 && ["due", "late"].includes(t.phase);
  return <section className="cell fund-card" style={{"--own": `var(${FUNDS[k].token})`}}><button onClick={() => go(page)}><h2><i />{FUNDS[k].label}</h2><p>{question}</p>
    {ledger ? <><p className="fund-now"><b>{usd(ledger.equity, 0)}</b><span className={tone(gain)}>{pct(gain, 1)}</span>{finite(spy) && <small>SPY {pct(spy, 1)}</small>}</p>
      <dl><div><dt>Owns</dt><dd>{count.length ? <>{count.slice(0, 5).map(p => p.symbol).join(", ")}{count.length > 5 && ` and ${count.length - 5} more`}</> : "Nothing, all cash"}</dd></div><div><dt>{busy && t.today ? "Today" : "Next"}</dt><dd>{orders.length ? `${orders.slice(0, 3).map(x => `${x.verb} ${x.symbol}`).join(", ")}${orders.length > 3 ? ` and ${orders.length - 3} more` : ""} ${t.short}${busy ? t.phase === "late" ? ". The record is late" : ". The price is saved after 4:30 PM ET" : ""}` : next}</dd></div></dl></> : <p className="fund-empty">{empty}</p>}<span className="more">Open fund</span></button></section>;
}
/** One line for all funds. They are saved one after another in the evening, so it says which are still to come. */
function Asof({funds}) {
  const known = funds.filter(f => f.ledger?.last_session), days = known.map(f => f.ledger.last_session).sort(), late = known.filter(f => f.ledger.last_session < days.at(-1));
  if (!late.length) return <ValuesFrom last={days[0]} />;
  return <p className="values-from">The {day(days.at(-1))} close is being saved. {late.map(f => f.name).join(" and ")} still {late.length > 1 ? "show" : "shows"} the {day(late[0].ledger.last_session)} close.</p>;
}

export default function Home({v5, legacy}) {
  const {go} = useApp(), f = legacy?.experimental_funds, race = useMemo(() => fundRace(legacy, v5), [legacy, v5]), moves = useMemo(() => decisions(legacy, v5), [legacy, v5]);
  const bench = f?.benchmarks?.["alternative-benchmark-v1"], alt = useMemo(() => owned(f?.alternative, bench), [f, bench]), etf = useMemo(() => owned(f?.quant, bench), [f, bench]), q = v5?.funds?.adaptive, spy = bench ? bench.equity / bench.capital - 1 : null;
  const words = v => `${v < 0 ? "down" : "up"} ${usd(Math.abs(v), 0)}`, near = q?.assets.find(a => a.strategies.some(s => s.stage === "close") && !q.open[a.symbol]);
  const latest = moves.find(m => ["Stronger", "Weaker", "News"].includes(m.verb)), number = race?.count === 3 ? "three" : "two";
  return <div className="deck">
    <section className="hero">{race ? <><h1>Your {number} funds are {words(race.funds)}. <span>The same money in <Term name="spy">SPY</Term> would be {words(race.spy)}.</span></h1><Asof funds={[{name: "Alternative Data", ledger: f?.alternative}, {name: "Balanced ETF", ledger: f?.quant}, {name: "Adaptive Quant", ledger: q}]} /><Race race={race} moves={moves} /></>
      : <><h1>{f ? "Your funds have just started." : "The fund record could not be read."}</h1><p className="lead">{f ? "The comparison with SPY appears after two recorded closes." : "Nothing is estimated while it is away. The saved history is not affected."}</p></>}</section>
    <div className="cells three">
      <FundCard k="alt" page="alt" question={`Do insider purchases, government contracts and other public records say anything useful?${moving(v5, "alternative")}`} ledger={f?.alternative} spy={spy} count={alt} next="Keep reading. Nothing to trade" empty="The record could not be read." />
      <FundCard k="etf" page="etfs" question={`Can spreading money by risk give a smoother ride?${moving(v5, "quant")}`} ledger={f?.quant} spy={spy} count={etf} next="No change planned" empty="The record could not be read." />
      <FundCard k="quant" page="quant" question="Can six trading strategies, matched to the market's mood, beat simply holding?" ledger={q} spy={q ? q.spy.equity / q.spy.capital - 1 : null} count={q ? owned(q, q.spy) : []} next={near ? `${near.symbol} is close to a setup` : "Waiting for a setup"} empty="It starts with $10,000 at the next close it can act on. Until then there is nothing to show." />
    </div>
    <div className="cells wide">
      <Cell title="Latest decisions" note="Saved paper trades, each at that day's opening price.">{moves.length ? <Moves rows={moves.slice(0, 8)} fund /> : <Quiet>{f ? "No trades recorded yet." : "Not available right now."}</Quiet>}</Cell>
      <Cell title="What has MiDAS learned?"><button className="lesson-card" onClick={() => go("lab")}><Two /><b>See what worked, and what did not</b><p>Every question it has tested, with the answer in plain words. Failures count as much as successes.</p></button>
        <button className="lab-line" onClick={() => go("lab", "lessons/together")}><b>Do two good signs beat one?</b><span>{latest ? `${latest.symbol} just had new information on ${day(latest.date)}. ` : ""}Sometimes two signs are the same news twice.</span></button></Cell>
    </div></div>;
}
const Two = () => <svg viewBox="0 0 320 96" aria-hidden="true" className="two-art"><g fill="none" strokeWidth="2"><circle cx="48" cy="48" r="26" stroke="var(--gold)" /><circle cx="78" cy="48" r="26" stroke="var(--ivory-3)" /><path d="M150 20v56" stroke="var(--line)" /><circle cx="210" cy="48" r="26" stroke="var(--gold)" /><circle cx="276" cy="48" r="26" stroke="var(--gold)" strokeDasharray="4 6" /><path d="M236 48h14" stroke="var(--ivory-3)" strokeDasharray="2 5" /></g></svg>;
