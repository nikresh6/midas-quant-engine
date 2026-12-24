"use client";
import {useState} from "react";
import {PORTFOLIO_NAMES, REGIMES, clock, day, etfReason, finite, legacyCurve, orderStory, pct, plural, rebase, share, stamp, usd} from "../../lib/v5.mjs";
import {Lines} from "./charts";
import {Change, Check, Depth, Evidence, Quiet, Roll, Section, Segments, Table, useApp, useOrderTime} from "./ui";

export function fundSeries(family, v5, legacy) {
  const etf = family === "etf", state = etf ? v5?.etf : v5?.thesis;
  const old = legacy?.experimental_funds?.[etf ? "quant" : "alternative"];
  const model = etf ? state?.portfolios?.["adaptive-etf-v5"] : state?.portfolio, bench = etf ? state?.portfolios?.["equal-hold-v5"] : state?.benchmark;
  const list = [];
  const c = old && legacyCurve(old);
  if (c?.dates.length > 1) list.push({key: "primary", label: "Your fund", token: "--ivory", ...c});
  if (model?.curve.dates.length > 1) list.push({key: "v5", label: etf ? "Adaptive model" : "Relationship model", token: "--gold", dates: model.curve.dates, values: model.curve.equity});
  if (bench?.curve.dates.length > 1) list.push({key: "bench", label: etf ? "Equal-weight hold" : "SPY hold", token: "--ivory-3", dashed: true, dates: bench.curve.dates, values: bench.curve.equity});
  return {old, model, bench, list};
}

export function Planned({v5}) {
  const {go} = useApp();
  const rows = [["Adaptive ETF", v5?.etf?.portfolios?.["adaptive-etf-v5"], "etfs"], ["Relationship model", v5?.thesis?.portfolio, "alt"]].flatMap(([name, p, page]) =>
    Object.entries(p?.pending?.targets || {}).map(([symbol, target]) => ({name, symbol, target, now: p.holdings.find(h => h.symbol === symbol)?.weight || 0, reason: p.pending.reasons?.[symbol], to: page === "etfs" ? [page, symbol] : [page, p.pending.reasons?.[symbol]?.thesis_id]})));
  if (!rows.length) return <Quiet>No orders are waiting. Doing nothing was the decision.</Quiet>;
  return <ul className="planned">{rows.map(r => <li key={r.name + r.symbol}><button onClick={() => go(...r.to)}><span><b>{r.target < r.now ? r.target ? "Trim" : "Sell" : "Buy"} {r.symbol}</b><small>{r.reason?.title}</small></span><span className="shift">{share(r.now, 1)} to <b>{share(r.target, 1)}</b></span></button></li>)}</ul>;
}


