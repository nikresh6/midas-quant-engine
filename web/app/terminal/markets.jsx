"use client";
import {useMemo, useState} from "react";
import {ETFS, ETF_NAMES, PORTFOLIO_NAMES, REGIMES, SLEEVES, day, finite, num, pct, plural, share, usd, visibleMarkers} from "../../lib/v5.mjs";
import {AnaloguePaths, PriceChart} from "./charts";
import {Depth, Evidence, Quiet, Regime, Section, Segments, Table, useApp, useResource} from "./ui";
import {Conditions, FillDetail} from "./funds";

const RANGES = [{value: 63, label: "3M"}, {value: 126, label: "6M"}, {value: 252, label: "1Y"}, {value: 0, label: "All"}];
const OVERLAYS = {averages: ["50 and 200-session averages", "--c3", "--c2"], channel: ["Breakout levels", "--ivory-2"], pullback: ["5-session average", "--c4"]};
const DEFAULT = ["adaptive-etf-v5", "thesis-v7", "thesis-v6", "quant-primary", "alternative-primary"];

export function MarketChart({symbol, compact}) {
  const {inspect} = useApp(), {data: market, error, loading} = useResource(`/api/v5/market/${symbol}`);
  const [range, setRange] = useState(compact ? 126 : 126), [on, setOn] = useState(["averages"]), [books, setBooks] = useState(DEFAULT), [at, setAt] = useState(null);
  const present = useMemo(() => [...new Set((market?.markers || []).map(m => m.portfolio))], [market]);
  const markers = useMemo(() => market ? visibleMarkers(market.markers, market.dates, books) : [], [market, books]);
  if (!market) return <div className="price-empty">{loading ? <span className="pulse">Loading {symbol} prices</span> : <Quiet>{error === "Not recorded yet" ? `No saved chart for ${symbol} yet. Charts are saved with each daily decision.` : `Prices could not be loaded. ${error}.`}</Quiet>}</div>;
  const i = at ?? market.dates.length - 1, before = market.close[i - 1];
  const state = market.regimes && Object.keys(REGIMES).reduce((a, b) => (market.regimes[b][i] ?? 0) > (market.regimes[a][i] ?? 0) ? b : a);
  const toggle = (list, set, v) => set(list.includes(v) ? list.filter(x => x !== v) : [...list, v]);
  return <div className="market-chart">
    <div className="readout" aria-live="off"><span className="readout-date">{day(market.dates[i], true)}</span><b className="readout-price">{usd(market.close[i])}</b>{finite(before) && <span className={`change ${market.close[i] >= before ? "up" : "down"}`}>{pct(market.close[i] / before - 1)}</span>}<span className="ohlc">Open {num(market.open[i])}, high {num(market.high[i])}, low {num(market.low[i])}</span>{state && <Regime name={state} />}</div>
    <PriceChart market={market} overlays={on} markers={markers} range={range} onHover={setAt} onMarker={m => inspect({title: "Trade detail", body: <FillDetail fill={{...m, symbol}} portfolio={m.portfolio} />})} />
    <div className="chart-tools"><Segments small label="Time range" value={range} onChange={setRange} options={RANGES} />
      {market.indicators && <div className="toggles" role="group" aria-label="Engine levels">{Object.entries(OVERLAYS).map(([k, [label, ...tokens]]) => <button key={k} aria-pressed={on.includes(k)} onClick={() => toggle(on, setOn, k)}>{tokens.map(t => <i key={t} style={{background: `var(${t})`}} />)}{label}</button>)}</div>}
      {present.length > 0 && <div className="toggles" role="group" aria-label="Whose trades to show">{present.map(p => <button key={p} aria-pressed={books.includes(p)} onClick={() => toggle(books, setBooks, p)}>{PORTFOLIO_NAMES[p] || p} trades</button>)}</div>}
    </div>
    <p className="note">{market.adjustment} {markers.length ? "Select an arrow to see why that trade happened." : "No recorded trades from the selected books in this chart."}</p>
    {markers.length > 0 && <details className="as-table"><summary>List these {plural(markers.length, "trade")}</summary><ul className="fills">{[...markers].reverse().slice(0, 40).map(m => <li key={m.id + m.portfolio}><button onClick={() => inspect({title: "Trade detail", body: <FillDetail fill={{...m, symbol}} portfolio={m.portfolio} />})}><span className={`side ${m.side}`}>{m.side === "buy" ? "Buy" : "Sell"}</span><b>{usd(m.dollars, 0)}</b><span>{PORTFOLIO_NAMES[m.portfolio]}</span><small>{m.reason?.title}</small><time>{day(m.session)}</time></button></li>)}</ul></details>}
  </div>;
}

