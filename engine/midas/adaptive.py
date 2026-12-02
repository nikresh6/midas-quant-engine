"""Auditable adaptive research challengers, never automatic paper/live promotion.

The daily cycle searches bounded parameter neighbors using exclusively the
first 55% of historical closes. The protected 45% holdout, recent dashboard
rankings, paper forward P&L and broker positions NEVER influence challenger
creation or acceptance. Each accepted variant gets its own strategy key and
must earn its own independent forward observations from its admission date.
"""
from __future__ import annotations

from datetime import date
from hashlib import sha256
import json
from math import ceil, isfinite
from typing import Mapping

import numpy as np

from .core import Strategy, TRAIN_SHARE
from .learning import walk_forward_optimize
from .research import all_candidates

REGISTRY_KEY = "adaptive:variants:v1"
LATEST_KEY = "adaptive:latest:v1"
MAX_ADAPTIVE_VARIANTS = 60
MAX_DAILY_CHALLENGERS = 6
# Bump only after a reviewed change to the training evaluator or its costs.
SCREEN_VERSION = "v4"
MIN_ASSETS = 3
MIN_IMPROVED_ASSETS = 3
MIN_MEAN_IMPROVEMENT = 0.15


def _identity(s):
    return (s.family, s.fast, s.slow)


def registered_candidates(store):
    """Read code-approved families plus bounded, immutable research challengers."""
    baseline = all_candidates()
    families = {s.family for s in baseline}
    raw = store.get_state(REGISTRY_KEY) or []
    if not isinstance(raw, list) or len(raw) > MAX_ADAPTIVE_VARIANTS:
        raise ValueError("Invalid adaptive registry; must be a bounded list")
    output = list(baseline)
    seen = {_identity(s) for s in output}
    for row in raw:
        if not isinstance(row, dict) or row.get("status") != "RESEARCH_ONLY":
            raise ValueError("Invalid adaptive registry record")
        if row.get("family") not in families:
            raise ValueError("Adaptive variants cannot introduce unreviewed families")
        fast, slow = row.get("fast"), row.get("slow")
        if type(fast) is not int or type(slow) is not int:
            raise ValueError("Adaptive horizons must be integers")
        candidate = Strategy(f"Adaptive {row['family']} · {fast}/{slow}",
                             row["family"], fast, slow)
        candidate.validate()
        if _identity(candidate) not in seen:
            output.append(candidate)
            seen.add(_identity(candidate))
    return output


def neighbors(parent):
    """Fixed, small, predeclared parameter neighborhood, never code synthesis."""
    proposals = ((parent.fast + 3, parent.slow),
                 (parent.fast - 3, parent.slow),
                 (parent.fast, parent.slow + 10),
                 (parent.fast, parent.slow - 10))
    results = []
    for fast, slow in proposals:
        if not 2 <= fast < slow <= 220:
            continue
        candidate = Strategy(f"Adaptive {parent.family} · {fast}/{slow}",
                             parent.family, fast, slow)
        try:
            candidate.validate()
        except ValueError:
            continue
        if _identity(candidate) != _identity(parent) and _identity(candidate) not in {_identity(s) for s in results}:
            results.append(candidate)
    return results


def _prices(bars):
    ordered = sorted((b for b in bars if b.get("t") and b.get("c")),
                     key=lambda b: b["t"])
    values = np.asarray([float(b["c"]) for b in ordered], dtype=float)
    if (len(values) < 400 or not np.isfinite(values).all()
            or (values <= 0).any()):
        return None
    return values


def _training_evidence(evaluations, candidates):
    """Rank prospective parents using training-fold scores ONLY."""
    allowed = {_identity(s): s for s in candidates}
    records = {}
    for evaluation in evaluations:
        symbol = evaluation.get("symbol")
        trials = (evaluation.get("optimization") or {}).get("trials") or []
        for trial in trials:
            key = (trial.get("family"), trial.get("fast"), trial.get("slow"))
            score = trial.get("score")
            if (key not in allowed or not trial.get("informative")
                    or type(score) not in (int, float) or not isfinite(score)):
                continue
            records.setdefault(key, {})[symbol] = float(score)
    eligible = [(sum(scores.values()) / len(scores), allowed[key])
                for key, scores in records.items() if len(scores) >= MIN_ASSETS]
    eligible.sort(key=lambda item: (-item[0], item[1].family,
                                    item[1].fast, item[1].slow))
    return [s for _, s in eligible]


