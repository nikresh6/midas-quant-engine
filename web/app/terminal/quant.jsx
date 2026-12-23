"use client";
import {useMemo, useState} from "react";
import {REFUSED, REGIME_KEYS, day, decisions, finite, num, owned, plural, share, soloRace, stance, usd} from "../../lib/v5.mjs";
import {path, useWidth} from "./charts";
import Explorer from "./explorer";
import {FundHero, SameDay} from "./fund";
import {Holding, Moves, orderWords} from "./home";
import {Cell, Versus} from "./parts";
import {Check, Depth, Evidence, Quiet, useApp, useResource} from "./ui";

/** What $1 became in the historical test, on a scale where equal steps are equal percentages. */
function PastCurve({rows}) {
  const [ref, width] = useWidth(640), [at, setAt] = useState(null), H = 270, w = width - 56, h = H - 28, base = rows[0][3], n = rows.length, V = [rows.map(r => Math.log(r[1])), rows.map(r => Math.log(r[3] / base))], all = V.flat(), low = Math.min(...all), high = Math.max(...all);
  const x = i => i / (n - 1) * (w - 4) + 2, y = v => 8 + (high - v) / (high - low) * (h - 14), i = at ?? n - 1, move = e => { const b = e.currentTarget.getBoundingClientRect(); setAt(Math.max(0, Math.min(n - 1, Math.round((e.clientX - b.left) / w * (n - 1))))); };
  return <div ref={ref} className="past-curve"><p className="legend-row" aria-live="polite"><span className="legend"><i className="swatch" style={{color: "var(--violet)"}} />These rules<b>${num(rows[i][1])}</b></span><span className="legend"><i className="swatch dash" style={{color: "var(--spy)"}} />SPY<b>${num(rows[i][3] / base)}</b></span><span className="legend">{rows[i][0].slice(0, 4)}</span></p>
    <svg width={width} height={H} role="img" aria-label={`One dollar in 1985 became $${num(rows.at(-1)[1], 0)} with these rules and $${num(rows.at(-1)[3] / base, 0)} in SPY.`} onPointerMove={move} onPointerLeave={() => setAt(null)}>{[1, 3, 10, 30, 100].filter(v => Math.log(v) >= low && Math.log(v) <= high).map(v => <g key={v}><line className="grid" x1="0" x2={w} y1={y(Math.log(v))} y2={y(Math.log(v))} /><text className="axis" x={w + 8} y={y(Math.log(v)) + 4}>${v}</text></g>)}
      <path className="series" d={path(V[1], x, y)} stroke="var(--spy)" strokeDasharray="5 5" /><path className="series" d={path(V[0], x, y)} stroke="var(--violet)" />{at !== null && <line className="edge" x1={x(at)} x2={x(at)} y1="0" y2={h} />}
      <text className="axis" x="2" y={H - 6}>{rows[0][0].slice(0, 4)}</text><text className="axis" x={w} y={H - 6} textAnchor="end">{rows.at(-1)[0].slice(0, 4)}</text></svg></div>;
}
function Past({q}) {
  const {data: r} = useResource("/api/v5/quant"), t = q?.tested, f = r?.fund.chosen;
  if (!t && !f) return null;
  return <Replay r={r} f={f} t={t || {...f, trades: r.trades, first: r.first}} />;
}
function Replay({r, f, t}) {
  return <Cell title="Would this have worked in the past?" note="The same rules, replayed from 1985 with trading costs. This is a simulation, not a record of real trades." className="sunken" action={<Evidence kind="history" />}>
    <div className="learn-split"><div><p className="lead small">It gave a gentler ride, but not more money. It made {share(t.fund.yearly, 1)} a year. SPY made {share(t.spy.yearly, 1)}.</p>
      <Versus title="Yearly growth" rows={[{key: "own", label: "This fund", value: t.fund.yearly, token: "--violet"}, {key: "same", label: "SPY, same amount invested", value: t.same_exposure.yearly, token: "--ivory-3"}, {key: "spy", label: "SPY", value: t.spy.yearly, token: "--spy"}]} />
      <Versus title="Worst fall along the way" rows={[{key: "own", label: "This fund", value: t.fund.worst, token: "--violet"}, {key: "same", label: "SPY, same amount invested", value: t.same_exposure.worst, token: "--ivory-3"}, {key: "spy", label: "SPY", value: t.spy.worst, token: "--spy"}]} /></div>
      <div>{f?.curve ? <PastCurve rows={f.curve} /> : <p className="pulse">Loading the study</p>}<p className="note">Growth of $1. The fund trades anyway, because its job is to find out live which of these ideas hold up.</p></div></div>
    {f && <Depth from="analyst"><table className="small-table"><thead><tr><th>Version tested</th><th className="n">A year</th><th className="n">Worst fall</th><th className="n">Sharpe</th></tr></thead><tbody>{[["The live rules", "chosen"], ["Stricter: 60% confidence", "stricter"], ["Strictest: 70%", "strictest"], ["Taking every setup", "no_choice"]].map(([n, k]) => <tr key={k}><td>{n}</td><td className="n">{share(r.fund[k].fund.yearly, 1)}</td><td className="n">{share(r.fund[k].fund.worst, 1)}</td><td className="n">{num(r.fund[k].fund.sharpe)}</td></tr>)}<tr><td>SPY</td><td className="n">{share(t.spy.yearly, 1)}</td><td className="n">{share(t.spy.worst, 1)}</td><td className="n">{num(t.spy.sharpe)}</td></tr></tbody></table><p className="formula">{t.trades.toLocaleString("en-US")} past trades since {t.first.slice(0, 4)}. The difference from SPY at the same exposure has a t-value of {num(f.t)}, which is no evidence either way. Before 1993 to 2006, older indexes stand in for ETFs that did not exist yet.</p></Depth>}</Cell>;
}
function Learned({q}) {
  const every = q.every.equity / 1e4 - 1, mine = q.equity / q.capital - 1, c = q.live.check, better = k => c.n && c.usual[k] ? 1 - c.regime[k] / c.usual[k] : null, swings = better(1), n = q.history.length - 1, done = q.closed, passed = done.filter(t => !finite(t.size)), saved = passed.filter(t => t.gain < 0).length;
  return <Cell title="What has it learned?" note="Every setup is followed to its end, bought or not. That is how it finds out if it chooses well.">
    <ul className="facts-list"><li><h3>Is choosing better than buying everything?</h3>{n < 1 ? <p>The comparison starts with the next close.</p> : <><Versus rows={[{key: "own", label: "The fund", value: mine, token: "--violet"}, {key: "all", label: "Buying every setup", value: every, token: "--ivory-3"}]} /><p className="note">{plural(n, "trading day")} so far. {n < 252 ? "Far too short to tell skill from luck." : ""} In the past, choosing helped only slightly.</p></>}</li>
      <li><h3>Was it right to pass?</h3>{passed.length ? <p>Of {plural(passed.length, "setup")} it passed on that have ended, {saved} lost money. {saved * 2 > passed.length ? "Passing has mostly been right." : "Passing has often cost it a gain."}</p> : <p>No setup it passed on has ended yet.</p>}</li>
      <li><h3>Do market moods help?</h3>{c.n < 20 ? <p>Not enough finished months to say. History says they predict how bumpy it gets, not the direction.</p> : <p>Over {c.n.toLocaleString("en-US")} month-long checks, knowing the mood made forecasts of bumpiness {finite(swings) && swings > 0 ? `${share(swings, 1)} better` : "no better"} and forecasts of direction {better(0) > 0 ? `${share(better(0), 1)} better` : "no better"}.</p>}</li></ul>
    <Depth from="analyst"><p className="formula">Finished setups learned from: {q.live.trades}. Being followed now: {q.live.following}. Weight of each opinion: {Object.entries({all: "all trades", trend: "same direction", mood: "calm or wild", regime: "same regime", similar: "similar moments", market: "same kind of market"}).map(([k, v]) => `${v} ${share(q.live.voice[k])}`).join(", ")}. Month-long checks start every day for every ETF, so they overlap.</p></Depth></Cell>;
}
function Board({q}) {
  const {go} = useApp();
  return <Cell title="The ten markets today" note="Each one has its own mood, and six strategies watching it, one dot each. Open one to see its chart, its rules and similar moments in history."><ul className="board">{q.assets.map(a => { const g = q.regimes[a.regime], kind = REGIME_KEYS.indexOf(a.regime); return <li key={a.symbol}><button onClick={() => go("quant", a.symbol)}>
    <span className="board-name"><b>{a.symbol}</b><small>{q.names[a.symbol]}</small></span><span className={`mood mood-${kind >> 1} ${kind % 2 ? "wild" : ""}`}><i aria-hidden="true" />{g.label}</span><span className="board-does">{stance(a, q)}</span>
    <span className="dots" aria-hidden="true">{Object.keys(q.strategies).map(k => <i key={k} title={q.strategies[k].label} className={`stage-${a.strategies.find(s => s.strategy === k)?.stage}`} />)}</span></button></li>; })}</ul>
    <p className="dot-key"><span><i className="stage-trade" />Owned</span><span><i className="stage-setup" />New setup</span><span><i className="stage-followed" />Watched, not bought</span><span><i className="stage-close" />Getting close</span><span><i className="stage-quiet" />Nothing yet</span></p></Cell>;
}
function Rules({q}) {
  const l = q.limits, rows = [[q.scale === 1, q.scale === 1 ? "Loss limit not reached" : q.scale ? "Buying at half size" : "Not buying", `Half size after a ${share(-l.halve)} fall, no buying after ${share(-l.pause)}. Now ${share(Math.abs(q.fall), 1)} below its high.`], [true, "Small losses by design", `Each trade is sized so that hitting its stop costs between ${share(l.risk_low, 2)} and ${share(l.risk_high)} of the fund.`],
    [true, "Spread out", `At most ${share(l.position)} in one ETF, ${share(l.stocks)} in stock ETFs together, and ${l.count} positions.`], [true, "Never borrows, never bets on a fall", "When there is no good setup, it stays in cash."]];
  return <Cell title="Its safety rules"><ul className="checks-list two-col">{rows.map(([ok, t, s]) => <li key={t}><Check passed={ok} /><span><b>{t}</b><small>{s}</small></span></li>)}</ul>{q.gaps.length > 0 && <p className="note warn">{plural(q.gaps.reduce((n, g) => n + g.sessions.length, 0), "close")} passed without a decision. Nothing was invented for those days.</p>}{q.missing.length > 0 && <p className="note warn">No price arrived for {q.missing.join(", ")} at the last close, so nothing was decided there.</p>}</Cell>;
}