export default function Markets({id, v5, laboratory}) {
  const {go} = useApp(), symbol = /^[A-Z]{1,5}(-[A-Z])?$/.test(id || "") ? id : "SPY", etf = ETFS.includes(symbol);
  const asset = v5?.etf?.decision?.assets.find(a => a.symbol === symbol), report = laboratory?.report, info = laboratory?.sleeves || {};
  const analogue = report?.analogues?.[symbol], moves = report?.transitions?.[symbol];
  return <><div className="model-head"><p><b>{symbol}</b> {etf ? ETF_NAMES[symbol] : "Company in the relationship model"}</p>
      <Segments label="Market" value={symbol} onChange={s => go("lab", "model/" + s)} options={[...ETFS, ...(etf ? [] : [symbol])].map(s => ({value: s, label: s}))} /></div>
    <MarketChart key={symbol} symbol={symbol} />
    {asset && <Section title={asset.base_weight - asset.target_weight > .002 ? `Cut from ${share(asset.base_weight)} to ${share(asset.target_weight)}` : `Holding the full ${share(asset.target_weight)}`} note={`Decision after the ${day(v5.etf.last_session)} close. The base weight comes from balancing risk: calmer markets get more, wilder ones less.`}>
      <div className="rules">{asset.sleeves.map(s => <article key={s.sleeve}>
        <header><h3>{SLEEVES[s.sleeve]}</h3><span className="gauge" role="img" aria-label={`${share(s.position)} in`}><i style={{width: `${s.position * 100}%`}} /></span><b>{s.position >= .999 ? "In" : s.position <= .001 ? "Out" : `${share(s.position)} in`}</b></header>
        <p>{info[s.sleeve]?.plain}</p><Conditions rows={s.conditions} />
        <p className="trust">{s.trust > .05 ? `Trusted ${share(s.trust)}: standing aside on this rule has paid in similar conditions.` : "No say yet. Standing aside on this rule has not paid after costs."}</p>
        <Depth from="math"><p className="note">Sharpe saved by standing aside {num(s.expected_sharpe)} ± {num(s.uncertainty)}, from {Math.round(s.evidence_sessions)} effective sessions aside.</p></Depth>
      </article>)}</div>
      <Depth from="math"><p className="formula">{v5.etf.decision.formula}</p><p className="formula">{share(asset.base_weight, 1)} × (1 − {num(asset.agreement)} × {num(asset.confidence)}) = {share(asset.target_weight, 1)}</p></Depth>
    </Section>}
    {analogue?.matches?.length > 0 && <Section title="When it last looked like this" aside={<Evidence kind="history" />} note={analogue.skill ? analogue.skill.r_squared <= 0 ? `Context only. In ${analogue.skill.tests} past tests this comparison predicted the next month worse than a plain average, so it never sizes a trade.` : `In ${analogue.skill.tests} past tests this comparison explained ${share(analogue.skill.r_squared, 1)} of the next month. It never sizes a trade.` : "Context only. There is too little history here to test whether it predicts anything."}>
      <AnaloguePaths data={analogue} />
      <p>{analogue.summary.positive} of {analogue.summary.count} similar periods rose over the next month. The middle outcome was {pct(analogue.summary.median, 1)}, from {pct(analogue.summary.worst, 1)} to {pct(analogue.summary.best, 1)}.</p>
      <Depth from="analyst"><dl className="facts">{Object.entries(analogue.features).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{k === "Volatility" ? share(v, 1) : pct(v, 1)}</dd></div>)}</dl></Depth>
    </Section>}
    {moves && <Depth from="analyst"><Section title="How market states change" note={`Where ${symbol} was ${moves.horizon} sessions later, counted from ${plural(moves.spells, "separate spell")}. A spell lasted ${Math.round(moves.average_spell_sessions)} sessions on average.`}>
      <Table label="Market state transitions" head={["From", ...Object.values(REGIMES).map(r => ({label: r.label, num: true})), {label: "Sessions", num: true}]}>{Object.entries(moves.rows).map(([k, r]) => <tr key={k}><td><Regime name={k} /></td>{Object.keys(REGIMES).map(j => <td key={j} className="n heat" style={{"--heat": r.to?.[j] || 0}}>{r.sessions ? share(r.to[j]) : "None"}</td>)}<td className="n">{r.sessions}</td></tr>)}</Table></Section></Depth>}
    {!etf && <Quiet>Company charts show recorded prices and trades. The five-rule model covers only the ETFs.</Quiet>}
  </>;
}
