// Display-only rubric. Never read by training, candidate promotion or execution.
// Fixed weights reward observed checks, not relative rank or a profit probability.
export const FUNDS = ["SPY", "QQQ", "IWM", "TLT", "GLD"];
const finite = Number.isFinite;
export function assess(row, period = "daily") {
  const e = row?.evaluations?.[period],
    t = e?.trial,
    r = e?.result;
  const oos = e?.out_of_sample ?? t?.out_of_sample ?? r?.out_of_sample;
  const d = t?.diagnostics ?? r?.diagnostics;
  const entries = t?.holdout_entries ?? r?.holdout_entries;
  const active = t?.holdout_active_bars ?? r?.holdout_active_bars;
  const informative = t?.informative ?? r?.selection_informative;
  const training = t?.training_robustness ?? r?.training_robustness;
  const baseline = d?.baseline ?? r?.baseline_oos;
  const folds = d?.holdout_folds ?? r?.folds;
  const stress = r?.robustness;
  const costReturn = d?.cost_bps?.["32"]?.total_return;
  const enoughTrades =
    finite(entries) && finite(active) ? entries >= 5 && active >= 20 : null;
  const checks = [];
  function check(id, title, weight, pass, explanation) {
    checks.push({
      id,
      title,
      weight,
      points: pass === true ? weight : 0,
      status: pass === true ? "pass" : pass === false ? "fail" : "missing",
      explanation,
    });
  }
  check(
    "training",
    training ? "Training resilience" : "Training activity",
    15,
    typeof informative === "boolean"
      ? informative && (training ? training.passed === true : true)
      : null,
    training
      ? "Enough training entries and all recorded training resilience gates passed. New tests also require at least 60% profitable historical windows in every execution scenario. Uses only the first 55%."
      : "Legacy test: at least 3 training entries, a new entry in each validation fold and 10 active validation bars. Cost and timing selection checks were not recorded.",
  );
  check(
    "trades",
    "Enough historical trades",
    15,
    enoughTrades,
    "At least 5 test entries and 20 active test bars. This is a minimum screen, not statistical proof.",
  );
  check(
    "benchmark",
    "Beats buy and hold",
    20,
    finite(oos?.sharpe) && finite(oos?.total_return) && finite(baseline?.sharpe)
      ? oos.total_return > 0 && oos.sharpe > baseline.sharpe
      : null,
    "Positive test return and higher risk-adjusted return than holding the same ETF over the same dates.",
  );
  check(
    "consistency",
    "Consistent test periods",
    15,
    folds?.length === 3 && folds.every((f) => finite(f.total_return))
      ? folds.filter((f) => f.total_return > 0).length >= 2
      : null,
    "Positive returns in at least 2 of 3 chronological test sections.",
  );
  check(
    "drawdown",
    "Historical drawdown",
    10,
    finite(oos?.max_drawdown) ? oos.max_drawdown > -0.15 : null,
    "Historical test drawdown below 15%. The separate paper risk controls remain at 8% and 10%.",
  );
  check(
    "cost",
    "Survives higher costs",
    10,
    finite(costReturn) ? costReturn > 0 : null,
    "Positive test return at 32 basis points per position change, four times the base cost.",
  );
  check(
    "stress",
    "Final stress test",
    15,
    stress?.simulations >= 10_000 && finite(stress.sharpe_p05)
      ? stress.sharpe_p05 > 0
      : null,
    "Positive 5th-percentile Sharpe across at least 10,000 block-bootstrap scenarios. Scenarios reuse history.",
  );
  const available = finite(oos?.total_return);
  const noTrades = active === 0;
  const sparse = informative === false || enoughTrades === false;
  const raw = checks.reduce((sum, c) => sum + c.points, 0);
  const score = !available
    ? null
    : noTrades
      ? 0
      : sparse
        ? Math.min(39, raw)
        : raw;
  const failed = checks.filter((c) => c.status === "fail");
  const missing = checks.filter((c) => c.status === "missing");
  const status = !available
    ? "Awaiting test"
    : noTrades
      ? "No test trades"
      : sparse
        ? "Too little trade evidence"
        : failed.length
          ? "Needs work"
          : missing.length
            ? "Tests incomplete"
            : "Historical checks passed";
  const next = !available
    ? "Run a completed-bar evaluation."
    : noTrades
      ? "The strategy stayed in cash throughout the test."
      : sparse
        ? "More entry events are needed before the backtest is informative."
        : training?.passed === false
          ? "It fails a training cost, timing or historical window resilience check."
        : failed.some((c) => c.id === "benchmark")
          ? "It has not improved on simply holding this ETF."
          : failed.some((c) => c.id === "cost")
            ? "Higher trading costs erase the historical gain."
            : failed.some((c) => c.id === "stress")
              ? "The lower-tail stress result is negative or flat."
              : failed.length
                ? failed[0].explanation
                : missing.length
                  ? `Missing check: ${missing[0].title.toLowerCase()}.`
                  : "Historical checks passed. Independent forward evidence and execution gates still apply.";
  return {
    score,
    raw,
    capped: available && (noTrades || sparse) && score < raw,
    status,
    next,
    checks,
    failed,
    missing,
    known: checks.length - missing.length,
    oos,
    baseline,
    diagnostics: d,
    entries,
    active,
    evidence: e,
    stress,
    training,
    forward: period === "daily" ? row?.forward : null,
  };
}

