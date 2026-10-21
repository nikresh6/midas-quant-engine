import test from "node:test";
import assert from "node:assert/strict";
import {
  assess,
  assessEvaluation,
  rankEvidence,
  fundComparisons,
  latestEvaluations,
  researchFeedback,
} from "../lib/assessment.mjs";
import { strategyRows, rankedStrategies } from "../lib/strategy-data.mjs";
// Synthetic fixtures exercise the checklist, never presented as market returns.
const make = (key = "SPY:trend:20:80") => {
  const [symbol, family, fast, slow] = key.split(":");
  return {
    key,
    symbol,
    family,
    fast: +fast,
    slow: +slow,
    forward: { observations: 1, return: 0.01 },
    evaluations: {
      daily: {
        asof: "2026-10-19",
        trial: {
          informative: true,
          holdout_entries: 10,
          holdout_active_bars: 100,
          score: 2,
          diagnostics: {
            baseline: { sharpe: 0.4, total_return: 0.05 },
            holdout_folds: [
              { total_return: 0.02 },
              { total_return: 0.01 },
              { total_return: 0.03 },
            ],
            cost_bps: { 32: { total_return: 0.04 } },
          },
        },
        out_of_sample: { sharpe: 1, total_return: 0.1, max_drawdown: -0.05 },
        result: { robustness: { simulations: 10000, sharpe_p05: 0.2 } },
      },
    },
  };
};
test("all seven explicit historical checks total 100 independently of forward returns", () => {
  const r = make(),
    a = assess(r);
  assert.equal(a.score, 100);
  assert.equal(a.known, 7);
  assert.equal(
    a.checks.reduce((s, c) => s + c.weight, 0),
    100,
  );
  r.forward = { observations: 60, return: -0.9, eligible_shadow: false };
  assert.equal(assess(r).score, 100);
});

test("fragile training loses resilience points without claiming sparse trades", () => {
  const row = make();
  row.evaluations.daily.trial.training_robustness = { passed: false };
  const a = assess(row);
  assert.equal(a.score, 85);
  assert.equal(a.capped, false);
  assert.equal(a.checks[0].title, 'Training resilience');
  assert.equal(a.checks[0].status, 'fail');
});

test("each saved test receives its own score without borrowing current results", () => {
  const row = make(), e = row.evaluations.daily;
  const result = { period: 'hourly', out_of_sample: e.out_of_sample,
    diagnostics: e.trial.diagnostics, holdout_entries: 10, holdout_active_bars: 100,
    selection_informative: true, robustness: e.result.robustness,
    training_robustness: { passed: true } };
  assert.equal(assessEvaluation(result).score, 100);
  assert.equal(assessEvaluation({...result, robustness: {simulations: 200}}).score, 85);
  assert.equal(assessEvaluation(result).forward, null);
});

