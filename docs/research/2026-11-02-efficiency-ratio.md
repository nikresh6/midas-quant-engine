# 2026-11-02: Signed directional efficiency (research only)

## Hypothesis
A long-only ETF signal may avoid some choppy markets by entering only when the
latest closed bar shows a reasonably direct upward path rather than an equal
net change produced by repeated reversals.

**Predeclared rule:** for fast window q in {10, 20, 30}, calculate signed
ER = (close[t] - close[t-q]) / sum(abs(close[i] - close[i-1])) for the
last q returns. Enter when signed ER > 0.30 AND close[t] exceeds the
simple moving average over the predeclared slow window s in {60, 90, 120}.
An all-flat window returns ER=0 and stays in cash. The signal may be
executed only at the next bar, not at the bar used to compute it.
Candidate pairs: (10,60), (20,90), (30,120). No threshold was fitted to
holdout data. This rule differs from simple trend following because a
noisy path and a clean path with identical net return do not pass equally.

## Indicator provenance
- Kaufman's Efficiency Ratio definition in thinkorswim:
  https://toslc.thinkorswim.com/center/reference/Tech-Indicators/studies-library/E-F/EfficiencyRatio.html
- TC2000 signed directional efficiency formula:
  https://help.tc2000.com/m/69404/l/749623-kaufman-efficiency-ratio
The entry rule and fixed 0.30 threshold here are a new research hypothesis
for MiDAS, not a claim that the indicator or combination generates alpha.

## Risks and falsification
- Slow reaction to abrupt trend reversals.
- High gross turnover and execution costs in volatile markets.
- Parameter and ETF sensitivity. Price only, no exposure to fundamentals.
- Strong price trends can reverse abruptly, causing drawdowns.
- Walk-forward and regime-based comparisons are needed against the existing
  trend, breakout, momentum, variance-ratio and buy-and-hold controls.

## Evidence status
The tests introduced here use only deterministic/synthetic fixtures and
verify formula, causality, registration and no same-bar return attribution.
No actual backtest returns, forward observations, paper fills, or live
profitability results are asserted. Run real-data chronological OOS research
and stress diagnostics before considering paper eligibility. Preserve the
existing 60 independent forward-session gate and all broker safety limits.