export function FillDetail({fill, portfolio}) {
  const {go} = useApp(), r = fill.reason || {}, legacy = fill.raw_price;
  return <><p className="drawer-kicker"><Evidence kind="live" /></p>
    <h2>{fill.side === "buy" ? "Bought" : "Sold"} {usd(fill.dollars, 0)} of {fill.symbol}</h2>
    <h3>What happened</h3><p>Decided after the {day(fill.decided, true)} close and filled in software at the next open, {day(fill.session, true)}, at {usd(fill.price)}{legacy ? "" : " (adjusted for later dividends and splits)"}.{finite(fill.weight_after) && ` The position went from ${share(fill.weight_before, 1)} to ${share(fill.weight_after, 1)} of ${PORTFOLIO_NAMES[portfolio] || "the book"}.`}</p>
    <h3>Why</h3><p>{etfReason(r)}</p>{r.thesis_id && <button className="button" onClick={() => go("alt", r.thesis_id)}>Read the full thesis</button>}
    {finite(fill.realized) && <><h3>Result</h3><p><Change value={fill.realized}>{fill.realized < 0 ? "Lost" : "Made"} {usd(Math.abs(fill.realized))}</Change> after costs on the part that was sold.</p></>}
    <h3>How it is judged</h3><p>{r.thesis_id ? "Against SPY over the same days, whether or not the price rose." : portfolio?.includes("etf") || portfolio === "risk-balanced-v5" ? "The whole book is compared with the same portfolio without timing. One trade says very little on its own." : "As part of its portfolio against a passive benchmark."}</p>
    {!legacy && <Depth from="math"><h3>The arithmetic</h3><p className="formula">change = target weight × equity − current value</p><p className="formula">cost = {usd(fill.dollars)} × 0.10% = {usd(fill.cost ?? fill.dollars * .001)}</p>{r.model_id && <p className="note">Model {r.model_id}, market state {(REGIMES[r.regime]?.label || "not recorded").toLowerCase()}.</p>}<p className="note">Fill {fill.id}{fill.decision_recorded_at ? `, decision stored ${stamp(fill.decision_recorded_at)}` : ""}.</p></Depth>}
  </>;
}
export function Fills({fills, portfolio}) {
  const {inspect} = useApp(), [all, setAll] = useState(false);
  if (!fills?.length) return <Quiet>No fills recorded yet.</Quiet>;
  const shown = all ? fills : fills.slice(0, 8);
  return <><ul className="fills">{shown.map(f => <li key={f.id || f.fill_id}><button onClick={() => inspect({title: "Trade detail", body: <FillDetail fill={f} portfolio={portfolio} />})}><span className={`side ${f.side}`}>{f.side === "buy" ? "Buy" : "Sell"}</span><b>{f.symbol}</b><span>{usd(f.dollars, 0)}</span><small>{f.reason?.math_evidence ? etfReason(f.reason) : f.reason?.title}</small><time>{day(f.session)}</time></button></li>)}</ul>
    {fills.length > 8 && <button className="text-button" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${fills.length}`}</button>}</>;
}
function Holdings({portfolio}) {
  const cash = portfolio.cash / portfolio.equity;
  return <><div className="allocation" role="img" aria-label={[...portfolio.holdings.map(h => `${h.symbol} ${share(h.weight)}`), `Cash ${share(cash)}`].join(", ")}>{portfolio.holdings.map((h, i) => <span key={h.symbol} style={{flexGrow: h.weight, "--o": 1 - i * .11}}>{h.weight > .07 && h.symbol}</span>)}{cash > .005 && <span className="cash" style={{flexGrow: cash}}>{cash > .09 && "Cash"}</span>}</div>
    {portfolio.holdings.length > 0 && <Table label="Holdings" head={["Holding", {label: "Value", num: true}, {label: "Weight", num: true}, {label: "Since entry", num: true}, "Opened"]}>{portfolio.holdings.map(h => <tr key={h.symbol}><td><b>{h.symbol}</b></td><td className="n">{usd(h.value, 0)}</td><td className="n">{share(h.weight, 1)}</td><td className="n"><Change value={h.return}>{pct(h.return, 1)}</Change></td><td>{day(h.opened)}</td></tr>)}</Table>}</>;
}
function legacyPortfolio(old) {
  const holdings = Object.entries(old.positions || {}).map(([symbol, p]) => { const mark = p.mark ?? p.entry, value = p.qty * mark; return {symbol, value, weight: value / old.equity, return: mark / p.entry - 1, opened: p.entry_session}; });
  return {holdings, fills: [...(old.trades || [])].reverse().map(t => ({...t, id: t.fill_id, decided: t.intent_session, dollars: t.notional, raw_price: !t.strategy}))};
}

function Family({family, v5, legacy}) {
  const etf = family === "etf", {old, model, list} = fundSeries(family, v5, legacy), {go} = useApp();
  const state = etf ? v5?.etf : v5?.thesis, waiting = orderStory(useOrderTime()(state?.last_session)).title;
  const books = etf ? Object.entries(state?.portfolios || {}) : state ? [["thesis-v7", state.portfolio], ["spy-hold-v5", state.benchmark]] : [];
  const [book, setBook] = useState(etf ? "adaptive-etf-v5" : "thesis-v7"), chosen = books.find(([k]) => k === book)?.[1] || model;
  const aligned = rebase(etf && state ? [...list.filter(s => s.key !== "bench"), {key: "control", label: "No-timing control", token: "--c3", dates: state.portfolios["risk-balanced-v5"].curve.dates, values: state.portfolios["risk-balanced-v5"].curve.equity}, ...list.filter(s => s.key === "bench")] : list);
  const curves = etf && state ? ["adaptive-etf-v5", "risk-balanced-v5"].map(k => state.portfolios[k].curve.equity) : [];
  const twins = curves.length === 2 && curves[0].length > 1 && curves[0].every((v, i) => Math.abs(v / curves[1][i] - 1) < 1e-4);
  const legacyBook = old && legacyPortfolio(old);
  return <>
    <Section title="Everything on one scale" note={aligned.base ? `Each line starts at 100 on ${day(aligned.base, true)}, the first date they all share.${twins ? " The adaptive model sits exactly on its no-timing control, because no timing rule has earned a say yet." : ""}` : undefined}>
      {aligned.dates.length > 1 ? <Lines dates={aligned.dates} series={aligned.series} baseline={100} height={320} label="Fund comparison" /> : <Quiet>The comparison starts once every book has two recorded closes.</Quiet>}
    </Section>
    <div className="split even">
      <Section title={etf ? "Balanced ETF" : "Alternative Data"} note={v5?.funds?.[etf ? "quant" : "alternative"] ? `It now runs ${etf ? "the risk-balanced strategy" : "the relationship learner"}. This is one unbroken account since the start.` : "It moves to its new strategy at the next completed close."}>
        {old ? <><div className="fund-value"><Roll className="value" text={usd(old.equity)} /><Change value={old.equity / old.capital - 1}>{pct(old.equity / old.capital - 1)} since start</Change></div>
          {old.valuation_complete === false && <p className="note warn">One or more prices are missing, so this value is not complete.</p>}
          {legacyBook.holdings.length ? <Table label="Main fund holdings" head={["Holding", {label: "Value", num: true}, {label: "Since entry", num: true}]}>{legacyBook.holdings.map(h => <tr key={h.symbol}><td><b>{h.symbol}</b></td><td className="n">{usd(h.value, 0)}</td><td className="n"><Change value={h.return}>{pct(h.return, 1)}</Change></td></tr>)}</Table> : <Quiet>All cash. No opportunity has met its rules.</Quiet>}
          <h3>Recorded trades</h3><Fills fills={legacyBook.fills} portfolio={etf ? "quant-primary" : "alternative-primary"} />
          <Depth from="analyst"><p className="note">Results from the old rules use raw prices and leave out dividends. Everything since the switch includes them.</p></Depth>
          <p className="actions"><a className="text-button" href="/classic">Open the full v4 records</a></p>
        </> : <Quiet>The main fund record could not be read. Its saved history is not affected.</Quiet>}
      </Section>
      <Section title="The clean test books" note="Separate $10,000 books that began with cash. They judge each strategy without your fund's old holdings.">
        {chosen ? <><Segments label="Model book" small value={book} onChange={setBook} options={books.map(([k, p]) => ({value: k, label: p.label}))} />
          <div className="fund-value"><Roll className="value" text={usd(chosen.equity)} /><Change value={chosen.total_return}>{pct(chosen.total_return)} over {plural(chosen.sessions, "session")}</Change></div>
          <p className="note">{chosen.policy}</p><Holdings portfolio={chosen} />
          <dl className="facts"><div><dt>Now below its peak</dt><dd>{share(Math.abs(chosen.drawdown), 1)}</dd></div><div><dt>Deepest fall so far</dt><dd>{share(Math.abs(chosen.max_drawdown), 1)}</dd></div><div><dt>Trading costs paid</dt><dd>{usd(chosen.costs)}</dd></div>{chosen.comparison && <div><dt>Against {etf ? "equal-weight hold" : "SPY hold"}</dt><dd><Change value={chosen.comparison.excess}>{pct(chosen.comparison.excess)}</Change></dd></div>}{!etf && chosen.matched && <div><dt>Against SPY at the same exposure</dt><dd><Change value={chosen.matched.excess}>{pct(chosen.matched.excess)}</Change></dd></div>}</dl>
          {!etf && chosen.matched && <p className="note">The book was {share(chosen.matched.average_invested)} invested on average. The second comparison removes the credit or blame for simply holding cash, so it is the fairer test of stock picking.</p>}
          {chosen.sessions < 252 && <Depth from="analyst"><p className="note">Annualised return and Sharpe are hidden until a full year exists. On {plural(chosen.sessions, "session")} they would be mostly noise.</p></Depth>}
          {chosen.sessions >= 252 && chosen.performance && <Depth from="analyst"><dl className="facts"><div><dt>Annual volatility</dt><dd>{share(chosen.performance.annual_volatility, 1)}</dd></div><div><dt>Sharpe ratio</dt><dd>{chosen.performance.sharpe.toFixed(2)}</dd></div></dl></Depth>}
          <h3>Recorded trades</h3><Fills fills={chosen.fills} portfolio={book} /></> : <Quiet>The model book starts with the first completed close after release.</Quiet>}
      </Section>
    </div>
    {etf && state && <Section title="Has timing earned anything?" note={state.promotion.note}><ul className="checks">{state.promotion.checks.map((c, i) => <li key={c.label}><Check passed={c.passed} delay={i * 90} /><span>{c.label}</span><b>{i === 0 ? c.value : pct(c.value, 1)}</b></li>)}</ul></Section>}
    <div className="split even"><Section title={waiting}><Planned v5={etf ? {etf: state} : {thesis: state}} /></Section>
      <Section title="Missed closes">{state?.gaps?.length ? <ul className="plain">{state.gaps.slice(-6).reverse().map((g, i) => <li key={i}><b>{g.from ? `${day(g.from)} to ${day(g.to)}` : plural(g.sessions.length, "session")}</b><p>{g.effect}</p></li>)}</ul> : <Quiet>None. Every close since the start was recorded on time.</Quiet>}</Section></div>
    {!etf && <p><button className="text-button" onClick={() => go("alt")}>Browse every idea, including the ones it passed on</button></p>}
  </>;
}

function Intraday({data}) {
  if (!data) return <Section title="Intraday experiment"><Quiet>No session recorded yet. It starts on the first trading day after release and waits for 14 prior days of 30-minute prices.</Quiet></Section>;
  const latest = data.marks.at(-1);
  return <><Section title="Intraday experiment" aside={<Evidence kind="live" />} note="Buys SPY or QQQ only when the price leaves its ordinary range for that time of day. Always in cash overnight. This is its own $10,000. Adaptive Quant copies it with a small share of its money.">
      <div className="fund-value"><Roll className="value" text={usd(data.equity)} /><Change value={data.equity / data.capital - 1}>{pct(data.equity / data.capital - 1)} over {plural(data.history.length, "session")}</Change></div>
      <Lines dates={data.history.map(h => h.session)} series={[{key: "i", label: "Intraday book", token: "--c1", values: data.history.map(h => h.equity)}]} baseline={data.capital} format={v => usd(v, 0)} label="Intraday book value" height={230} />
      <p className="note">Free market data arrives 15 minutes late, so each half-hour is judged about 16 to 21 minutes afterwards and filled later still. That delay may erase the effect. This book exists to find out.{data.missed ? ` ${plural(data.missed, "session")} had to be closed out late.` : ""}</p>
    </Section>
    {latest && <Section title={`Latest reading, ${day(latest.session)} at ${clock(latest.minute)}`}><div className="split even">{Object.entries(latest.judgements).map(([s, j]) => <div key={s}><h3>{s}: {{enter: "enter", exit: "exit", hold: "keep holding", wait: "wait", no_data: "not enough data"}[j.action]}</h3>{j.conditions && <Conditions rows={j.conditions} />}</div>)}</div></Section>}
    <Section title="Trades">{data.trades.length ? <Table label="Intraday trades" head={["Day", "Fund", "In", "Out", {label: "After costs", num: true}, "Exit"]}>{data.trades.map((t, i) => <tr key={i}><td>{day(t.session)}</td><td><b>{t.symbol}</b></td><td>{clock(t.entry_minute)}</td><td>{clock(t.exit_minute)}</td><td className="n"><Change value={t.net_return}>{pct(t.net_return)}</Change></td><td>{t.why}</td></tr>)}</Table> : <Quiet>No trades yet. Most days should have none.</Quiet>}</Section></>;
}
export function Conditions({rows, compact}) {
  const show = v => Math.abs(v) >= 100 ? v.toLocaleString("en-US", {maximumFractionDigits: 2}) : v.toFixed(Math.abs(v) < 1 ? 3 : 2);
  return <ul className="conditions">{rows.map((c, i) => <li key={c.condition}><Check passed={c.passed} delay={i * 60} /><span>{c.condition}</span>{!compact && <Depth from="analyst"><code>{c.passed ? `${show(c.left)} ${c.operator} ${show(c.right)}` : `${show(c.left)}, needs ${c.operator} ${show(c.right)}`}</code></Depth>}</li>)}</ul>;
}
const VIEWS = {etf: "ETF strategies", company: "Relationship model", intraday: "Intraday"};
export default function Funds({id, v5, legacy}) {
  const {go} = useApp(), view = Object.hasOwn(VIEWS, id || "") ? id : "etf";
  return <><Segments label="Experiment" value={view} onChange={v => go("lab", "experiments/" + v)} options={Object.entries(VIEWS).map(([value, label]) => ({value, label}))} />
    {view === "intraday" ? <Intraday data={v5?.intraday} /> : <Family key={view} family={view} v5={v5} legacy={legacy} />}</>;
}