test("different evaluation methods cannot lend stress results on identical data", () => {
  const e = {symbol: 'SPY', period: 'daily', asof: '2026-10-21',
    evaluation_version: 'new', data_fingerprint: 'same', selected: 'SPY:trend:20:80',
    trials: [{family: 'trend', fast: 20, slow: 80, out_of_sample: {total_return: .1}}]};
  const r = {strategy_key: e.selected, period: e.period, asof: e.asof,
    evaluation_version: 'old', data_fingerprint: 'same', robustness: {simulations: 10000, sharpe_p05: 1}};
  assert.equal(strategyRows({experiments: [e], research: [r]})[0].evaluations.daily.result, undefined);
});
test("insufficient training or test entries cap historical points at 39", () => {
  const r = make();
  r.evaluations.daily.trial.informative = false;
  assert.equal(assess(r).score, 39);
  assert.equal(assess(r).capped, true);
  r.evaluations.daily.trial.informative = true;
  r.evaluations.daily.trial.holdout_entries = 2;
  assert.equal(assess(r).score, 39);
});
test("cash-only and missing observations do not look like good strategies", () => {
  const r = make();
  r.evaluations.daily.trial.holdout_active_bars = 0;
  assert.equal(assess(r).score, 0);
  assert.equal(assess(r, "hourly").score, null);
  assert.equal(assess(null).score, null);
});
test("a preliminary stress screen never earns finalist points", () => {
  const r = make();
  r.evaluations.daily.result.robustness.simulations = 200;
  const a = assess(r);
  assert.equal(a.score, 85);
  assert.equal(a.missing[0].id, "stress");
});
test("missing data is not silently counted as a failed test", () => {
  const r = make();
  delete r.evaluations.daily.trial.diagnostics;
  const a = assess(r);
  assert.equal(a.score, 55);
  assert.equal(a.failed.length, 0);
  assert.deepEqual(
    a.missing.map((c) => c.id),
    ["benchmark", "consistency", "cost"],
  );
});
test("bad returns, high costs, drawdown and negative stress lose their points", () => {
  const r = make(),
    e = r.evaluations.daily;
  e.out_of_sample.total_return = -0.01;
  e.out_of_sample.max_drawdown = -0.15;
  e.trial.diagnostics.cost_bps["32"].total_return = 0;
  e.result.robustness.sharpe_p05 = -0.1;
  const a = assess(r);
  assert.equal(a.score, 45);
  assert.deepEqual(
    a.failed.map((c) => c.id),
    ["benchmark", "drawdown", "cost", "stress"],
  );
});
test("hourly comparisons cannot borrow daily tests or forward evidence", () => {
  const r = make();
  r.evaluations.hourly = structuredClone(r.evaluations.daily);
  assert.equal(assess(r, "hourly").forward, null);
  delete r.evaluations.hourly;
  assert.equal(assess(r, "hourly").score, null);
  const other = make("QQQ:trend:20:80");
  r.forward.return = 99;
  assert.equal(
    rankedStrategies([other, r], "hourly", "forward")[0].symbol,
    "QQQ",
  );
  assert.equal(
    rankedStrategies([r, other], "daily", "forward")[0].symbol,
    "SPY",
  );
});
test("ranking is deterministic, missing last, sparse winners cannot dominate", () => {
  const sparse = make("SPY:trend:10:60");
  sparse.evaluations.daily.trial.informative = false;
  const good = make(),
    missing = make("TLT:trend:20:80");
  missing.evaluations = {};
  assert.deepEqual(
    rankEvidence([missing, sparse, good]).map((x) => x.assessment.score),
    [100, 39, null],
  );
});
test("fund scores describe each funds best candidate, not duplicated runs", () => {
  const good = make(),
    sparse = make("SPY:trend:10:60");
  sparse.evaluations.daily.trial.informative = false;
  const funds = fundComparisons([sparse, good]);
  assert.equal(funds.length, 5);
  assert.equal(funds[0].best.row.key, good.key);
  assert.equal(funds[0].count, 2);
  assert.equal(funds[1].best, undefined);
});
test("latest evaluations collapse repeated runs and retain separate frequencies", () => {
  const a = {
    symbol: "SPY",
    period: "hourly",
    asof: "2026-10-19T16:00:00Z",
    name: "new",
  };
  const duplicate = { ...a, name: "old" },
    earlier = { ...a, asof: "2026-10-19T15:00:00Z" },
    daily = { ...a, period: "daily" };
  const result = latestEvaluations([a, duplicate, earlier, daily]);
  assert.equal(result.length, 2);
  assert.equal(result[0].name, "new");
  assert.deepEqual(latestEvaluations([a, duplicate, earlier, daily], "daily"), [
    daily,
  ]);
});
test("fallback results prefer the newest saved same-bar result", () => {
  const r = {
    symbol: "SPY",
    period: "daily",
    asof: "2026-10-19",
    strategy_key: "SPY:trend:20:80",
    out_of_sample: { total_return: 0.1 },
  };
  const rows = strategyRows({
    research: [r, { ...r, out_of_sample: { total_return: 0.2 } }],
  });
  assert.equal(rows[0].evaluations.daily.out_of_sample.total_return, 0.1);
});
test("feedback distinguishes failed checks from unavailable checks", () => {
  const r = make();
  r.evaluations.daily.trial.informative = false;
  delete r.evaluations.daily.result.robustness;
  const feedback = researchFeedback([r]);
  assert.equal(feedback.find((x) => x.id === "training").failed, 1);
  assert.equal(feedback.find((x) => x.id === "stress").missing, 1);
  assert.equal(feedback.find((x) => x.id === "stress").failed, 0);
});

test("same-bar reports from different data cannot lend stress evidence to a trial", () => {
  const rows = strategyRows({
    experiments: [
      {
        symbol: "SPY",
        period: "daily",
        asof: "2026-10-19",
        data_fingerprint: "a",
        selected: "SPY:trend:20:80",
        trials: [
          {
            family: "trend",
            fast: 20,
            slow: 80,
            out_of_sample: { total_return: 0.1 },
          },
        ],
      },
    ],
    research: [
      {
        strategy_key: "SPY:trend:20:80",
        period: "daily",
        asof: "2026-10-19",
        data_fingerprint: "b",
        robustness: { simulations: 10000, sharpe_p05: 1 },
        out_of_sample: { total_return: 0.9 },
      },
    ],
  });
  assert.equal(rows[0].evaluations.daily.out_of_sample.total_return, 0.1);
  assert.equal(rows[0].evaluations.daily.result, undefined);
});