export default function Quant({id, v5, legacy}) {
  const q = v5?.funds?.adaptive, race = useMemo(() => q ? soloRace("quant", q, q.spy) : null, [q]), moves = useMemo(() => decisions(legacy, v5, 200).filter(m => m.fund === "quant"), [legacy, v5]);
  if (id) return <Explorer id={id} fund={q} />;
  const idea = "It watches ten ETFs with six trading strategies. It buys when a strategy has a new setup and a decent record, and sits in cash when none does.";
  const steps = [["Read the market", "Each ETF is sorted into one of six moods, from calm climb to sell-off. That says how rough the ride is."], ["Look for a setup", "Six strategies check the ten ETFs after every close. A setup counts only on the day it starts."], ["Ask if it has worked", "MiDAS looks at past trades like this one, in similar markets. If they did not cover costs, it passes."], ["Buy small, with a way out", "Every trade has a rule for selling, a stop below the price and a time limit."], ["Learn from every setup", "Bought or not, each one is followed to its end. The results change what it trusts."]];
  if (!q) return <div className="deck"><section className="hero"><p className="ticker">Adaptive Quant<span>New fund</span></p><h1>{v5 ? "It starts with $10,000 at the next close." : "The fund record could not be read."}</h1><p className="lead">{idea} {v5 && "Its first trades follow at the open after that. Every trade is simulated, with paper money."}</p>
    {v5 && <ol className="explain">{steps.map(([title, text]) => <li key={title}><h3>{title}</h3><p>{text}</p></li>)}</ol>}</section>{v5 && <Past />}</div>;
  const rows = owned(q, q.spy), orders = orderWords(q), near = q.assets.flatMap(a => a.strategies.filter(s => s.stage === "close" && !q.open[a.symbol]).map(s => ({...s, symbol: a.symbol}))).sort((a, b) => a.gap - b.gap).filter((s, i, all) => all.findIndex(x => x.symbol === s.symbol) === i).slice(0, 3), refused = q.decisions.filter(d => d.refused && d.refused !== "held").slice(0, 3);
  return <div className="deck"><FundHero k="quant" ledger={q} benchmark={q.spy} race={race} moves={moves} question={idea} steps={steps} tag={`Opened ${day(q.since, true)}`} />
    <div className="cells two"><Cell title="What it owns, and why">{rows.length ? <ul className="holdings">{rows.map(p => { const o = q.open[p.symbol], n = o?.now; return <Holding key={p.symbol} {...p} name={q.names[p.symbol]} page="quant" id={`${p.symbol}/${o?.strategy || ""}`} why={o ? <>{q.strategies[o.strategy].label}. {q.strategies[o.strategy].idea}{finite(n?.stop) && <small className="stop-line">Sells below {usd(n.stop)}{finite(n.left) ? `, or in ${plural(n.left, "day")} at the latest` : ""}</small>}</> : p.reason.title} />; })}</ul> : <Quiet>Nothing. It is waiting in cash for a setup worth buying.</Quiet>}<p className="cash-line"><span>Cash</span>{share(q.cash / q.equity)} of the fund, {usd(q.cash, 0)}</p></Cell>
      <Cell title="What it is doing next">{orders.length ? <ul className="next-list">{orders.map(o => <li key={o.symbol}><b>{o.verb} {o.symbol}</b><span>{o.reason.title}</span></li>)}</ul> : <p className="lead small">No trades planned for the next open.</p>}
        {near.length > 0 && <><h3>Getting close</h3><ul className="next-list">{near.map(s => <li key={s.symbol + s.strategy}><b>{s.symbol}</b><span>{q.strategies[s.strategy].label}. {plural(s.missing, "condition")} left to meet.</span></li>)}</ul></>}
        {refused.length > 0 && <><h3>Passed on lately</h3><ul className="next-list">{refused.map(d => <li key={d.id}><b>{d.symbol}</b><span>{q.strategies[d.strategy].label}, {day(d.session)}. {REFUSED[d.refused]}.</span></li>)}</ul></>}</Cell></div>
    <Board q={q} /><Learned q={q} /><Past q={q} />
    <div className="cells two"><Rules q={q} /><Cell title="Its latest trades">{moves.length ? <Moves rows={moves.slice(0, 8)} /> : <Quiet>No trades yet.</Quiet>}</Cell></div>
    <SameDay side={q.sameday} intraday={v5?.intraday} /></div>;
}