def _compare_on_training(parent, challenger, price_data, training_counts=None):
    """No holdout or forward inputs are read, even to break a tie."""
    per_asset = []
    for symbol, prices in sorted(price_data.items()):
        try:
            opt = walk_forward_optimize([parent, challenger], prices,
                                        (training_counts or {}).get(symbol))
        except ValueError:
            continue
        parent_trial, child_trial = opt["trials"]
        parent_score, child_score = parent_trial["score"], child_trial["score"]
        delta = float(child_score - parent_score)
        good = (bool(child_trial["informative"])
                and bool(child_trial["training_robustness"]["passed"])
                and isfinite(delta))
        per_asset.append({
            "symbol": symbol, "parent_train_score": float(parent_score),
            "challenger_train_score": float(child_score), "delta": delta,
            "challenger_train_informative": bool(child_trial["informative"]),
            "challenger_train_robust": bool(child_trial["training_robustness"]["passed"]),
            "training_prices": opt["training_prices"],
            "train_prefix_sha256": sha256(
                np.asarray(prices[:opt["training_prices"]], dtype="<f8").tobytes()
            ).hexdigest(),
            "improved": good and delta > 0,
        })
    usable = [x for x in per_asset if x["challenger_train_informative"] and x["challenger_train_robust"]]
    improved = sum(x["improved"] for x in per_asset)
    mean_delta = (sum(x["delta"] for x in per_asset) / len(per_asset)
                  if per_asset else None)
    passed = (len(per_asset) >= MIN_ASSETS and len(usable) >= MIN_ASSETS
              and improved >= max(MIN_IMPROVED_ASSETS, ceil(len(per_asset) * 0.6))
              and mean_delta >= MIN_MEAN_IMPROVEMENT
              and min(x["delta"] for x in per_asset) > -1.0)
    return {"passed": bool(passed), "mean_training_score_delta": mean_delta,
            "improved_assets": improved, "assets_evaluated": len(per_asset),
            "asset_evidence": per_asset,
            "selection_data": "training_prefix_only",
            "protected_holdout_consulted": False}


def _screen_key(training_digest, parent, challenger):
    """An identical pair on the same frozen input is one experiment, not progress."""
    identity = json.dumps([_identity(parent), _identity(challenger)], separators=(",", ":"))
    # TiDB engine_state.state_key is VARCHAR(120). Hash the complete identity
    # together, not two separate hex digests. No migration or truncation.
    digest = sha256(json.dumps([training_digest, identity], separators=(",", ":")).encode()).hexdigest()
    return f"adaptive:screen:{SCREEN_VERSION}:{digest}"


def _failure_reasons(assessment):
    """Explicit training-only gate diagnostics; older records may lack detail."""
    reasons = []
    assets = assessment.get("asset_evidence") or []
    if assessment["assets_evaluated"] < MIN_ASSETS:
        reasons.append("insufficient_assets")
    if assets and sum(bool(x.get("challenger_train_informative")) for x in assets) < MIN_ASSETS:
        reasons.append("insufficient_training_activity")
    if assets and sum(bool(x.get("challenger_train_robust")) for x in assets) < MIN_ASSETS:
        reasons.append("training_robustness")
    if assessment["improved_assets"] < max(MIN_IMPROVED_ASSETS, ceil(assessment["assets_evaluated"] * 0.6)):
        reasons.append("insufficient_cross_asset_improvement")
    delta = assessment.get("mean_training_score_delta")
    if delta is None or delta < MIN_MEAN_IMPROVEMENT:
        reasons.append("insufficient_mean_improvement")
    if assets and min(x["delta"] for x in assets) <= -1.0:
        reasons.append("large_asset_regression")
    return reasons


