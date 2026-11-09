import test from "node:test";
import assert from "node:assert/strict";
import { scoreBreakdown, SCORE_EXPLANATIONS } from "../lib/score-breakdown.mjs";

const v3Weights = {
  risk_adjusted: .20, regime_consistency: .10, robustness: .15,
  drawdown: .10, evidence_quality: .10, benchmark_excess: .25,
  risk_adjusted_excess: .10
};

test("earned points are computed from saved backend weights and components", () => {
  const components = {
    risk_adjusted: .4, regime_consistency: .5, robustness: 1,
    drawdown: .75, evidence_quality: .25, benchmark_excess: .6,
    risk_adjusted_excess: .2
  };
  const result = scoreBreakdown({ weights: v3Weights, components, score: 55.5 });
  assert.equal(result.available, true);
  assert.equal(result.rows.length, 7);
  assert.equal(result.rows.find(x => x.key === "benchmark_excess").maximum, 25);
  assert.equal(result.rows.find(x => x.key === "benchmark_excess").points, 15);
  assert.equal(result.rows.find(x => x.key === "risk_adjusted").points, 8);
  assert.ok(Math.abs(result.rawScore - 52.5) < .00001);
  assert.equal(result.capped, false);
});

test("historical weights appear as x/25 instead of being relabeled with current weights", () => {
  const weights = {
    risk_adjusted: .25, regime_consistency: .20, robustness: .20,
    drawdown: .15, evidence_quality: .20
  };
  const components = {
    risk_adjusted: .5, regime_consistency: .75, robustness: 0,
    drawdown: 1, evidence_quality: .25
  };
  const result = scoreBreakdown({ weights, components, score: 47.5 });
  assert.equal(result.rows.find(x => x.key === "risk_adjusted").points, 12.5);
  assert.equal(result.rows.find(x => x.key === "risk_adjusted").maximum, 25);
  assert.equal(result.rows.find(x => x.key === "robustness").points, 0);
  assert.equal(result.rawScore, 47.5);
});

test("a total score cap is disclosed rather than falsely making the components sum to it", () => {
  const result = scoreBreakdown({
    weights: {risk_adjusted: .5, evidence_quality: .5},
    components: {risk_adjusted: 1, evidence_quality: 1},
    score: 39
  });
  assert.equal(result.rawScore, 100);
  assert.equal(result.capped, true);
  assert.equal(result.adjustment, 61);
});

test("missing components, invalid weights and nonfinite values never manufacture points", () => {
  assert.equal(scoreBreakdown({score: 43}).available, false);
  assert.equal(scoreBreakdown({weights:{risk_adjusted:1},components:{}}).available, false);
  assert.equal(scoreBreakdown({weights:{risk_adjusted:.9},components:{risk_adjusted:.5}}).available, false);
  assert.equal(scoreBreakdown({weights:{risk_adjusted:1},components:{risk_adjusted:Infinity}}).available, false);
  assert.equal(scoreBreakdown({weights:{risk_adjusted:1},components:{risk_adjusted:1.3}}).available, false);
});

test("each current scoring criterion has a specific accessible explanation", () => {
  for (const key of Object.keys(v3Weights)) {
    assert.ok(SCORE_EXPLANATIONS[key].label.length >= 8);
    assert.ok(SCORE_EXPLANATIONS[key].rule.length > 30);
    assert.ok(SCORE_EXPLANATIONS[key].limitation.length > 20);
  }
});
