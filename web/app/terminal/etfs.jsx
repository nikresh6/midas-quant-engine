"use client";
import {useMemo, useRef, useState} from "react";
import {ETFS, ETF_NAMES, REGIMES, SLEEVES, day, decisions, finite, num, owned, pct, plural, share, soloRace, tradeVerb, usd} from "../../lib/v5.mjs";
import {FundHero, FundRules} from "./fund";
import {Moves, etfWhy, orderWords} from "./home";
import {Cell} from "./parts";
import Stage, {fade, narrow} from "./stage";
import {Check, Depth, Quiet, Segments, useApp, useResource} from "./ui";

const HOW = [["Hold five very different things", "Large US companies, technology, small companies, government bonds and gold. They rarely all fall together."], ["Give less to what swings more", "If one ETF moves twice as much, it gets about half the money. Then no single one decides the result."], ["Check every day, trade rarely", "The right shares drift as markets change. It trades only when a holding is clearly off, because trading costs money."], ["Step aside only on proof", "A timing rule can shrink a holding, but only after it has earned trust by being right."]];
const PLAIN = {SPY: "500 large US companies", QQQ: "Mostly large technology companies", IWM: "Small US companies", TLT: "Long-term US government bonds", GLD: "Gold"};

/** Money put in, next to the share of the fund's swings it causes. */
function RiskShare({b}) {
  const rows = b.symbols.map((s, i) => ({s, money: b.weights[i], risk: b.risk[i], vol: b.volatility[i]})).sort((x, y) => y.risk - x.risk), top = Math.max(...rows.flatMap(r => [r.money, r.risk])), least = rows.at(-1), most = rows[0];
  return <div className="learn-split"><div><p className="lead small">{most.s} causes {share(most.risk)} of the ups and downs with {share(most.money)} of the money. {least.s} causes {share(least.risk)} with {share(least.money)}.</p>
      <ul className="pairs-bars">{rows.map(r => <li key={r.s}><b>{r.s}</b><div><i className="money" style={{width: `${r.money / top * 100}%`}} /><span>{share(r.money)}</span></div><div><i className="risk" style={{width: `${r.risk / top * 100}%`}} /><span>{share(r.risk)}</span></div></li>)}</ul>
      <p className="legend-row"><span className="legend"><i className="swatch block money" />Share of the money</span><span className="legend"><i className="swatch block risk" />Share of the ups and downs</span></p></div>
    <div><h3>How bumpy is the whole fund?</h3><p>Its typical yearly swing is {share(b.fund_volatility)}. SPY's is {share(b.spy_volatility)}.</p>
      <ul className="mini-bars wide-bars swing">{[["This fund", b.fund_volatility, "own"], ...b.symbols.map((s, i) => [s, b.volatility[i], ""])].map(([n, v, c]) => <li key={n}><span>{n}</span><i><i className={c} style={{"--w": v / Math.max(...b.volatility, b.fund_volatility)}} /></i><b>{share(v)}</b></li>)}</ul>
      <p className="note">If the holdings always moved together, the fund would swing {share(b.undiversified)}. Mixing them takes away {share(1 - b.fund_volatility / b.undiversified)} of that.</p></div></div>;
}
const words = c => c > .8 ? "Nearly always moves the same way" : c > .4 ? "Often moves the same way" : c > .15 ? "Sometimes moves the same way" : c > -.15 ? "Goes its own way" : c > -.4 ? "Sometimes moves the opposite way" : "Often moves the opposite way";
function Together({b}) {
  const [pick, setPick] = useState("SPY"), i = b.symbols.indexOf(pick), rows = b.symbols.map((s, j) => ({s, c: b.correlation[i][j]})).filter(r => r.s !== pick).sort((x, y) => y.c - x.c), alone = rows.filter(r => r.c < .15);
  return <><Segments label="Compare with" value={pick} onChange={setPick} options={b.symbols.map(s => ({value: s, label: s}))} />
    <ul className="tethers" aria-live="polite">{rows.map(r => <li key={r.s}><span><b>{r.s}</b><small>{words(r.c)}</small></span><i><u style={{left: `${(r.c + 1) / 2 * 100}%`}} /></i><b>{num(r.c)}</b></li>)}</ul><p className="tether-ends" aria-hidden="true"><span>Opposite</span><span>Unrelated</span><span>Together</span></p>
    <p className="note">{alone.length ? `When ${pick} has a bad day, ${alone.map(r => r.s).join(" and ")} usually ${alone.length > 1 ? "do" : "does"} not follow. That is what makes the mix calmer.` : `Everything here tends to move with ${pick}, so it adds little calm to the mix.`} Measured over the last {plural(b.days, "trading day")}. It can change quickly in a crisis.</p>
    <Depth from="analyst"><table className="small-table"><thead><tr><th>Correlation</th>{b.symbols.map(s => <th key={s} className="n">{s}</th>)}</tr></thead><tbody>{b.symbols.map((s, a) => <tr key={s}><td>{s}</td>{b.correlation[a].map((c, j) => <td key={j} className="n">{num(c)}</td>)}</tr>)}</tbody></table></Depth></>;
}
function heldSpans(m) {
  const at = d => m.dates.findIndex(x => x >= d), out = []; let open = null;
  for (const f of m.markers.filter(f => f.portfolio === "quant-primary")) { if (f.side === "buy") open ||= f; else if (open && !(f.weight_after > .0005)) { out.push([at(open.session), at(f.session)]); open = null; } }
  if (open) out.push([at(open.session), m.dates.length - 1]);
  return out.filter(([a]) => a >= 0);
}
/** One holding: its price with the fund's own trades, and how its share was worked out. */
function Holding({symbol, main, etf}) {
  const {data: m, loading, error} = useResource(`/api/v5/market/${symbol}`), [at, setAt] = useState(null), chart = useRef(null), ready = m?.symbol === symbol, end = ready ? m.dates.length - 1 : 0, i = at ?? end, a = etf?.decision?.assets?.find(x => x.symbol === symbol), order = main?.pending?.[symbol], now = main?.positions?.[symbol]?.weight || 0;
  const spans = useMemo(() => ready ? heldSpans(m) : [], [m, ready]), cut = a ? a.base_weight - a.target_weight : 0;
  const options = ready && {dates: m.dates, future: 3, top: 40, pan: true, format: v => v.toFixed(0), range: (x, y) => [...m.low.slice(x, y + 1), ...m.high.slice(x, y + 1).map(v => v * 1.004)],
    paint(c, g, C) { spans.forEach(([x, y]) => { const G = g.createLinearGradient(0, 0, 0, c.H); G.addColorStop(0, fade(C.ink, .01)); G.addColorStop(1, fade(C.ink, .11)); g.fillStyle = G; g.fillRect(c.X(x), 0, c.X(y) - c.X(x), c.H); }); c.candles(m);
      for (const f of m.markers.filter(f => f.portfolio === "quant-primary")) { const k = m.dates.indexOf(f.session), buy = f.side === "buy", verb = tradeVerb(f); if (k >= c.a) c.arrow(k, buy ? m.low[k] : m.high[k], buy, ["Bought", "Sold"].includes(verb) ? verb : "", C.ink); } },
    after(c, g, C) { c.tag(num(m.close[end]), c.W + 4, c.Y(m.close[end]), C.raised, C.ink); }, onHover: setAt};
  return <div className="desk"><div>{!ready ? <div className="chart-wait">{loading ? <span className="pulse">Loading {symbol}</span> : <Quiet>{error === "Not recorded yet" ? "This chart is saved with the first daily decision." : error}</Quiet>}</div> : <><p className="readout"><b>{day(m.dates[i], true)}</b><span>Close {num(m.close[i])}</span></p><Stage key={symbol} handle={chart} options={options} from={Math.max(0, end - (narrow() ? 40 : 130))} className="desk-chart" label={`${symbol} daily prices with the fund's trades.`} />
      <div className="desk-foot"><p className="hint">Shading shows when the fund held it. Small arrows are top-ups and trims. Drag to go back in time.</p><div className="step-buttons"><button className="button quiet-button" onClick={() => chart.current.zoom(1.35)} aria-label="Zoom out">−</button><button className="button quiet-button" onClick={() => chart.current.zoom(.74)} aria-label="Zoom in">+</button></div></div></>}</div>
    <aside className="desk-panel">{!a ? <Quiet>The first decision has not been recorded yet.</Quiet> : <><p className="verdict">{now > .0005 ? `${share(now)} of the fund.` : "Not held right now."}</p><p>{order ? `It will ${order.side === "buy" ? "buy up to" : "trim to"} ${share(order.target)} at the next open.` : "No change is planned. Small differences are left alone to save costs."}</p>
      <h3>How the share is set</h3><ul className="checks-list"><li><i className="mark-dot" /><span><b>{share(a.base_weight)} from its price swings</b><small>{a.volatility < .12 ? "It swings less than most, so it gets more." : a.volatility > .2 ? "It swings a lot, so it gets less." : "It swings a normal amount."} About {share(a.volatility)} a year.</small></span></li>
        <li>{cut > .0005 ? <Check passed={false} /> : <i className="mark-dot" />}<span><b>{cut > .0005 ? `Cut by ${num(cut * 100, 0)} points for timing` : "No cut for timing"}</b><small>{cut > .0005 ? "A rule that has earned some trust here says step aside." : "No rule that has earned trust says step aside."}</small></span></li></ul>
      <p className="note">The market is in a {REGIMES[a.regime]?.label.toLowerCase() || "state not yet recorded"}.</p>
      <Depth from="analyst"><h3>Which timing rules have earned trust?</h3><ul className="mini-bars">{a.sleeves.map(s => <li key={s.sleeve}><span>{SLEEVES[s.sleeve]}</span><i><i style={{"--w": s.trust}} /></i><b>{s.trust < .005 ? "None" : share(s.trust)}</b></li>)}</ul><p className="formula">{share(a.base_weight, 1)} × (1 − {share(1 - a.agreement)} standing aside × {share(a.confidence)} confidence) = {share(a.target_weight, 1)}</p></Depth></>}</aside></div>;
}

