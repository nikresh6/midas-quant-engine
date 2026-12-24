"use client";
import {useEffect, useMemo, useRef, useState} from "react";
import {QUANT_ETFS, REFUSED, REGIME_KEYS, STAGES, amount, day, finite, num, pct, plural, share, tone, usd} from "../../lib/v5.mjs";
import {Cell} from "./parts";
import Similar from "./similar";
import Stage, {fade, narrow} from "./stage";
import {Check, Depth, Evidence, Quiet, Segments, useApp, useOrderTime, useResource} from "./ui";

const LINES = {a20: ["20-day average", "gold"], a50: ["50-day average", "ink"], a200: ["200-day average", "spy"], a5: ["5-day average", "gold"], high55: ["Highest close of 55 days", "gold"], low20: ["Lowest close of 20 days", "spy"], low_band: ["Lower band", "gold"]};
const SHOWS = {trend: ["a20", "a50", "a200"], momentum: [], breakout: ["high55", "low20"], pullback: ["a5", "a200"], reversion: ["low_band", "a20"], strength: []};
const TEACH = {
  a20: "The average price of the last 20 days. It follows the price closely, so it turns early.", a50: "The average of the last 50 days. It turns slowly. When the 20-day line climbs above it, recent prices are beating older ones.",
  a200: "The average of the last 200 days. Many people use it as the dividing line between a rising and a falling market.", a5: "The average of the last week. Getting back above it means the dip is over, so the trade is done.",
  high55: "The highest close of the last 55 days. A close above it is a new high, and that is the signal to buy.", low20: "The lowest close of the last 20 days. A close below it says the breakout has failed.",
  low_band: "Two normal swings below the 20-day average. Prices spend little time down here, so a close below it is unusual."};
const BACK = {momentum: [[21, "1 month ago"], [63, "3 months ago"], [126, "6 months ago"]], strength: [[126, "6 months ago"]]};
const WHY = {stop: "It fell to its stop", rule: "Its exit rule was met", time: "Its time was up", late: "Sold late, after a missed day"};
const token = c => `var(--${{gold: "gold", ink: "ivory", spy: "spy"}[c]})`;

/** What each line and level on the chart means, one at a time. */
function lessons(k, info, cell) {
  return [{title: "The idea", text: info.idea, show: []}, ...SHOWS[k].map(l => ({title: LINES[l][0], text: TEACH[l], show: [l]})),
    ...(k === "momentum" ? [{title: "Looking back", text: "The dotted lines join today's price to the price 1, 3 and 6 months ago. Green means it has risen since then, red means it has fallen.", show: ["back"]}] : []),
    ...(k === "strength" ? [{title: "The ranking", text: "Every day MiDAS ranks the ten ETFs by six months of gains, after allowing for how much each one swings. The band at the bottom is filled when this one is in the top three.", show: ["rank", "back"]}] : []),
    {title: "When it buys", text: `${info.enter} It buys at the next day's opening price.`, show: SHOWS[k].length ? SHOWS[k] : ["back", "rank"], marks: true}, {title: "When it sells", text: `${info.leave} It also sells after ${info.limit} trading days, whatever happens.`, show: SHOWS[k].length ? SHOWS[k] : ["back", "rank"], marks: true},
    {title: "The stop", text: `If the price closes ${share(cell?.unit, 1)} below what was paid, it sells, no questions asked. That is four normal days of movement for this ETF. It keeps one bad idea from costing much.`, show: ["stop"], marks: true},
    {title: "When it goes wrong", text: info.fails, show: []}];
}
const trades = (d, k) => { const c = d.cells[k], live = c?.trade && ["open", "leaving", "ordered"].includes(c.trade.status) ? [{...c.trade, strategy: k, live: true}] : [];
  return [...live, ...d.closed.filter(t => t.strategy === k)]; };

