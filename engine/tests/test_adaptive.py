"""Adaptive learning regressions use synthetic data only, never proof of alpha."""
from datetime import date
import numpy as np
import pytest

from midas import adaptive
from midas.core import Strategy
from midas.research import all_candidates


class FakeStore:
    def __init__(self):
        self.states = {}
        self.events = []

    def get_state(self, key):
        return self.states.get(key)

    def set_state(self, key, value):
        self.states[key] = value

    def event(self, kind, payload):
        self.events.append((kind, payload))


def sample_prices(seed=7, length=720):
    p = 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0006, 0.011, length)))
    return p


def data_for_symbols():
    return {
        name: [{"t": f"2026-{1+i//28:02}-{1+i%28:02}T16:00:00Z", "c": float(v)}
               for i, v in enumerate(sample_prices(seed))]
        for name, seed in (("SPY", 2), ("QQQ", 3), ("IWM", 4))
    }


def test_neighbors_are_bounded_valid_and_do_not_mutate_parent():
    baseline = Strategy("trend", "trend", 20, 80)
    result = adaptive.neighbors(baseline)
    assert len(result) == 4
    assert {(s.fast, s.slow) for s in result} == {
        (23,80),(17,80),(20,90),(20,70)}
    assert all(s.family == "trend" for s in result)
    assert baseline.fast == 20 and baseline.slow == 80


def test_registered_variants_only_allow_reviewed_families_and_distinct_keys():
    store = FakeStore()
    baseline = adaptive.registered_candidates(store)
    assert len(baseline) == len(all_candidates())
    record = {"family":"trend","fast":23,"slow":80,
              "status":"RESEARCH_ONLY","created_on":"2026-11-02"}
    store.set_state(adaptive.REGISTRY_KEY, [record, record])
    actual = adaptive.registered_candidates(store)
    assert len(actual) == len(baseline)+1
    assert len({(s.family,s.fast,s.slow) for s in actual}) == len(actual)
    store.set_state(adaptive.REGISTRY_KEY, [{**record, "family":"unreviewed-python"}])
    with pytest.raises(ValueError, match="unreviewed"):
        adaptive.registered_candidates(store)


def test_training_parent_screen_never_reads_holdout_or_forward():
    class Protected(dict):
        def __getitem__(self, key):
            if key in ("out_of_sample", "forward", "diagnostics"):
                pytest.fail("Protected holdout was consulted for adaptation")
            return super().__getitem__(key)

        def get(self, key, default=None):
            if key in ("out_of_sample", "forward", "diagnostics"):
                pytest.fail("Protected holdout was consulted for adaptation")
            return super().get(key, default)

    trial = Protected({"family":"trend","fast":20,"slow":80,
                       "score":1.1,"informative":True,
                       "out_of_sample":{"total_return":999}})
    events = [{"symbol":s,"optimization":{"trials":[trial]}}
              for s in ("SPY","QQQ","IWM")]
    parents = adaptive._training_evidence(events, all_candidates())
    assert parents and (parents[0].family,parents[0].fast,parents[0].slow) == ("trend",20,80)


def test_pairwise_challenger_comparison_cannot_see_new_holdout():
    p = sample_prices(41, 810)
    parent = Strategy("trend 20/80", "trend", 20, 80)
    child = Strategy("trend 23/80", "trend", 23, 80)
    before = adaptive._compare_on_training(parent, child, {"SPY":p})
    boundary = int(len(p)*.55)
    changed = p.copy()
    changed[boundary:] = p[boundary-1]*np.exp(
        np.linspace(0,-.7,len(p)-boundary))
    after = adaptive._compare_on_training(parent, child, {"SPY":changed})
    assert before == after
    assert before["protected_holdout_consulted"] is False


def test_daily_acceptance_requires_multifund_training_evidence_and_deduplicates(monkeypatch):
    store = FakeStore()
    rows = []
    for symbol in ("SPY","QQQ","IWM"):
        rows.append({"symbol":symbol,"optimization":{"trials":[{
            "family":"trend","fast":20,"slow":80,
            "score":0.9,"informative":True}]}})
    def fake_compare(parent, challenger, prices):
        return {"passed":challenger.fast == 23,
                "mean_training_score_delta":0.35 if challenger.fast == 23 else -0.3,
                "improved_assets":3 if challenger.fast == 23 else 0,
                "assets_evaluated":3,
                "asset_evidence":[],"selection_data":"training_prefix_only",
                "protected_holdout_consulted":False}
    monkeypatch.setattr(adaptive, "_compare_on_training", fake_compare)
    evidence = data_for_symbols()
    first = adaptive.improve_daily(store, date(2026,11,2), evidence, rows)
    assert first["status"] == "RESEARCH_CHALLENGER_REGISTERED"
    assert first["accepted"]["family"] == "trend"
    assert first["accepted"]["fast"] == 23
    assert first["strategy_count_after"] == first["strategy_count_before"] + 1
    assert first["forward_sessions_inherited"] == 0
    assert first["paper_eligible"] is False
    assert len(store.get_state(adaptive.REGISTRY_KEY)) == 1
    again = adaptive.improve_daily(store, date(2026,11,2), evidence, rows)
    assert again == first
    assert len(store.get_state(adaptive.REGISTRY_KEY)) == 1
    assert len(store.events) == 1


def test_missing_real_price_data_never_registers_strategy():
    store = FakeStore()
    report = adaptive.improve_daily(store, date(2026,11,2), {}, [])
    assert report["status"] == "INSUFFICIENT_REAL_PRICE_DATA"
    assert store.get_state(adaptive.REGISTRY_KEY) is None
    assert report["accepted"] is None


def test_reviewed_registry_change_does_not_repeat_identical_failed_training_pairs(monkeypatch):
    """Registry growth cannot turn cached failed training screens into new learning."""
    store = FakeStore()
    prices = data_for_symbols()
    rows = [{"symbol": symbol, "optimization": {"trials": [{
        "family": "trend", "fast": 20, "slow": 80,
        "score": 0.9, "informative": True,
    }]}} for symbol in ("SPY", "QQQ", "IWM")]
    calls = []

    def reject(parent, challenger, price_data):
        calls.append((parent.family, challenger.family))
        return {"passed": False, "mean_training_score_delta": -0.1,
                "improved_assets": 0, "assets_evaluated": 3,
                "asset_evidence": [], "selection_data": "training_prefix_only",
                "protected_holdout_consulted": False}

    monkeypatch.setattr(adaptive, "_compare_on_training", reject)
    original = adaptive.all_candidates
    first = adaptive.improve_daily(store, date(2026, 11, 16), prices, rows)
    assert first["proposals_screened"] > 0
    previous_calls = len(calls)
    repeated = adaptive.improve_daily(store, date(2026, 11, 17), prices, rows)
    assert repeated["status"] == "NO_NEW_TRAINING_EVIDENCE"
    assert repeated["proposals_screened"] == 0
    assert len(calls) == previous_calls

    monkeypatch.setattr(adaptive, "all_candidates",
                        lambda: original() + [Strategy("Reviewed", "reviewed_new", 5, 40)])
    changed = adaptive.improve_daily(store, date(2026, 11, 18), prices, rows)
    assert changed["proposals_screened"] == 0
    assert changed["reviewed_registry_variants"] == len(original()) + 1
    assert len(calls) == previous_calls
    assert changed["identical_failed_screens_skipped"] > 0
    assert first["screened_summary"][0]["failure_reasons"]
    assert changed["paper_eligible"] is False
    assert changed["forward_sessions_inherited"] == 0
    assert store.get_state(adaptive.REGISTRY_KEY) is None