export default function Etfs({id, v5, legacy}) {
  const {go} = useApp(), symbol = ETFS.includes(id) ? id : "SPY", f = legacy?.experimental_funds, fund = f?.quant, spy = f?.benchmarks?.["alternative-benchmark-v1"], main = v5?.funds?.quant, {data: b, loading} = useResource("/api/v5/balance");
  const race = useMemo(() => fund ? soloRace("etf", fund, spy) : null, [fund, spy]), moves = useMemo(() => decisions(legacy, v5, 200).filter(m => m.fund === "etf"), [legacy, v5]), rows = useMemo(() => owned(fund, spy), [fund, spy]), orders = orderWords(main);
  const drift = main && v5?.etf?.decision ? v5.etf.decision.assets.map(a => ({s: a.symbol, gap: (main.positions[a.symbol]?.weight || 0) - a.target_weight})).sort((x, y) => Math.abs(y.gap) - Math.abs(x.gap))[0] : null;
  return <div className="deck"><FundHero k="etf" ledger={fund} benchmark={spy} race={race} moves={moves} question="It owns a bit of everything and balances it by risk. The aim is a smoother ride, not the biggest gain." steps={HOW} />
    <div className="cells two"><Cell title="What it owns, and why">{rows.length ? <><ul className="holdings">{rows.map(p => <li key={p.symbol}><button className="holding" onClick={() => { go("etfs", p.symbol); requestAnimationFrame(() => document.getElementById("one-holding")?.scrollIntoView({block: "start"})); }}><span className="holding-main"><b>{p.symbol}</b><i>{ETF_NAMES[p.symbol]}</i><span>{PLAIN[p.symbol]}. {etfWhy(p)}</span></span><span className="weight-bar" aria-hidden="true"><i style={{width: `${(p.weight || 0) / Math.max(...rows.map(r => r.weight || 0), .01) * 100}%`}} /></span><span className="holding-value"><b>{finite(p.value) ? usd(p.value, 0) : "No price"}</b>{finite(p.gain) && <span className={p.gain < 0 ? "down" : "up"}>{pct(p.gain, 1)}</span>}</span></button></li>)}</ul><p className="cash-line"><span>Cash</span>{share(fund.cash / fund.equity)} of the fund, {usd(fund.cash, 0)}</p></> : <Quiet>{fund ? "Nothing yet. It buys at the open after its first decision." : "What it owns cannot be shown until the record can be read."}</Quiet>}</Cell>
      <Cell title="What it is doing next">{orders.length ? <ul className="next-list">{orders.map(o => <li key={o.symbol}><b>{o.verb} {o.symbol}</b><span>{finite(o.now) && finite(o.target) ? `From ${share(o.now)} to ${share(o.target)} of the fund, at the next open.` : "At the next open."}</span></li>)}</ul> : <><p className="lead small">No trades planned.</p>{drift && <p>The holding furthest from its goal is {drift.s}, {num(Math.abs(drift.gap) * 100, 1)} points {drift.gap < 0 ? "under" : "over"}. That is too little to be worth the cost of trading.</p>}</>}
        <h3>Latest rebalancing</h3>{moves.length ? <Moves rows={moves.slice(0, 5)} /> : <Quiet>No trades recorded yet.</Quiet>}</Cell></div>
    <Cell title="Where the risk comes from" note="Splitting money evenly does not split risk evenly. This fund looks at the risk.">{b?.risk ? <RiskShare b={b} /> : loading ? <p className="pulse">Measuring the risk</p> : <Quiet>This appears once the fund holds something and two months of prices are saved.</Quiet>}</Cell>
    <Cell title="Do they move together?" note="A mix is calmer when its parts do not all fall on the same day." className="sunken">{b ? <Together b={b} /> : loading ? <p className="pulse">Comparing the five</p> : <Quiet>Not enough saved prices yet.</Quiet>}</Cell>
    <div id="one-holding"><Cell title="Look at one holding" action={<Segments label="Holding" value={symbol} onChange={s => go("etfs", s)} options={ETFS.map(s => ({value: s, label: s}))} />}><Holding key={symbol} symbol={symbol} main={main} etf={v5?.etf} /></Cell></div>
    <Learned fund={main} v5={v5} />
    <FundRules fund={main} /></div>;
}
function Learned({fund, v5}) {
  const {go} = useApp(), a = v5?.etf?.decision?.assets || [], best = a.flatMap(x => x.sleeves.map(s => ({...s, symbol: x.symbol}))).sort((x, y) => y.trust - x.trust)[0], s = fund?.since_handover, t = fund?.trial;
  if (!fund) return null;
  return <Cell title="What has it learned?"><ul className="facts-list"><li><h3>Does timing help?</h3><p>{!best || best.trust < .005 ? "Not so far. No timing rule has earned any trust, so the fund simply stays balanced." : `A little, in places. The most trusted rule is ${SLEEVES[best.sleeve].toLowerCase()} on ${best.symbol}, at ${share(best.trust)} trust.`}</p></li>
      <li><h3>Is it better than its old rules?</h3><p>{!s || s.sessions < 1 ? "The comparison starts with the next close." : `Over ${plural(s.sessions, "trading day")} it returned ${pct(s.fund, 1)}. The old rules returned ${pct(s.old_rules, 1)}.${s.sessions < 252 ? " That is too short to tell skill from luck." : ""}`}</p></li>
      <li><h3>Is it keeping up with a plain mix?</h3><p>{t?.trailing ? "No. It has clearly fallen behind the same mix without timing." : `It is not clearly behind the same mix without timing${t?.sessions ? `, over ${plural(t.sessions, "trading day")}` : ""}.`}</p></li></ul>
    <p className="note">Trading on short-term patterns now happens in <button className="inline" onClick={() => go("quant")}>Adaptive Quant</button>. The five timing rules this fund once followed are kept in the <button className="inline" onClick={() => go("lab", "earlier")}>Research Lab</button>.</p></Cell>;
}