/** The life of one setup, from nothing to closed. */
function Journey({cell, trade, info, last}) {
  const time = useOrderTime(), over = trade && !trade.live, bought = trade && finite(trade.size), missing = cell.conditions.filter(c => c.passed !== true).length, at = !trade ? cell.stage === "quiet" ? 0 : cell.stage === "close" ? 1 : 2 : over ? 4 : trade.status === "ordered" ? 2 : 3;
  const steps = [["Waiting", trade ? "" : missing ? `${plural(missing, "condition")} not met` : "Moved too early to join"], ["Developing", !trade && cell.stage === "close" ? "Within a day's normal move" : ""], ["Setup", trade ? day(trade.day) : cell.stage === "setup" ? "Met at the last close" : ""],
    [trade && !bought ? "Followed" : "In the trade", trade?.entry ? `${day(trade.day)}, at about ${usd(trade.entry)}` : ""], ["Closed", over ? `${day(trade.closed)}, ${pct(trade.gain, 1)}` : ""]];
  return <><ol className="journey" aria-label={`Where this ${info.label.toLowerCase()} setup stands`}>{steps.map(([t, s], i) => <li key={i} className={i < at ? "past" : i === at ? "here" : ""} aria-current={i === at ? "step" : undefined}><b>{t}</b><small>{s}</small></li>)}</ol>
    {trade && <p className="journey-note">{bought ? <><Evidence kind="live" /> The fund put {share(trade.size)} of its money into this.</> : <><Evidence kind="signal" /> {REFUSED[trade.refused] || "The fund did not buy it"}. MiDAS followed it anyway, to learn if that was right.</>}{over ? ` ${WHY[trade.why]} after ${plural(trade.held, "day")}.` : trade.status === "open" ? ` It is ${pct(trade.gain, 1)} so far. The stop is ${usd(trade.stop)}, and it has at most ${plural(trade.left, "day")} left.` : trade.status === "leaving" ? ` ${WHY[trade.why]}, so it ends ${time(last).short}.` : ` It starts ${time(trade.day).short}.`}</p>}</>;
}
function Panel({d, k, cell, i, hovered}) {
  const info = d.strategies[k], h = d.history[k], regime = d.regime_now, fit = h.regimes[regime], sure = x => Math.abs(x.r) > 1.64 * x.error;
  return <aside className="desk-panel"><p className="verdict">{STAGES[cell.stage].label}.</p><p>{cell.trade?.refused && cell.stage === "followed" ? `${REFUSED[cell.trade.refused]}. MiDAS follows it to see if passing was right.` : STAGES[cell.stage].plain}</p>
    <h3>To buy, all of these must be true</h3><ul className="checks-list">{cell.conditions.map(c => <li key={c.text}>{c.passed === null ? <i className="unknown" /> : <Check passed={c.passed} />}<span><b>{c.text}</b><small>{amount(c.have, c.kind)}{c.kind === "percent" ? "" : `, needs ${c.above ? "above" : "below"} ${c.kind === "rank" ? "number 4" : amount(c.need, c.kind)}`}</small></span></li>)}</ul>{hovered && <p className="note">Checks are for the latest close, {day(d.asof)}.</p>}
    <h3>It would sell when</h3><p>{cell.leave.text} Or at its stop, {share(cell.unit, 1)} below the price paid. Or after {info.limit} trading days.</p>
    <h3>Has this worked before?</h3><p>{h.all.r <= 0 ? "Not really." : sure(h.beyond_holding) && h.beyond_holding.r > 0 ? "Yes." : "Partly."} It won {share(h.all.wins)} of {h.all.n.toLocaleString("en-US")} past trades{h.all.r > 0 ? " and made money overall" : " and made nothing overall"}. {h.beyond_holding.r > 0 && sure(h.beyond_holding) ? "It also beat holding the same ETF on the same days." : "It did not beat simply holding the ETF on the same days."}</p>
    {fit && <p>In a {d.regimes[regime].label.toLowerCase()} like today it won {share(fit.wins)} of {fit.n}.</p>}
    <Depth from="analyst"><table className="small-table"><thead><tr><th>Past trades</th><th className="n">Number</th><th className="n">Average</th></tr></thead><tbody>{[["All", h.all], ["Against holding", h.beyond_holding], ["Real ETFs", h.etf], ["Older indexes", h.older]].map(([n, v]) => v && <tr key={n}><td>{n}</td><td className="n">{v.n}</td><td className="n">{num(v.r)} ± {num(1.96 * v.error)}</td></tr>)}</tbody></table>
      <p className="formula">Average result is in units of the money at risk, the distance to the stop. Confidence that this setup covers its costs: {share(cell.probability)}. Needed: 50%. Expected {num(cell.edge)} ± {num(cell.doubt)}.</p><p className="formula">Six opinions: {Object.entries({all: "all trades", trend: "same direction", mood: "same calm or wildness", regime: "same regime", similar: "similar moments", market: "same kind of market"}).map(([v, n]) => `${n} ${num(cell.opinions[v])} (${share(d.voice?.[v])})`).join(", ")}.</p></Depth></aside>;
}

