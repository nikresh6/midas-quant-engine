"use client";
import { useState, useEffect, useCallback, useRef } from "react";
import { strategyRows, rankedStrategies } from "../lib/strategy-data.mjs";
import { provenanceForStrategy } from "../lib/strategy-provenance.mjs";
import {
  assess,
  assessEvaluation,
  rankEvidence,
  fundComparisons,
  latestEvaluations,
  researchFeedback,
  FUNDS,
} from "../lib/assessment.mjs";

const NAV = ["Overview", "Strategies", "Research lab", "Market data", "System"];
const FUND_NAMES = {
  SPY: "US large cap",
  QQQ: "Nasdaq 100",
  IWM: "US small cap",
  TLT: "Long US Treasuries",
  GLD: "Gold",
};
const number = (n, digits = 0) =>
  Number.isFinite(n)
    ? new Intl.NumberFormat("en-US", { maximumFractionDigits: digits }).format(
        n,
      )
    : "Not available";
const pct = (n) =>
  Number.isFinite(n)
    ? new Intl.NumberFormat("en-US", {
        style: "percent",
        maximumFractionDigits: 1,
      }).format(n)
    : "Not available";
const dollars = (n) =>
  Number.isFinite(n)
    ? new Intl.NumberFormat("en-US", {
        style: "currency",
        currency: "USD",
        maximumFractionDigits: 0,
      }).format(n)
    : "Not available";
const when = (s, time = false) => {
  if (!s) return "Not recorded";
  const stamp =
    s.length > 10 && !/Z$|[+-]\d\d:\d\d$/.test(s)
      ? s.replace(" ", "T") + "Z"
      : s;
  const d = new Date(stamp.length === 10 ? stamp + "T12:00:00Z" : stamp);
  return Number.isNaN(+d)
    ? "Not recorded"
    : new Intl.DateTimeFormat("en-US", {
        timeZone: "America/New_York",
        month: "short",
        day: "numeric",
        year: "numeric",
        ...(time ? { hour: "numeric", minute: "2-digit" } : {}),
      }).format(d);
};
const label = (row) =>
  `${row.symbol} · ${row.family.replaceAll("_", " ")} ${row.fast}/${row.slow}`;
const strategyExplanation = (row) => {
  const {fast, slow, family} = row;
  return {
    trend: `Invests when the average of the last ${fast} closes is above the ${slow}-close average. Otherwise holds cash.`,
    reversion: `Looks for a pullback below the ${fast}-close average while price stays within 6% of the ${slow}-close average.`,
    breakout: `Invests after a new ${fast}-bar high when price is also above its ${slow}-close average.`,
    momentum: `Invests when price has risen over both the ${fast}-bar and roughly ${slow}-bar windows.`,
    volatility: `Looks for a ${fast}-bar breakout when volatility over the ${slow}-close window is within the preset range.`,
    variance_ratio: `Checks whether ${fast}-bar moves show statistical persistence in the latest ${slow} closes, together with positive drift.`,
  }[family] || "Uses a registered signal computed from completed market bars.";
};
const tone = (n) =>
  Number.isFinite(n) ? (n > 0 ? "positive" : n < 0 ? "negative" : "") : "muted";
