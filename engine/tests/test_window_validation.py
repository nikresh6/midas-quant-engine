"""Regression checks for unbiased multi-period research diagnostics."""
from datetime import date, timedelta

import numpy as np
import pytest

from midas.core import Strategy, backtest, signal
from midas.window_validation import HORIZONS, historical_window_evidence


def fixture_history(n=2200):
    rng = np.random.default_rng(42)
    prices = 100 * np.exp(np.cumsum(rng.normal(.0005, .012, n)))
    dates = [(date(2016, 1, 1) + timedelta(days=i)).isoformat()
             for i in range(n)]
    strategy = Strategy("trend", "trend", 40, 120)
    return prices, backtest(strategy, prices), signal(strategy, prices)[:-1], dates


def test_sampled_windows_are_reproducible_bounded_and_partitioned():
    prices, net, held, dates = fixture_history()
    first = historical_window_evidence(prices, net, held, 1200, dates,
                                       spy_prices=prices * 1.1)
    assert first == historical_window_evidence(prices, net, held, 1200, dates,
                                               spy_prices=prices * 1.1)
    assert first["overlapping_samples"] is True
    assert first["independent_observations_added"] == 0
    assert first["selection_eligible"] is False
    assert first["paper_qualification_eligible"] is False
    assert first["spy_status"] == "aligned"
    for section, start, end in (("training", 0, 1200),
                                ("holdout", 1200, len(net))):
        report = first[section]
        assert report["sessions"] == end - start
        assert [h["horizon_sessions"] for h in report["horizons"]] == list(HORIZONS)
        for horizon in report["horizons"]:
            assert 1 <= horizon["window_count"] <= 6
            assert horizon["disjoint_window_count"] == (
                (end - start) // horizon["horizon_sessions"])
            assert horizon["disjoint_beat_spy_count"] is not None
            assert 0 <= horizon["profitable_count"] <= horizon["window_count"]
            for example in horizon["examples"]:
                assert dates[start + 1] <= example["start"] <= example["end"] <= dates[end]


def test_holdout_changes_cannot_mutate_training_window_evidence():
    prices, net, held, dates = fixture_history()
    original = historical_window_evidence(prices, net, held, 1200, dates)
    altered_prices = prices.copy()
    # Change only prices after the frozen training boundary.
    altered_prices[1201:] *= np.linspace(1.5, 2.0, len(prices) - 1201)
    strategy = Strategy("trend", "trend", 40, 120)
    changed = historical_window_evidence(
        altered_prices, backtest(strategy, altered_prices),
        signal(strategy, altered_prices)[:-1], 1200, dates)
    assert original["training"] == changed["training"]
    assert original["holdout"] != changed["holdout"]


def test_missing_or_misaligned_spy_is_not_imputed():
    prices, net, held, dates = fixture_history(1200)
    result = historical_window_evidence(prices, net, held, 650, dates,
                                        spy_prices=prices[:-1])
    assert result["spy_status"] == "unavailable_not_aligned"
    for part in ("training", "holdout"):
        for h in result[part]["horizons"]:
            assert h["beat_spy_count"] is None
            assert h["disjoint_beat_spy_count"] is None
            assert h["median_spy_return"] is None


def test_cash_and_costs_do_not_become_fake_positive_strategy_returns():
    prices = np.full(1001, 100.0)
    net = np.zeros(1000)
    held = np.zeros(1000)
    dates = [(date(2016, 1, 1) + timedelta(days=i)).isoformat()
             for i in range(len(prices))]
    result = historical_window_evidence(prices, net, held, 500, dates)
    for h in result["holdout"]["horizons"]:
        assert h["profitable_count"] == 0
        assert h["median_return"] == 0
        assert h["median_etf_return"] < 0
    # Inherited positions pay the same rebased entry cost as buy and hold.
    held[:] = 1
    invested = historical_window_evidence(prices, net, held, 500, dates)
    assert invested["holdout"]["horizons"][0]["median_return"] == pytest.approx(-.0008)


def test_invalid_window_inputs_fail_closed():
    prices, net, held, dates = fixture_history(1000)
    with pytest.raises(ValueError):
        historical_window_evidence(prices, net, held, 0, dates)
    with pytest.raises(ValueError):
        historical_window_evidence(prices, net, held, 500, dates[:-1])
    prices[10] = np.nan
    with pytest.raises(ValueError):
        historical_window_evidence(prices, net, held, 500, dates)


def test_daily_audit_persists_window_reports_without_creating_forward_evidence():
    from datetime import datetime, timezone
    from midas import pipeline
    from midas.research import daily_idea
    from midas.research_runtime import audit_evaluation
    from midas.research_score import SCORE_VERSION

    prices, _, _, dates = fixture_history(710)
    bars = [{"t": dates[i] + "T20:00:00Z", "c": float(p)}
            for i, p in enumerate(prices)]
    result = pipeline.evaluate("GLD", bars, daily_idea(date(2026, 10, 16)),
                               "daily", 20)

    class RecordingStore:
        def __init__(self):
            self.reports = {}
            self.states = {}
        def record_evidence(self, key, period, asof, fingerprint, summary):
            self.reports[key] = (period, summary)
        def enqueue_stress(self, *args, **kwargs):
            return True
        def get_state(self, key):
            return self.states.get(key)
        def set_state(self, key, value):
            self.states[key] = value

    store = RecordingStore()
    audit_evaluation(store, result, bars, spy_bars=bars)
    assert len(store.reports) == len(result["optimization"]["trials"])
    for period, q in store.reports.values():
        assert period == "daily"
        assert q["version"] == SCORE_VERSION
        assert q["historical_windows"]["spy_status"] == "aligned"
        assert q["historical_windows"]["independent_observations_added"] == 0
        assert "forward_sessions" not in q["historical_windows"]
        assert q["historical_windows"]["holdout"]["sessions"] > 0
    assert result["status"] == "RESEARCH_ONLY"