function Desk({d, k, pick}) {
  const time = useOrderTime(), cell = d.cells[k], info = d.strategies[k], list = trades(d, k), chart = useRef(null), [lesson, setLesson] = useState(null), [chosen, setChosen] = useState(list[0]?.id || null), [at, setAt] = useState(null);
  const steps = useMemo(() => lessons(k, info, cell), [k, info, cell]), step = lesson === null ? null : steps[lesson], trade = list.find(t => t.id === chosen) || null, end = d.dates.length - 1, i = at ?? end;
  const where = x => d.dates.indexOf(x), on = l => !step || step.show.includes(l) ? 1 : .13;
  const spots = useMemo(() => list.map(t => { const from = where(t.day) + 1, to = t.closed ? where(t.closed) : t.status === "ordered" ? from : end; return {...t, from, to, bought: finite(t.size)}; }).filter(t => t.from > 0 && t.from <= end), [d, k]); // eslint-disable-line
  const show = t => { setChosen(t.id); setLesson(null); const a = where(t.day), b = t.closed ? where(t.closed) : end, c = chart.current; if (c && a >= 0) c.view(a - 34, Math.min(end + 3, Math.max(b + 16, a + 40))); };
  useEffect(() => { setChosen(list[0]?.id || null); setLesson(null); }, [k, d.symbol]); // eslint-disable-line
  const options = {dates: d.dates, future: 3, top: 34, pan: true, format: v => v.toFixed(0),
    range: (a, b) => [...d.low.slice(a, b + 1), ...d.high.slice(a, b + 1).map(v => v * 1.004), ...SHOWS[k].flatMap(l => d.lines[l].slice(a, b + 1)), ...spots.filter(t => t.id === chosen && t.to >= a && t.from <= b).map(t => t.stop)],
    paint(c, g, C) {
      const first = Math.max(0, Math.floor(c.a)), last = c.last();
      for (const t of spots) { const mine = t.id === chosen, ink = t.bought ? C.violet : C.dim, G = g.createLinearGradient(0, 0, 0, c.H); G.addColorStop(0, fade(ink, .01)); G.addColorStop(1, fade(ink, mine ? .2 : .07)); g.fillStyle = G; g.fillRect(c.X(t.from), 0, Math.max(3, c.X(t.to) - c.X(t.from)), c.H); }
      for (const l of SHOWS[k]) { g.globalAlpha = on(l); c.line(d.lines[l], C[LINES[l][1]], on(l) === 1 && step ? 3 : LINES[l][1] === "gold" ? 2.2 : 1.7, l === "low_band" || l === "low20" || l === "high55" ? [6, 4] : [], {glow: LINES[l][1] === "gold" ? 10 : 0}); }
      g.globalAlpha = 1; c.candles(d);
      if (BACK[k]) { const h = c.hover ?? end; g.globalAlpha = on("back"); for (const [n, w] of BACK[k]) { const j = h - n; if (j < 0) continue; const up = d.close[h] > d.close[j], x = c.X(j), y = c.Y(d.close[j]); g.strokeStyle = g.fillStyle = up ? C.up : C.down; g.lineWidth = 1.6; g.setLineDash([5, 4]); g.beginPath(); g.moveTo(x, y); g.lineTo(c.X(h), c.Y(d.close[h])); g.stroke(); g.setLineDash([]); g.beginPath(); g.arc(x, y, 5, 0, 7); g.fill(); if (j >= c.a) c.tag(w, Math.max(0, x - 44), y + (n === 63 ? -24 : 24), C.raised, C.ink); } g.globalAlpha = 1; }
      if (k === "strength") { g.globalAlpha = on("rank"); for (let q = first; q <= last; q++) if (finite(d.place[q]) && d.place[q] <= 3) { g.fillStyle = C.gold; g.fillRect(c.X(q) - c.step / 2, c.H - c.bot - 14, c.step + .6, 6); } g.globalAlpha = 1; }
      // The regime strip: colour is direction, height is how wild the days are.
      for (let q = first; q <= last; q++) { const r = d.regime[q], tall = r % 2 ? 7 : 3; g.fillStyle = [C.up, C.faint, C.down][r >> 1]; g.globalAlpha = .75; g.fillRect(c.X(q) - c.step / 2, c.H - c.bot + 2 - tall, c.step + .6, tall); } g.globalAlpha = 1;
      const t = spots.find(t => t.id === chosen);
      if (t && finite(t.stop)) { g.globalAlpha = on("stop"); const y = c.Y(t.stop), a = c.X(t.from), b = Math.max(a + 40, c.X(t.to)); g.strokeStyle = C.down; g.lineWidth = step?.show.includes("stop") ? 2.6 : 1.6; g.setLineDash([7, 5]); g.beginPath(); g.moveTo(a, y); g.lineTo(b, y); g.stroke(); g.setLineDash([]); c.text(`Stop ${num(t.stop)}`, a + 6, y + 13, C.down, "left", 13, 500); g.globalAlpha = 1; }
      for (const t of spots) { const mine = t.id === chosen, ink = t.bought ? C.violet : C.dim; if (t.from > last + 1 || t.from < c.a - 1) continue; g.globalAlpha = mine || step?.marks ? 1 : .55;
        c.arrow(t.from, d.low[t.from], true, mine ? t.bought ? "Bought" : "Would have bought" : "", ink); if (t.closed && t.to > 0) c.arrow(t.to, d.high[t.to], false, mine ? `${t.bought ? "Sold" : "Ended"} ${pct(t.gain, 1)}` : "", ink); }
      g.globalAlpha = 1;
    }, after(c, g, C) { if (c.b >= end) c.tag(num(d.close[end]), c.W + 4, c.Y(d.close[end]), C.raised, C.ink); }, onHover: setAt,
    onClick(q) { const t = spots.find(t => q >= t.from - 1 && q <= t.to + 1); if (t) setChosen(t.id); }};
  return <Cell className="sunken desk-cell" title={`What each strategy sees in ${d.symbol}`} note="Six strategies watch this ETF. Pick one to see its lines, its rules and its trades.">
    <div className="lenses quant-lenses" role="group" aria-label="Strategy">{Object.entries(d.strategies).map(([key, s]) => <button key={key} aria-pressed={key === k} onClick={() => pick(key)}><b>{s.label}</b><small className={`stage-${d.cells[key]?.stage}`}>{STAGES[d.cells[key]?.stage]?.label || "No data"}</small></button>)}</div>
    {!cell ? <Quiet>This strategy had no price at the last close, so it could not be checked.</Quiet> : <><Journey cell={cell} trade={trade} info={info} last={d.dates.at(-1)} />
    <div className="desk"><div><div className="desk-tools"><div className="legend-row">{SHOWS[k].map(l => <span key={l} className="legend" style={{opacity: on(l) === 1 ? 1 : .4}}><i className="swatch" style={{color: token(LINES[l][1])}} />{LINES[l][0]}{finite(d.lines[l][i]) && <b>{num(d.lines[l][i])}</b>}</span>)}{k === "pullback" && <span className="legend">Two-day strength index<b>{num(d.rsi2[i], 0)}</b></span>}{k === "strength" && <span className="legend">Rank<b>{num(d.place[i], 0)} of 10</b></span>}</div>
        <button className="button" aria-expanded={lesson !== null} onClick={() => setLesson(lesson === null ? 0 : null)}>{lesson === null ? "Explain this strategy" : "Close the lesson"}</button></div>
      {step && <div className="teach" aria-live="polite"><div key={lesson}><p><b>{step.title}</b><small>{lesson + 1} of {steps.length}</small></p><p>{step.text}</p></div><div className="step-buttons"><button className="button quiet-button" disabled={!lesson} onClick={() => setLesson(lesson - 1)}>Back</button><button className="button" onClick={() => setLesson(lesson === steps.length - 1 ? null : lesson + 1)}>{lesson === steps.length - 1 ? "Done" : "Next"}</button></div></div>}
      <p className="readout"><b>{day(d.dates[i], true)}</b><span>Close {num(d.close[i])}</span><span>{d.regimes[REGIME_KEYS[d.regime[i]]].label}</span></p>
      <Stage key={d.symbol} handle={chart} options={options} from={Math.max(0, end - (narrow() ? 46 : 130))} className="desk-chart" label={`${d.symbol} daily prices with the ${info.label.toLowerCase()} strategy's lines and trades.`} />
      <div className="desk-foot"><p className="hint">The strip under the prices is the market's mood. Green is rising, grey is mixed, red is falling. Taller means wilder days. Drag to go back in time.</p><div className="step-buttons"><button className="button quiet-button" onClick={() => chart.current.zoom(1.35)} aria-label="Zoom out">−</button><button className="button quiet-button" onClick={() => chart.current.zoom(.74)} aria-label="Zoom in">+</button></div></div>
      {list.length > 0 ? <><h3>Setups MiDAS has followed here</h3><ul className="setups">{list.slice(0, 8).map(t => <li key={t.id}><button aria-pressed={t.id === chosen} onClick={() => show(t)}><time>{day(t.day)}</time><span>{finite(t.size) ? "Bought" : "Not bought"}<small>{t.live ? "Still running" : WHY[t.why]}</small></span><b className={tone(t.gain)}>{finite(t.gain) ? pct(t.gain, 1) : ["due", "late"].includes(time(t.day).phase) ? "Started, not saved" : "Starts next open"}</b></button></li>)}</ul></> : <p className="note">No {info.label.toLowerCase()} setup has started here since the fund opened.</p>}</div>
      <Panel d={d} k={k} cell={cell} i={i} hovered={at !== null} /></div></>}</Cell>;
}