def improve_daily(store, day: date, bars_by_symbol: Mapping, evaluations, training_counts=None):
    """Attempt one training-only improvement, persist the decision every day.

    Successful challengers are registered as RESEARCH_ONLY. They are not
    qualifying paper strategies; next-session forward data starts separately.
    """
    day_text = day.isoformat()
    existing = store.get_state(f"adaptive:decision:{day_text}:v1")
    if existing is not None:
        return existing

    raw = store.get_state(REGISTRY_KEY) or []
    registered = registered_candidates(store)
    report = {"date": day_text, "status": "NO_QUALIFIED_IMPROVEMENT",
              "strategy_count_before": len(registered),
              "strategy_count_after": len(registered),
              "proposals_screened": 0, "accepted": None,
              "selection_data": "training_prefix_only",
              "protected_holdout_consulted": False,
              "forward_sessions_inherited": 0,
              "paper_eligible": False}
    if len(raw) >= MAX_ADAPTIVE_VARIANTS:
        report["status"] = "ADAPTIVE_REGISTRY_CAP"
    else:
        price_data = {}
        for symbol, bars in bars_by_symbol.items():
            prices = _prices(bars)
            if prices is not None:
                price_data[symbol] = prices
        if len(price_data) < MIN_ASSETS:
            report["status"] = "INSUFFICIENT_REAL_PRICE_DATA"
        else:
            # Key experiments by actual frozen training inputs, not registry size.
            # Include symbol names, boundaries and price hashes to avoid ambiguous joins.
            input_rows = []
            for symbol, prices in sorted(price_data.items()):
                boundary = (training_counts or {}).get(symbol, int(len(prices)*TRAIN_SHARE))
                frozen = np.asarray(prices[:boundary], dtype="<f8")
                input_rows.append([symbol, len(frozen), sha256(frozen.tobytes()).hexdigest()])
            training_digest = sha256(json.dumps(input_rows).encode()).hexdigest()
            report["reviewed_registry_variants"] = len(all_candidates())
            report["trigger"] = "unseen_training_only_pair"
            report["training_digest"] = training_digest
            seen = {_identity(s) for s in registered}
            parents = _training_evidence(evaluations, registered)[:3]
            if not parents:
                report["reason"] = "No informative training-only parent across three funds."
            # Interleave parents so the daily cap cannot starve the second and third.
            pools = [neighbors(parent) for parent in parents]
            candidates = []
            for i in range(max((len(pool) for pool in pools), default=0)):
                for parent, pool in zip(parents, pools):
                    if i < len(pool) and _identity(pool[i]) not in seen:
                        candidates.append((parent, pool[i]))
            winners, evaluated = [], []
            skipped = 0
            for parent, challenger in candidates:
                key = _screen_key(training_digest, parent, challenger)
                cached = store.get_state(key)
                if isinstance(cached, dict):
                    skipped += 1
                    continue
                if report["proposals_screened"] >= MAX_DAILY_CHALLENGERS:
                    continue
                assessment = (_compare_on_training(parent, challenger, price_data, training_counts)
                              if training_counts else _compare_on_training(parent, challenger, price_data))
                reasons = _failure_reasons(assessment)
                record = {"parent": list(_identity(parent)),
                          "challenger": list(_identity(challenger)),
                          "passed": assessment["passed"],
                          "mean_training_score_delta": assessment["mean_training_score_delta"],
                          "improved_assets": assessment["improved_assets"],
                          "failure_reasons": reasons,
                          "assessment": assessment}
                # Persist unsuccessful screens too; never count a cached run as new learning.
                # Passing alternatives are recorded in the daily decision but may be revisited
                # if not selected; a rejected identical experiment never needs repeating.
                if not assessment["passed"]:
                    store.set_state(key, record)
                report["proposals_screened"] += 1
                evaluated.append(record)
                if assessment["passed"]:
                    winners.append((assessment["mean_training_score_delta"], challenger, parent, assessment))
            report["screened_summary"] = evaluated
            report["identical_failed_screens_skipped"] = skipped
            if candidates and not evaluated:
                report["status"] = "NO_NEW_TRAINING_EVIDENCE"
                report["reason"] = "No unseen challenger remains in the bounded training neighborhood."
            elif evaluated and not winners:
                report["reason"] = "No newly screened challenger passed the multi-fund training gates."
            if winners:
                winners.sort(key=lambda x: (-x[0], x[1].family, x[1].fast, x[1].slow))
                _, child, parent, proof = winners[0]
                item = {"family": child.family, "fast": child.fast,
                        "slow": child.slow, "parent": list(_identity(parent)),
                        "created_on": day_text, "status": "RESEARCH_ONLY",
                        "evidence": proof}
                store.set_state(REGISTRY_KEY, [*raw, item])
                report["status"] = "RESEARCH_CHALLENGER_REGISTERED"
                report["accepted"] = item
                report["strategy_count_after"] += 1
    store.set_state(f"adaptive:decision:{day_text}:v1", report)
    store.set_state(LATEST_KEY, report)
    store.event("adaptive_daily_research", {
        "date": day_text, "status": report["status"],
        "proposals_screened": report["proposals_screened"],
        "accepted": (list(_identity(Strategy("accepted",
                    report["accepted"]["family"], report["accepted"]["fast"],
                    report["accepted"]["slow"]))) if report["accepted"] else None)})
    return report