function Empty({ title, children }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}
function Heading({ kicker, title, children }) {
  return (
    <div className="section-heading">
      <div>
        <p className="eyebrow">{kicker}</p>
        <h2>{title}</h2>
      </div>
      {children}
    </div>
  );
}
function Score({ value, large = false }) {
  return (
    <span className={"score " + (large ? "score-large" : "")}>
      <strong>{value ?? "N/A"}</strong>
      {value !== null && value !== undefined && <span> / 100</span>}
    </span>
  );
}
function StatusStrip({ data }) {
  const h = data?.research_health;
  const status =
    {
      healthy: "Responding",
      outside_window: "Outside research hours",
      stale: "Heartbeat overdue",
      degraded: "Needs attention",
      unverified: "Unverified",
      storage_unavailable: "Storage unavailable",
    }[h?.status] || "Unverified";
  return (
    <div className="status-strip">
      <span>
        <span
          className={
            "dot " +
            (["healthy", "outside_window"].includes(h?.status) ? "good" : "")
          }
        />
        Research loop <b>{status}</b>
      </span>
      <span>
        Last completed <b>{when(h?.last_completed_at, true)} ET</b>
      </span>
      <span>
        Paper orders{" "}
        <b>{data?.paper_execution_enabled ? "Opt-ins enabled" : "Disabled"}</b>
      </span>
    </div>
  );
}
function MarketMatching({ data }) {
  const [symbol, setSymbol] = useState("SPY");
  const report = data?.market_matching?.[symbol];
  const decision = report?.latest;
  const forward = report?.forward;
  const ledger = data?.paper_reconciliation;
  return (
    <section className="panel matching-panel">
      <Heading kicker="MARKET MATCHING" title="What would MiDAS choose today?">
        <label>Fund <select aria-label="Market matching fund" value={symbol} onChange={e => setSymbol(e.target.value)}>
          {Object.keys(FUND_NAMES).map(s => <option key={s} value={s}>{s}</option>)}
        </select></label>
      </Heading>
      {!report ? <Empty title="No market-matching run recorded">
        This model needs a completed daily research run. No decision or forward return is invented.
      </Empty> : <>
        <div className="matching-decision">
          <div><span className="eyebrow">SHADOW DECISION</span>
            <h3>{decision?.signal > 0 ? "Observe a long position" : "Hold cash"}</h3>
            <p>{decision?.reason}. Rule: {decision?.selected_rule}. Data through {when(report.last_bar)}.</p>
          </div>
          <div><span className="eyebrow">INDEPENDENT FORWARD SESSIONS</span>
            <strong>{number(forward?.sessions)} / 60</strong>
            <p>{number(forward?.active_sessions)} active sessions. Simulated observations, not broker fills.</p>
          </div>
        </div>
        <dl className="fact-list">
          <div><dt>Historical diagnostic return</dt><dd>{pct(report.historical?.total_return)}</dd></div>
          <div><dt>Historical worst drawdown</dt><dd>{pct(report.historical?.max_drawdown)}</dd></div>
          <div><dt>Observed forward return</dt><dd>{pct(forward?.metrics?.total_return)}</dd></div>
          <div><dt>Frozen training ends</dt><dd>{when(report.training_end)}</dd></div>
        </dl>
        <details><summary>{number(decision?.match_count)} historical matches. Inspect the evidence</summary>
          <p className="section-note">Matches compare trend, volatility and drawdown. Lower distance means a closer match, not a higher chance of profit. Nearby episodes are separated by at least ten sessions.</p>
          <div className="table-scroll"><table><thead><tr><th>Historical state</th><th>Outcome known by</th><th>Distance</th></tr></thead>
            <tbody>{(decision?.matches || []).map(m => <tr key={m.date}><td>{when(m.date)}</td><td>{when(m.label_end)}</td><td>{number(m.distance,2)}</td></tr>)}</tbody>
          </table></div>
          <p className="section-note">Current measurements</p>
          <dl className="fact-list">{Object.entries(decision?.features || {}).map(([k,v]) => <div key={k}><dt>{k}</dt><dd>{pct(v)}</dd></div>)}</dl>
          <div className="table-scroll"><table><thead><tr><th>Rule</th><th>Matched five-session return</th><th>Uncertainty-penalized score</th></tr></thead>
            <tbody>{(decision?.scores || []).map(x => <tr key={x.rule}><td>{x.rule}</td><td>{pct(x.mean_5_session_return)}</td><td>{pct(x.penalized_score)}</td></tr>)}</tbody>
          </table></div>
        </details>
        <div className="matching-blockers"><h3>Before paper orders can start</h3>
          <ul>{(report.readiness?.blockers || []).map(b => <li key={b}>{b}</li>)}</ul>
        </div>
        <p className="section-note">Historical tests reuse an existing holdout. Forward results use a full-bar execution delay and 16 bps per active session. Neither is actual paper P&amp;L. A 50% annual return is not an established expectation.</p>
      </>}
      <p className="section-note">Paper ledger: {ledger?.status || "Not checked"}.
        {ledger?.status === "reconciled" ? ` Sleeve equity ${dollars(ledger.equity)}. Cash ${dollars(ledger.cash)}. Pending orders ${ledger.pending_orders?.length || 0}.` : ` ${ledger?.reason || "Broker fill reconciliation has not been verified."}`}
        {" "}Checked {when(ledger?.checked_at,true)}. {data?.paper_execution_enabled ? "Paper execution authorized, subject to fund gates." : "Order execution remains disabled."}
      </p>
    </section>
  );
}
function Overview({ data, rows, openStrategy }) {
  const funds = fundComparisons(rows),
    ranked = rankEvidence(rows).filter((x) => x.assessment.score !== null);
  const leader = ranked[0],
    a = leader?.assessment;
  const full = ranked.filter((x) => x.assessment.score === 100).length;
  const adaptive = data?.adaptive_learning;
  return (
    <>
      <MarketMatching data={data} />
      <section className="review-lead">
        <div>
          <p className="eyebrow">DAILY STRATEGY REVIEW</p>
          <h2>
            {!ranked.length
              ? "Waiting for completed tests"
              : full
                ? "Historical finalists to inspect"
                : "Strategies still need evidence"}
          </h2>
          <p>
            {!ranked.length
              ? "Saved research will appear here when the engine returns completed evaluations."
              : `${ranked.length} daily variants assessed. ${full} passed every historical checklist item. Forward results remain a separate requirement.`}
          </p>
          <button className="button" onClick={() => openStrategy(leader?.row)}>
            Review strategies <span aria-hidden="true">→</span>
          </button>
        </div>
        <div className="lead-assessment">
          <span className="eyebrow">HIGHEST HISTORICAL SCORE</span>
          <Score value={a?.score} large />
          <b>{leader ? label(leader.row) : "No scored candidate"}</b>
          <p>
            {a?.next || "No score is assigned without a saved test result."}
          </p>
          <span className="quiet">
            Data through {when(a?.evidence?.asof)}. Checklist score, not a
            chance of profit.
          </span>
        </div>
      </section>
      <section className="panel">
        <Heading kicker="DAILY SELF-IMPROVEMENT" title="Training-only challenger research">
          <span className="quiet">Research only, never automatic paper approval</span>
        </Heading>
        {!adaptive ? (
          <p className="section-note">
            No verified adaptive-learning run is saved. Repeated backtests alone
            do not create improved strategies.
          </p>
        ) : (
          <p className="section-note">
            {when(adaptive.date)}: {String(adaptive.status || "UNKNOWN").replaceAll("_", " ")}.
            {" "}Screened {adaptive.proposals_screened ?? 0} parameter challengers
            against training-only data. Registered library:
            {" "}{adaptive.strategy_count_before ?? "?"} to
            {" "}{adaptive.strategy_count_after ?? "?"} configurations.
            {adaptive.accepted
              ? ` New research challenger: ${adaptive.accepted.family} ${adaptive.accepted.fast}/${adaptive.accepted.slow}.`
              : " No challenger was admitted this run."}
            {" "}Protected holdout and forward records are not used to tune challengers.
            New variants start their own forward observation history.
          </p>
        )}
      </section>
      <section className="panel">
        <Heading
          kicker="FIVE FUND COMPARISON"
          title="Best historical candidate per fund"
        >
          <span className="quiet">Daily bars only</span>
        </Heading>
        <p className="section-note">
          This scores the evidence for a strategy, not the quality of an ETF.
          Click a fund to inspect its tests.
        </p>
        <div className="table-scroll">
          <table className="fund-table">
            <thead>
              <tr>
                <th scope="col">Fund</th>
                <th scope="col">Best candidate</th>
                <th scope="col">Score</th>
                <th scope="col">Total test return</th>
                <th scope="col">Forward sessions</th>
                <th scope="col">Assessment</th>
              </tr>
            </thead>
            <tbody>
              {funds.map(({ symbol, count, best }) => (
                <tr key={symbol}>
                  <td>
                    <button
                      className="text-button fund-button"
                      onClick={() => openStrategy(best?.row, symbol)}
                    >
                      {symbol}
                      <small>{FUND_NAMES[symbol]}</small>
                    </button>
                  </td>
                  <td>
                    {best
                      ? `${best.row.family.replaceAll("_", " ")} ${best.row.fast}/${best.row.slow}`
                      : "Awaiting tests"}
                    <small>
                      {count} evaluated variants ·{" "}
                      {when(best?.assessment.evidence?.asof)}
                    </small>
                  </td>
                  <td>
                    <Score value={best?.assessment.score} />
                  </td>
                  <td className={tone(best?.assessment.oos?.total_return)}>
                    {pct(best?.assessment.oos?.total_return)}
                    <small>
                      Since{" "}
                      {when(
                        best?.assessment.evidence?.holdout_start ??
                          best?.assessment.evidence?.result?.holdout_start,
                      )}
                    </small>
                  </td>
                  <td>
                    {best?.assessment.forward?.observations ?? 0}
                    <span className="quiet"> / 60</span>
                  </td>
                  <td>{best?.assessment.status || "Awaiting test"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <div className="split">
        <section className="panel">
          <Heading
            kicker="WHAT IS LEARNING"
            title="Parameters first. New sessions next."
          />
          <ol className="process-list">
            <li>
              <b>Select for resilience</b>
              <span>
                The first 55% of prices test each candidate at base cost,
                higher cost and delayed execution across up to 100 historical
                checks. Weak periods reduce its training rank.
              </span>
            </li>
            <li>
              <b>Inspect historical weaknesses</b>
              <span>
                Compare costs, buy and hold, consistency and stress. Re-running
                the same bars adds no new forward evidence.
              </span>
            </li>
            <li>
              <b>Grade saved signals prospectively</b>
              <span>
                At least 60 independently observed daily sessions are required.
                Shadow results model returns, not broker fills.
              </span>
            </li>
          </ol>
        </section>
        <Account data={data} />
      </div>
    </>
  );
}
function Account({ data }) {
  return (
    <section className="panel account-panel">
      <Heading
        kicker="ALPACA PAPER"
        title="Account is separate from research"
      />
      <dl className="fact-list">
        <div>
          <dt>Broker connection</dt>
          <dd>
            {data?.broker_status === "connected" ? "Connected" : "Not verified"}
          </dd>
        </div>
        <div>
          <dt>Whole paper account</dt>
          <dd>{dollars(data?.account?.equity)}</dd>
        </div>
        <div>
          <dt>Midas paper sleeve cap</dt>
          <dd>$1,000</dd>
        </div>
        <div>
          <dt>Verified open positions</dt>
          <dd>
            {data?.broker_status === "connected"
              ? number(data?.positions?.length ?? 0)
              : "Not verified"}
          </dd>
        </div>
        <div>
          <dt>Live-money orders</dt>
          <dd>Prohibited</dd>
        </div>
      </dl>
      <p className="quiet">
        The broker balance is simulated capital. It is not strategy profit or
        the amount Midas can allocate.
      </p>
      {!!data?.positions?.length && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Holding</th>
                <th scope="col">Market value</th>
                <th scope="col">Unrealized P&amp;L</th>
              </tr>
            </thead>
            <tbody>
              {data.positions.map((p) => (
                <tr key={p.symbol}>
                  <td>{p.symbol}</td>
                  <td>{dollars(p.market_value)}</td>
                  <td>{dollars(p.unrealized_pl)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
function StrategyDetail({ row, period }) {
  if (!row)
    return (
      <aside className="panel detail">
        <Empty title="Choose a strategy">
          Your selected strategy's evidence appears here.
        </Empty>
      </aside>
    );
  const a = assess(row, period),
    e = a.evidence,
    d = a.diagnostics,
    f = a.forward,
    provenance = provenanceForStrategy(row);
  return (
    <aside className="panel detail" id="strategy-detail" tabIndex={-1}>
      <a className="back-to-candidates" href="#candidate-register">
        ← Back to candidates
      </a>
      <p className="eyebrow">
        SELECTED STRATEGY ·{" "}
        {period === "midday"
          ? "MIDDAY DAILY-BAR TEST"
          : period.toUpperCase() + " BARS"}
      </p>
      <h2>{label(row)}</h2>
      <p className="strategy-explanation">{strategyExplanation(row)} A bar is one {period === "hourly" ? "hour" : "trading session"} in this view.</p>
      <section className="panel" aria-label="Strategy provenance and rules">
        <p className="eyebrow">WHERE THIS STRATEGY CAME FROM</p>
        <h3>{provenance.source_title}</h3>
        <p><b>Origin:</b> {provenance.source_type}</p>
        <p className="quiet">{provenance.source_status}</p>
        <p className="quiet">{provenance.variant_status}</p>
        {provenance.source_url && (
          <p><a href={provenance.source_url} target="_blank" rel="noopener noreferrer">Read verified source</a></p>
        )}
        <h3>What it actually does</h3>
        <p>{provenance.mechanism}</p>
        <p><b>Parameters:</b> {row.fast} short bars and {row.slow} long bars. In this view, one bar is {period === "hourly" ? "one hour" : "one completed trading day"}.</p>
        <p><b>Trade timing:</b> The signal is calculated after a completed bar and modeled as held on the following bar. Otherwise the strategy holds cash.</p>
        <p><b>Where it can fail:</b> {provenance.risk}</p>
        <p className="quiet">The idea's origin is different from the Alpaca price-data source. Unverified Reddit, TikTok, or publication claims are never shown as facts.</p>
      </section>
      <p className="quiet">
        Test {when(e?.holdout_start ?? e?.result?.holdout_start)} to{" "}
        {when(e?.asof)}. Returns are cumulative, not annual.
      </p>
      <div className="assessment-heading">
        <Score value={a.score} large />
        <span className="assessment-status">{a.status}</span>
      </div>
      <p className="assessment-reason">{a.next}</p>
      <div className="score-track" aria-hidden="true">
        <span style={{ width: `${a.score ?? 0}%` }} />
      </div>
      <p className="quiet">
        {a.known} of 7 checks available.{" "}
        {a.capped ? "Score capped at 39 for insufficient trade evidence. " : ""}
        Missing checks earn no points. This is not a profit probability.
      </p>
      <dl className="metrics">
        <div>
          <dt>Historical test return</dt>
          <dd className={tone(a.oos?.total_return)}>
            {pct(a.oos?.total_return)}
          </dd>
        </div>
        <div>
          <dt>Buy and hold return</dt>
          <dd>{pct(a.baseline?.total_return)}</dd>
        </div>
        <div>
          <dt>Worst test drawdown</dt>
          <dd className={tone(a.oos?.max_drawdown)}>
            {pct(a.oos?.max_drawdown)}
          </dd>
        </div>
        <div>
          <dt>New test entries</dt>
          <dd>{number(a.entries)}</dd>
        </div>
      </dl>
      <HistoryCoverage coverage={e?.data_coverage ?? e?.result?.data_coverage}
        periods={e?.trial?.period_diagnostics ?? e?.result?.period_diagnostics} />
      <TrainingReview training={a.training} selected={e?.selected} informative={e?.trial?.informative ?? e?.result?.selection_informative} />
      <details className="disclosure" open>
        <summary>How this score is calculated</summary>
        <ul className="check-list">
          {a.checks.map((c) => (
            <li key={c.id}>
              <div>
                <span className={"check-state " + c.status}>
                  {c.status === "pass"
                    ? "Pass"
                    : c.status === "fail"
                      ? "Fail"
                      : "Missing"}
                </span>
                <b>{c.title}</b>
                <span className="mono">
                  {c.points}/{c.weight}
                </span>
              </div>
              <p>{c.explanation}</p>
            </li>
          ))}
        </ul>
      </details>
      <details className="disclosure">
        <summary>Costs, timing and test windows</summary>
        <dl className="fact-list">
          <div>
            <dt>Base cost, 8 bps</dt>
            <dd>{pct(d?.cost_bps?.["8"]?.total_return)}</dd>
          </div>
          <div>
            <dt>Double cost, 16 bps</dt>
            <dd>{pct(d?.cost_bps?.["16"]?.total_return)}</dd>
          </div>
          <div>
            <dt>Four times cost, 32 bps</dt>
            <dd>{pct(d?.cost_bps?.["32"]?.total_return)}</dd>
          </div>
          <div>
            <dt>One extra bar of delay</dt>
            <dd>{pct(d?.one_bar_delay?.total_return)}</dd>
          </div>
          <div>
            <dt>Stress scenarios</dt>
            <dd>{number(a.stress?.simulations)}</dd>
          </div>
          <div>
            <dt>Stress Sharpe, lower 5%</dt>
            <dd>{number(a.stress?.sharpe_p05, 2)}</dd>
          </div>
          <div>
            <dt>Training fold score</dt>
            <dd>{number(e?.trial?.score, 2)}</dd>
          </div>
          <div>
            <dt>Test starts</dt>
            <dd>{when(e?.holdout_start ?? e?.result?.holdout_start)}</dd>
          </div>
          <div>
            <dt>Data through</dt>
            <dd>{when(e?.asof)}</dd>
          </div>
        </dl>
        <p className="quiet">
          Costs apply to every position change. The test inherits the position
          at the training boundary. Buy and hold pays one entry cost. Cash earns
          zero. No final liquidation is assumed.
        </p>
        {period === "hourly" && (
          <p className="caution">
            Legacy hourly Sharpe uses a 252-bar scale. It is not an annual
            hourly Sharpe and should not be compared with daily values.
          </p>
        )}
        {!d && (
          <p className="caution">
            This saved evaluation predates the detailed diagnostics. New
            completed evaluations will populate them after the backend update.
          </p>
        )}
        <p className="quiet">
          Historical test results are repeatedly inspected and are not a fresh,
          independent holdout. Bootstrap scenarios are resamples of the same
          history.
        </p>
      </details>
      <section className="forward-section">
        <p className="eyebrow">INDEPENDENT FORWARD CHECK</p>
        {period === "daily" ? (
          <>
            <div className="forward-heading">
              <b>
                {f?.observations ?? 0}
                <span className="quiet"> / 60 sessions</span>
              </b>
              <span>
                {f?.eligible_shadow
                  ? "Forward gate passed"
                  : "Forward gate not passed"}
              </span>
            </div>
            <progress
              aria-label="Independent forward sessions"
              max="60"
              value={Math.min(60, f?.observations ?? 0)}
            />
            <p className="quiet">
              {f?.observations
                ? `Modeled return ${pct(f.return)}. Worst drawdown ${pct(f.max_drawdown)}. Last saved signal ${when(f.latest_bar)}.`
                : "No graded daily outcomes returned for this strategy."}{" "}
              These sessions do not add points to the historical score.
            </p>
          </>
        ) : (
          <p className="quiet">
            This view has no independent {period} forward track. Daily shadow
            results are not borrowed for it.
          </p>
        )}
      </section>
    </aside>
  );
}
function Strategies({ rows, initial }) {
  const [period, setPeriod] = useState(initial?.period || "daily"),
    [sort, setSort] = useState("evidence"),
    [symbol, setSymbol] = useState(initial?.symbol || "all"),
    [query, setQuery] = useState(""),
    [selected, setSelected] = useState(initial?.key || null),
    [page, setPage] = useState(0);
  const filtered = rows.filter(
    (r) =>
      (symbol === "all" || r.symbol === symbol) &&
      r.key.toLowerCase().includes(query.toLowerCase()),
  );
  const ranked =
    sort === "evidence"
      ? rankEvidence(filtered, period).map((x) => x.row)
      : rankedStrategies(filtered, period, sort);
  const chosen = ranked.find((r) => r.key === selected) || ranked[0],
    pages = Math.max(1, Math.ceil(ranked.length / 10)),
    current = Math.min(page, pages - 1);
  const reset = (setter) => (event) => {
    setter(event.target.value);
    setPage(0);
  };
  const select = (row) => {
    setSelected(row.key);
    if (window.matchMedia("(max-width: 1000px)").matches) {
      requestAnimationFrame(() => {
        const panel = document.getElementById("strategy-detail");
        panel?.scrollIntoView({ block: "start" });
        panel?.focus({ preventScroll: true });
      });
    }
  };
  return (
    <>
      <div className="page-intro">
        <h2>Compare evidence, then inspect the trade-off.</h2>
        <p>
          Scores rank historical checks for review. The engine still selects
          parameters using training folds only. A high score does not authorize
          trading.
        </p>
      </div>
      <div className="filters">
        <label>
          Test frequency
          <select
            aria-label="Test frequency"
            value={period}
            onChange={reset(setPeriod)}
          >
            <option value="daily">Daily bars</option>
            <option value="hourly">Hourly bars</option>
            <option value="midday">Midday daily-bar test</option>
          </select>
        </label>
        <label>
          Order by
          <select aria-label="Order by" value={sort} onChange={reset(setSort)}>
            <option value="evidence">Historical score / 100</option>
            <option value="training">Training fold score</option>
            <option value="holdout">Historical test return</option>
          </select>
        </label>
        <label>
          Fund
          <select aria-label="Fund" value={symbol} onChange={reset(setSymbol)}>
            <option value="all">All five funds</option>
            {FUNDS.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label className="search-field">
          Find a strategy
          <input
            type="search"
            aria-label="Find a strategy"
            placeholder="Trend, reversion, 20:80…"
            value={query}
            onChange={reset(setQuery)}
          />
        </label>
      </div>
      <div className="strategy-workspace">
        <section
          className="panel candidates"
          id="candidate-register"
          tabIndex={-1}
        >
          <Heading
            kicker="CANDIDATE REGISTER"
            title={`${ranked.length} variants`}
          >
            <span className="quiet">
              {period === "hourly" ? "Hourly evidence" : "Daily-bar evidence"}
            </span>
          </Heading>
          {ranked.length ? (
            <>
              <div className="table-scroll">
                <table className="strategy-table">
                  <thead>
                    <tr>
                      <th scope="col">Strategy</th>
                      <th scope="col">Score</th>
                      <th scope="col">Test return</th>
                      <th scope="col">Entries</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ranked
                      .slice(current * 10, current * 10 + 10)
                      .map((r, i) => {
                        const a = assess(r, period);
                        return (
                          <tr
                            key={r.key}
                            className={
                              r.key === chosen?.key ? "selected-row" : ""
                            }
                          >
                            <td>
                              <button
                                className="text-button strategy-button"
                                aria-pressed={r.key === chosen?.key}
                                onClick={() => select(r)}
                              >
                                <span className="row-index">
                                  {current * 10 + i + 1}
                                </span>
                                <span>
                                  <b>
                                    {r.symbol} · {r.family.replaceAll("_", " ")}
                                  </b>
                                  <small>
                                    {r.fast}/{r.slow} · {a.status}
                                  </small>
                                </span>
                              </button>
                            </td>
                            <td>
                              <Score value={a.score} />
                            </td>
                            <td className={tone(a.oos?.total_return)}>
                              {pct(a.oos?.total_return)}
                            </td>
                            <td>{number(a.entries)}</td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              </div>
              <div className="pagination">
                <span>
                  {current * 10 + 1}–
                  {Math.min(ranked.length, current * 10 + 10)} of{" "}
                  {ranked.length}
                </span>
                <div>
                  <button
                    className="button secondary"
                    disabled={current === 0}
                    onClick={() => setPage(current - 1)}
                  >
                    Previous
                  </button>
                  <button
                    className="button secondary"
                    disabled={current === pages - 1}
                    onClick={() => setPage(current + 1)}
                  >
                    Next
                  </button>
                </div>
              </div>
            </>
          ) : (
            <Empty title="No matching strategies">
              Try another fund or clear your search. Untested variants have no
              score.
            </Empty>
          )}
          <p className="section-note">
            Scores reward passed checks using fixed weights. Missing evidence
            reduces the available points. Too few trades caps the score at 39;
            no trades scores 0.
          </p>
        </section>
        <StrategyDetail row={chosen} period={period} />
      </div>
    </>
  );
}
function HistoryCoverage({ coverage, periods }) {
  if (!coverage) return <p className="section-note">This saved test does not record its full data range. Rerun after the history update to see verified coverage.</p>;
  const rows = [...(periods?.regimes || []), ...(periods?.rolling_holdout || [])];
  return <section aria-label="Historical data coverage">
    <h3>History used in this test</h3>
    <dl className="fact-list">
      <div><dt>Actual history</dt><dd>{when(coverage.first_bar)} to {when(coverage.last_bar)}</dd></div>
      <div><dt>Observed bars</dt><dd>{number(coverage.bars)} · {coverage.timeframe}</dd></div>
      <div><dt>Price source</dt><dd>Alpaca {coverage.feed?.toUpperCase()} · {coverage.adjustment} adjustments</dd></div>
      <div><dt>Training, first 55%</dt><dd>{when(coverage.training_start)} to {when(coverage.training_end)}</dd></div>
      <div><dt>Holdout, final 45%</dt><dd>{when(coverage.holdout_start)} to {when(coverage.last_bar)}</dd></div>
    </dl>
    {rows.length > 0 && <details className="disclosure">
      <summary>Market periods and rolling holdout results</summary>
      <p className="section-note">These diagnostics use the saved strategy parameters. Training and mixed periods are not out of sample. Rolling windows overlap and do not add forward sessions. Dates show the actual bars available.</p>
      <div className="table-scroll"><table>
        <thead><tr><th scope="col">Period</th><th scope="col">Actual dates</th><th scope="col">Evidence</th><th scope="col">Strategy return</th><th scope="col">Buy and hold</th><th scope="col">Drawdown</th></tr></thead>
        <tbody>{rows.map((r, i) => <tr key={`${r.label}-${i}`}>
          <td>{r.label}{r.coverage === "partial" ? " (partial)" : ""}</td>
          <td>{r.start ? `${when(r.start)} to ${when(r.end)}` : "Unavailable"}</td>
          <td>{r.status === "insufficient" ? "Too few bars" : r.partition}</td>
          <td>{pct(r.strategy?.total_return)}</td><td>{pct(r.benchmark?.total_return)}</td><td>{pct(r.strategy?.max_drawdown)}</td>
        </tr>)}</tbody>
      </table></div>
      <p className="section-note">Strategy returns include modeled turnover costs and inherit existing positions. Buy and hold pays one entry cost per window. No final liquidation is assumed.</p>
    </details>}
  </section>;
}
function TrainingReview({ training, selected, informative }) {
  if (!training) return (
    <p className="section-note">This saved test predates cost and timing checks during selection. A new evaluation will add them.</p>
  );
  const names = { base_8bps: "Base cost", cost_32bps: "Four times cost", delay_one_bar: "One bar later" };
  return (
    <details className="disclosure training-review" open>
      <summary>Why the engine {selected ? "selected" : "evaluated"} this strategy</summary>
      <p className="section-note">
        {informative === false
          ? "Too few training entries to support a selection. This is a diagnostic reference."
          : training.passed
            ? "Passed the saved training resilience checks."
            : "Training resilience checks failed. This candidate cannot pass the research gates."}
      </p>
      {training.historical_checks ? (
        <section aria-label="Historical training coverage">
          <h3>Historical checks</h3>
          <dl className="fact-list">
            <div><dt>Completed checks</dt><dd>{training.historical_checks.completed_checks} / {training.historical_checks.target_checks}</dd></div>
            <div><dt>Distinct windows</dt><dd>{training.historical_checks.window_count}</dd></div>
            <div><dt>Profitable after costs</dt><dd>{training.historical_checks.profitable_checks} / {training.historical_checks.completed_checks}</dd></div>
            <div><dt>Lower 10% Sharpe</dt><dd>{number(training.historical_checks.sharpe_p10, 2)}</dd></div>
            <div><dt>Worst window drawdown</dt><dd>{pct(training.historical_checks.worst_drawdown)}</dd></div>
          </dl>
          <p className="section-note">Up to 25 overlapping windows of 30, 60, 90 or 126 bars, each checked with four cost and timing assumptions. These are correlated historical checks, not independent forward sessions. Repeating them does not advance the 60-session requirement.</p>
        </section>
      ) : <p className="section-note">Historical window coverage is unavailable for this older test.</p>}
      <div className="table-scroll">
        <table className="training-table">
          <thead><tr><th scope="col">Training scenario</th><th scope="col">Period 1</th><th scope="col">Period 2</th></tr></thead>
          <tbody>{Object.entries(training.scenarios || {}).map(([key, scenario]) => (
            <tr key={key}><td>{names[key] || key}</td>{scenario.folds.map((fold, index) => (
              <td key={index} className={tone(fold.total_return)}>{pct(fold.total_return)}</td>
            ))}</tr>
          ))}</tbody>
        </table>
      </div>
      <p className="section-note">Training rank {number(training.score, 2)}. {training.historical_checks ? "Uses the lower of the original fold score and the historical-check lower 10% score, including drawdown penalties." : "Based on the weakest of six risk-adjusted results, with a drawdown penalty."} Only the first 55% of prices are used.</p>
    </details>
  );
}
function ResearchLab({ data, rows, openStrategy }) {
  const [period, setPeriod] = useState("daily");
  const feedback = researchFeedback(rows, period),
    recent = latestEvaluations(data?.research, period);
  return (
    <>
      <MarketMatching data={data} />
      <div className="page-intro">
        <h2>Understand each saved test.</h2>
        <p>
          Compare the saved selection, its weakest assumptions and the evidence
          still missing. New evaluations select parameters from training data;
          each new market session grades the saved signals.
        </p>
      </div>
      <div className="filters compact">
        <label>
          Evidence to inspect
          <select
            aria-label="Evidence to inspect"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
          >
            <option value="daily">Daily bars</option>
            <option value="hourly">Hourly bars</option>
            <option value="midday">Midday daily-bar test</option>
          </select>
        </label>
        <p>
          Each variant counts once. Repeated runs do not inflate the evidence.
        </p>
      </div>
      <section className="panel">
        <Heading kicker="PARAMETER LEARNING" title="Choose candidates that survive execution friction" />
        <p className="section-note">Each parameter set faces two training validation periods at 8 bps, 32 bps and one extra bar of delay. The engine ranks the weakest result. A candidate that loses money in any of those periods cannot pass the research gates. Repeated history adds no independent forward sessions.</p>
        <p className="section-note">This is a fixed, auditable selection rule. It does not rewrite itself from the displayed holdout results.</p>
      </section>
      <section className="panel">
        <Heading
          kicker="RESEARCH FEEDBACK"
          title="Where the evidence breaks down"
        />
        {feedback.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Check</th>
                  <th scope="col">Failed</th>
                  <th scope="col">Missing / unfinished</th>
                  <th scope="col">Evaluated variants</th>
                </tr>
              </thead>
              <tbody>
                {feedback.map((f) => (
                  <tr key={f.id}>
                    <td>
                      <b>{f.title}</b>
                    </td>
                    <td className={f.failed ? "negative" : ""}>{f.failed}</td>
                    <td>{f.missing}</td>
                    <td>{f.total}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No test evidence for this frequency">
            Completed evaluations will show which checks need work.
          </Empty>
        )}
        <p className="section-note">
          These are diagnostic counts across related strategies, not independent
          experiments or a statistical confidence level. Use fresh forward
          observations to evaluate a revised hypothesis.
        </p>
      </section>
      <section className="panel">
        <Heading
          kicker="LATEST TRAINING-SELECTED TESTS"
          title="One current result per fund"
        >
          <span className="quiet">{period} · duplicates collapsed</span>
        </Heading>
        <EvaluationTable entries={recent} openStrategy={openStrategy} />
      </section>
      <section className="panel">
        <Heading
          kicker="HOW TO READ THE SCORE"
          title="Seven checks. Fixed weights."
        />
        <p className="section-note">
          Training resilience 15, sufficient test trades 15, buy-and-hold
          comparison 20, test consistency 15, drawdown 10, higher-cost
          resilience 10 and final stress test 15. The score is a heuristic
          checklist, not a calibrated forecast. It does not correct for testing
          many strategies.
        </p>
        <p className="section-note">
          Only training-selected candidates receive bootstrap tests. An
          unselected variant can have useful diagnostics while its final stress
          check remains missing. A 200-scenario screen does not earn the
          10,000-scenario finalist points.
        </p>
      </section>
    </>
  );
}
function EvaluationTable({ entries = [], openStrategy }) {
  if (!entries.length)
    return (
      <Empty title="No saved evaluations returned">
        The API has no recent results for this frequency. The strategy register
        can still hold older per-variant evidence.
      </Empty>
    );
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">Fund / selected parameters</th>
            <th scope="col">Data through</th>
            <th scope="col">Score / 100</th>
            <th scope="col">Test return</th>
            <th scope="col">Stress scenarios</th>
            <th scope="col">Research gates</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((r) => (
            <tr key={`${r.symbol}:${r.period}`}>
              <td>
                <button className="text-button" onClick={() => openStrategy(r)}><b>{label(r)}</b></button>
                <small>
                  {r.period} · training-selected
                  {r.selection_informative === false ? " reference only" : ""}
                </small>
              </td>
              <td>{when(r.asof)}</td>
              <td><Score value={assessEvaluation(r).score} /><small>{assessEvaluation(r).status}</small></td>
              <td className={tone(r.out_of_sample?.total_return)}>
                {pct(r.out_of_sample?.total_return)}
              </td>
              <td>{number(r.robustness?.simulations)}</td>
              <td>
                {r.passed_research_gates
                  ? "Passed"
                  : r.activity_status === "TOO_FEW_TRADES"
                    ? "Too few trades"
                    : r.activity_status === "NO_TRADE"
                      ? "No trades"
                      : "Not passed"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function MarketData({ data }) {
  const latest = latestEvaluations(data?.research);
  return (
    <>
      <div className="page-intro">
        <h2>Completed bars, not a streaming quote feed.</h2>
        <p>
          Research uses Alpaca IEX observations. IEX is one venue, not the
          consolidated market. Signals are historical-model outputs, not orders.
        </p>
      </div>
      <section className="panel">
        <Heading kicker="DATA AUDIT" title="Last observations used" />
        <p className="section-note">
          Broker market clock: {data?.market_status || "unknown"}. A responding
          dashboard does not prove fresh prices.
        </p>
        {latest.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Fund</th>
                  <th scope="col">Test frequency</th>
                  <th scope="col">Last complete bar, ET</th>
                  <th scope="col">Bars in test</th>
                  <th scope="col">Model signal</th>
                </tr>
              </thead>
              <tbody>
                {latest.map((r) => (
                  <tr key={`${r.symbol}:${r.period}`}>
                    <td>
                      <b>{r.symbol}</b>
                    </td>
                    <td>{r.period}</td>
                    <td>{when(r.asof, true)}</td>
                    <td>{number(r.bars)}</td>
                    <td>
                      {Number.isFinite(r.signal)
                        ? r.signal > 0
                          ? "Long"
                          : "Cash"
                        : "Not available"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No verified observations returned">
            Check the research job and data connection before interpreting
            results.
          </Empty>
        )}
      </section>
    </>
  );
}
function System({ data }) {
  const jobs = data?.jobs || [],
    h = data?.research_health;
  return (
    <>
      <section className="panel">
        <Heading kicker="OPERATIONS" title="Connection is not execution" />
        <dl className="fact-list">
          <div>
            <dt>Research API</dt>
            <dd>{data?.connected ? "Responding" : "Not connected"}</dd>
          </div>
          <div>
            <dt>Research storage</dt>
            <dd>{data?.research_ready ? "Connected" : "Not verified"}</dd>
          </div>
          <div>
            <dt>Alpaca paper account</dt>
            <dd>{data?.broker_status || "Not verified"}</dd>
          </div>
          <div>
            <dt>Last scheduler heartbeat, ET</dt>
            <dd>{when(h?.last_tick, true)}</dd>
          </div>
          <div>
            <dt>Paper execution opt-ins</dt>
            <dd>
              {data?.paper_execution_enabled ? "Both enabled" : "Disabled"}
            </dd>
          </div>
          <div>
            <dt>Drawdown controls</dt>
            <dd>Reduce allocation at 8% · stop at 10%</dd>
          </div>
          <div>
            <dt>Live money, shorting and margin</dt>
            <dd>Prohibited</dd>
          </div>
        </dl>
        <p className="quiet">
          Research runs in bounded jobs. Dashboard polling does not keep the
          engine continuously running. Both execution opt-ins, the $1,000 paper
          sleeve cap, research qualification and 60 forward sessions still
          apply.
        </p>
      </section>
      <section className="panel">
        <Heading kicker="AUDIT LOG" title="Recent research jobs" />
        {jobs.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Job</th>
                  <th scope="col">Started, ET</th>
                  <th scope="col">Outcome</th>
                </tr>
              </thead>
              <tbody>
                {jobs.slice(0, 10).map((j) => (
                  <tr key={j.key}>
                    <td>{j.key}</td>
                    <td>{when(j.started_at, true)}</td>
                    <td className={j.status === "failed" ? "negative" : ""}>
                      {j.status}
                      {j.result?.errors?.length
                        ? ` · ${j.result.errors.length} data warnings`
                        : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No job records returned">
            API connectivity alone does not verify that research is running.
          </Empty>
        )}
      </section>
      <Account data={data} />
    </>
  );
}
export default function Home() {
  const [tab, setTab] = useState("Overview"),
    [data, setData] = useState(null),
    [state, setState] = useState("loading"),
    [updated, setUpdated] = useState(null),
    [busy, setBusy] = useState(false),
    [initial, setInitial] = useState(null);
  const running = useRef(false);
  const refresh = useCallback(async () => {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    try {
      const response = await fetch("/api/overview", {
        cache: "no-store",
        signal: AbortSignal.timeout(60000),
      });
      const payload = await response.json();
      if (!response.ok || !payload.connected) {
        setState(payload.state || "offline");
        return;
      }
      setData(payload);
      setUpdated(payload.timestamp || new Date().toISOString());
      setState("connected");
    } catch {
      setState("offline");
    } finally {
      running.current = false;
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 30000);
    return () => clearInterval(timer);
  }, [refresh]);
  const rows = strategyRows(data),
    title = tab === "Overview" ? "Strategy review" : tab;
  const openStrategy = (row, symbol) => {
    setInitial({ key: row?.key || row?.strategy_key, symbol: symbol || row?.symbol || "all", period: row?.period || "daily" });
    setTab("Strategies");
  };
  const navigate = (name) => {
    setInitial(null);
    setTab(name);
  };
  return (
    <div className="workspace">
      <aside className="sidebar">
        <a className="wordmark" href="/" aria-label="Midas overview">
          <span>M.</span>
          <div>
            MIDAS<small>QUANT RESEARCH</small>
          </div>
        </a>
        <p className="nav-label">WORKSPACE</p>
        <nav aria-label="Workspace">
          {NAV.map((name, i) => (
            <button
              key={name}
              className={tab === name ? "active" : ""}
              onClick={() => navigate(name)}
              aria-current={tab === name ? "page" : undefined}
            >
              <span className="nav-number">0{i + 1}</span>
              {name}
            </button>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span className="dot good" />
          Paper research only<p>No live-money trading</p>
          <small>Research workspace v2</small>
        </div>
      </aside>
      <main>
        <header className="topbar">
          <div>
            <span className="quiet">Workspace / </span>
            {title}
          </div>
          <div className="connection">
            <span className={"dot " + (state === "connected" ? "good" : "")} />
            <span>
              {state === "connected"
                ? "API connected"
                : state === "loading"
                  ? "Connecting"
                  : "Not connected"}
            </span>
            <button
              className="button secondary"
              onClick={refresh}
              disabled={busy}
              aria-label="Refresh research data"
            >
              {busy ? "Refreshing…" : "Refresh"}
            </button>
          </div>
        </header>
        <div className="content">
          <div className="page-heading">
            <div>
              <p className="eyebrow">MIDAS / RESEARCH WORKSPACE</p>
              <h1>{title}</h1>
            </div>
            <p className="quiet">
              Data fetched {updated ? `${when(updated, true)} ET` : "not yet"}
              <br />
              Historical scores do not place orders
            </p>
          </div>
          {state !== "connected" && (
            <div className="connection-banner" role="status">
              <b>
                {state === "loading"
                  ? "Loading saved research"
                  : state === "setup_required"
                    ? "Research connection needs setup"
                    : "Research connection unavailable"}
              </b>
              <p>
                {data
                  ? `Showing the last successful response from ${when(updated, true)} ET. Refresh failed, so these figures may be stale.`
                  : state === "loading"
                    ? "Retrieving verified results from the engine."
                    : "No results are fabricated. Check the existing backend and dashboard configuration."}
              </p>
            </div>
          )}
          <StatusStrip data={data} />
          {tab === "Overview" ? (
            <Overview data={data} rows={rows} openStrategy={openStrategy} />
          ) : tab === "Strategies" ? (
            <Strategies
              key={initial?.key || initial?.symbol || "all"}
              rows={rows}
              initial={initial}
            />
          ) : tab === "Research lab" ? (
            <ResearchLab data={data} rows={rows} openStrategy={openStrategy} />
          ) : tab === "Market data" ? (
            <MarketData data={data} />
          ) : (
            <System data={data} />
          )}
          <footer>
            <b>M.</b>
            <span>
              Research evidence, modeled shadow returns and broker balances are
              different records.
            </span>
            <span>Paper only</span>
          </footer>
        </div>
      </main>
    </div>
  );
}
