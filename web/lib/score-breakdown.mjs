// This is a presentation of the backend's saved score ledger, never a rescore.
// Keep values driven by the evaluation's own weights so historical versions remain honest.
export const SCORE_EXPLANATIONS = {
  risk_adjusted: {
    label: "Risk-adjusted returns",
    rule: "Holdout Sharpe ratio divided by 2, bounded between zero and one.",
    meaning: "Rewards historical return relative to volatility. A positive Sharpe alone does not establish outperformance over passive investing.",
    limitation: "The historical holdout has been reused and is not independent prospective evidence."
  },
  regime_consistency: {
    label: "Performance across regimes",
    rule: "Number of positive-return eligible regime slices divided by at least three.",
    meaning: "Rewards positive performance in multiple observed market conditions.",
    limitation: "Nonconsecutive regimes are descriptive, potentially overlapping slices, not independent tests."
  },
  robustness: {
    label: "Training robustness",
    rule: "Full credit only when the saved training robustness gate passes, otherwise zero.",
    meaning: "Checks training-only validation under different trading-cost and execution-delay assumptions.",
    limitation: "Passing historical training tests does not establish a future edge."
  },
  drawdown: {
    label: "Drawdown control",
    rule: "One minus absolute historical maximum drawdown divided by 30%, bounded from zero to one.",
    meaning: "Rewards strategies that avoided larger historical peak-to-trough losses.",
    limitation: "Future drawdowns may be materially worse."
  },
  evidence_quality: {
    label: "Evidence quality",
    rule: "Product of three capped ratios: effective historical observations / 252, entry trades / 30, and eligible regimes / 3.",
    meaning: "Penalizes thin, highly dependent, sparsely traded, or poorly covered evidence.",
    limitation: "Effective observations are a conservative heuristic, not a guarantee of statistical independence."
  },
  benchmark_excess: {
    label: "Annualized excess return",
    rule: "Average of annualized excess returns versus the same ETF and SPY, each divided by 10 percentage points and bounded from zero to one.",
    meaning: "Rewards beating both after-cost passive benchmarks on exactly aligned historical dates.",
    limitation: "Reused holdouts and testing many strategies can make apparently strong excess returns unreliable."
  },
  risk_adjusted_excess: {
    label: "Information-ratio excess",
    rule: "Average of information ratios versus the same ETF and SPY, each divided by 1.5 and bounded from zero to one.",
    meaning: "Rewards consistent historical excess return after accounting for tracking-error volatility.",
    limitation: "An information ratio measured on reused data is not a forward estimate."
  }
};

export function scoreBreakdown(quality) {
  const weights = quality?.weights;
  const components = quality?.components;
  if (!weights || !components || typeof weights !== "object" || typeof components !== "object")
    return { available: false, reason: "This saved evaluation does not include a component ledger. A fresh backend evaluation is required to show earned points." };
  const keys = Object.keys(weights);
  const valid = keys.length > 0 && keys.every((key) =>
    Number.isFinite(weights[key]) && weights[key] > 0 &&
    Number.isFinite(components[key]) && components[key] >= 0 && components[key] <= 1);
  const weightTotal = keys.reduce((sum, key) => sum + weights[key], 0);
  if (!valid || Math.abs(weightTotal - 1) > 0.00001)
    return { available: false, reason: "The stored scoring ledger is incomplete or inconsistent, so its individual points cannot be shown reliably." };
  const rows = keys.map((key) => ({
    key,
    label: SCORE_EXPLANATIONS[key]?.label || key.replaceAll("_", " "),
    explanation: SCORE_EXPLANATIONS[key] || {
      rule: "The evaluation records a normalized component between zero and one.",
      meaning: "The maximum contribution equals the stored component weight.",
      limitation: "This is retrospective research evidence, not forward qualification."
    },
    fraction: components[key],
    points: 100 * weights[key] * components[key],
    maximum: 100 * weights[key]
  }));
  const rawScore = rows.reduce((sum, row) => sum + row.points, 0);
  const score = Number.isFinite(quality.score) ? quality.score : null;
  return {
    available: true, rows, rawScore, score,
    capped: score !== null && rawScore - score > 0.15,
    adjustment: score !== null ? Math.max(0, rawScore - score) : null
  };
}