function Mood({d}) {
  const g = d.regime_now, r = d.regimes[g], t = d.regime_test.table[g], usual = Object.values(d.regime_test.table), months = usual.reduce((n, x) => n + x.months, 0), rose = usual.reduce((n, x) => n + x.months * x.rose, 0) / months, last = d.dates.length - 1, a = k => d.lines[k][last], jump = d.values?.[4];
  const rows = [[d.close[last] > a("a200"), d.close[last] > a("a200") ? "The price is above its 200-day average" : "The price is below its 200-day average", `${num(d.close[last])} against ${num(a("a200"))}`], [a("a50") > a("a200"), a("a50") > a("a200") ? "Its 50-day average is above it too" : "Its 50-day average is below it", `${num(a("a50"))} against ${num(a("a200"))}`],
    [!(g.endsWith("wild")), g.endsWith("wild") ? "Its daily moves are unusually large" : "Its daily moves are normal", finite(jump) ? `Jumpier than ${share(Math.max(0, Math.min(1, jump / 3 + .5)))} of the last three years` : ""]];
  let since = last; while (since > 0 && REGIME_KEYS[d.regime[since - 1]] === g) since--;
  return <div className="learn-split mood-cell"><div><h3>Why MiDAS calls it a {r.label.toLowerCase()}</h3><ul className="checks-list">{rows.map(([ok, title, text]) => <li key={title}><i className={`mark-dot ${ok ? "" : "off"}`} /><span><b>{title}</b><small>{text}</small></span></li>)}</ul><p className="note">It has been this way since {day(d.dates[since], true)}{since === 0 ? " or earlier" : ""}.</p></div>
    <div><h3>What usually came next</h3><p>In {t.months.toLocaleString("en-US")} past months that started like this, prices rose {share(t.rose)} of the time. The figure for all months is {share(rose)}. A bad month lost about {share(Math.abs(t.bad))}, a good one made about {share(t.good)}.</p><p className="note strong">These labels are good at saying how bumpy the road is. They do not say which way it goes. In {d.regime_test.tests.toLocaleString("en-US")} tests they failed to predict direction.</p>
      <Depth from="analyst"><p className="formula">Improvement over the plain average, out of sample: direction {num(d.regime_test.skill.regime.direction, 3)}, size of swings {num(d.regime_test.skill.regime.swings, 3)}. Above zero is better.</p></Depth></div></div>;
}