// Score this saved run only. Do not borrow a newer variant's diagnostics.
export function assessEvaluation(result) {
  const period = result?.period || "daily";
  return assess({ evaluations: { [period]: { result, out_of_sample: result?.out_of_sample } } }, period);
}

export function rankEvidence(rows, period = "daily") {
  return rows
    .map((row) => ({ row, assessment: assess(row, period) }))
    .sort(
      (a, b) =>
        Number(finite(b.assessment.score)) -
          Number(finite(a.assessment.score)) ||
        (b.assessment.score ?? -1) - (a.assessment.score ?? -1) ||
        b.assessment.known - a.assessment.known ||
        a.row.key.localeCompare(b.row.key),
    );
}

export function fundComparisons(rows) {
  return FUNDS.map((symbol) => {
    const candidates = rankEvidence(
      rows.filter((r) => r.symbol === symbol),
      "daily",
    );
    return {
      symbol,
      count: candidates.filter((c) => c.assessment.score !== null).length,
      best: candidates[0],
    };
  });
}

// Input order breaks same-bar ties: the API supplies newest saved results first.
export function latestEvaluations(research = [], period) {
  const latest = new Map();
  for (const r of research) {
    if (!r.symbol || !r.period || (period && r.period !== period)) continue;
    const key = `${r.symbol}:${r.period}`,
      old = latest.get(key);
    if (!old || (Date.parse(r.asof) || 0) > (Date.parse(old.asof) || 0))
      latest.set(key, r);
  }
  return [...latest.values()].sort(
    (a, b) => (Date.parse(b.asof) || 0) - (Date.parse(a.asof) || 0),
  );
}

export function researchFeedback(rows, period = "daily") {
  const assessments = rows
    .map((r) => assess(r, period))
    .filter((a) => a.score !== null);
  return [
    "training",
    "trades",
    "benchmark",
    "consistency",
    "drawdown",
    "cost",
    "stress",
  ]
    .map((id) => {
      const checks = assessments.map((a) => a.checks.find((c) => c.id === id));
      return {
        id,
        title: checks[0]?.title,
        failed: checks.filter((c) => c.status === "fail").length,
        missing: checks.filter((c) => c.status === "missing").length,
        total: assessments.length,
      };
    })
    .filter((r) => r.total > 0)
    .sort((a, b) => b.failed - a.failed || b.missing - a.missing);
}
