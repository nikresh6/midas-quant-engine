"""Research-only mechanics for the Nov 2 directional-efficiency hypothesis.

Synthetic tests verify causality and registration, not trading profitability.
"""
from datetime import date
import numpy as np
import pytest

from midas.core import Strategy, backtest, signal, signed_efficiency_ratio
from midas import research


def candidate(fast=10, slow=60):
    return Strategy("Directional efficiency", "efficiency_ratio", fast, slow)


def test_signed_efficiency_has_independent_hand_calculated_oracle():
    # +1, -1, +3: net +3, distance travelled 5.
    assert signed_efficiency_ratio([100, 101, 100, 103]) == pytest.approx(3 / 5)
    assert signed_efficiency_ratio([103, 100, 101, 100]) == pytest.approx(-3 / 5)
    assert signed_efficiency_ratio([100, 100, 100, 100]) == 0
    assert signed_efficiency_ratio([100, 101, 100]) == 0


@pytest.mark.parametrize("prices", [
    [1, 2], [0, 1, 2], [1, np.nan, 2], [1, np.inf, 2],
    [[1, 2], [3, 4], [5, 6]],
])
def test_bad_efficiency_inputs_rejected(prices):
    with pytest.raises(ValueError):
        signed_efficiency_ratio(prices)


def test_invalid_efficiency_horizon_rejected():
    with pytest.raises(ValueError, match="at least 2"):
        signal(candidate(fast=1), np.linspace(100, 120, 400))


def test_directional_efficiency_distinguishes_clean_uptrend_and_flatline():
    rising = np.linspace(100, 160, 300)
    flat = np.full(300, 100.0)
    assert signal(candidate(), rising)[-1] == 1
    assert signal(candidate(), flat)[-1] == 0
    assert not signal(candidate(), rising)[:59].any()


def test_signal_is_causal_and_scale_invariant():
    rng = np.random.default_rng(20261102)
    prices = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.012, 400)))
    old_signal = signal(candidate(), prices)
    assert np.array_equal(old_signal, signal(candidate(), prices * 25))
    for cutoff in (65, 120, 251):
        modified = prices.copy()
        modified[cutoff:] *= 1.5
        assert np.array_equal(old_signal[:cutoff], signal(candidate(), modified)[:cutoff])
        assert np.array_equal(old_signal[:cutoff], signal(candidate(), prices[:cutoff]))
    assert set(old_signal).issubset({0.0, 1.0})


def test_backtest_holds_only_prior_bar_signal():
    prices = 100 * np.exp(np.cumsum(np.random.default_rng(7).normal(0.0004, 0.01, 400)))
    strat = candidate()
    positions = signal(strat, prices)
    actual = backtest(strat, prices, cost_bps=0)
    expected = positions[:-1] * (prices[1:] / prices[:-1] - 1)
    np.testing.assert_allclose(actual, expected)


def test_date_key_is_new_and_does_not_change_prior_hypothesis():
    latest = research.daily_idea(date(2026, 11, 2))
    assert latest["family"] == "efficiency_ratio"
    assert [(s.fast, s.slow) for s in latest["candidates"]] == [
        (10, 60), (20, 90), (30, 120)
    ]
    assert research.latest_dated_idea(date(2026, 11, 3))["family"] == "efficiency_ratio"
    assert research.daily_idea(date(2026, 10, 16))["family"] == "variance_ratio"
    assert len([s for s in research.all_candidates() if s.family == "efficiency_ratio"]) == 3