export default function Explorer({id, fund}) {
  const {go} = useApp(), time = useOrderTime(), [symbol, wanted] = id.split("/"), {data: d, error, loading} = useResource(`/api/v5/quant/${symbol}`), ready = d?.symbol === symbol;
  const best = ready ? wanted && d.strategies[wanted] ? wanted : fund?.open?.[symbol]?.strategy || fund?.assets.find(a => a.symbol === symbol)?.strategies[0].strategy || "trend" : "trend", r = ready && d.regimes[d.regime_now], own = fund?.open?.[symbol], next = fund?.pending?.[symbol];
  return <div className="deck"><section className="hero"><button className="back" onClick={() => go("quant")}>Adaptive Quant</button><Segments label="ETF" value={symbol} onChange={s => go("quant", wanted ? `${s}/${wanted}` : s)} options={QUANT_ETFS.map(s => ({value: s, label: s}))} />
    {ready ? <><h1 className="spaced">{d.name}: {r.label.toLowerCase()}.</h1><p className="lead">{r.meaning} {next ? `The fund ${next.side === "buy" ? "buys" : "sells"} it ${time(next.session).short}.` : own ? `The fund holds it on ${d.strategies[own.strategy].label.toLowerCase()}, ${pct(own.now?.gain, 1)} so far.` : "The fund does not own it."}</p></> : <h1 className="spaced">{loading ? <span className="pulse">Opening {symbol}</span> : error === "Not recorded yet" ? "Nothing is recorded for this ETF yet." : "This ETF could not be opened."}</h1>}</section>
    {ready && <><Cell title="What kind of market is this?"><Mood d={d} /></Cell><Desk d={d} k={best} pick={k => go("quant", `${symbol}/${k}`)} /><Similar key={symbol} data={d} />
      <Cell title="Where these prices come from"><p>{d.series.map((x, i) => `${x.name} from ${x.from.slice(0, 4)}`).join(". Then ").replaceAll("Then The ", "Then the ")}. {d.series.length > 1 ? "The older record stands in for an ETF that did not exist yet, so its results count for half as much." : ""}</p><p className="note">{d.adjustment} Historical results are simulated and include trading costs.</p></Cell></>}</div>;
}
