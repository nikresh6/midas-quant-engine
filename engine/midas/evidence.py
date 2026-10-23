"""Reporting-only comparisons. Never used by the optimizer or order controller.

Costs are charged on each position change, including exits, as in core.backtest.
The holdout inherits the position at the training boundary. Buy-and-hold instead
enters at that boundary and pays one entry cost. No forced liquidation is added.
"""
import hashlib
import json
import numpy as np
from .core import metrics

EVIDENCE_VERSION = "evidence-v2-robust-training"


def data_fingerprint(bars, include_opens=False):
    # Include every input consumed by the candidate pool. Legacy hashes stay
    # unchanged for close-only pools; revised opens cannot borrow old evidence.
    payload = ([(b['t'], float(b['c']), float(b['o'])) for b in bars] if include_opens
               else [(b["t"], float(b["c"])) for b in bars])
    return hashlib.sha256(json.dumps(payload, separators=(",", ":"),
                                    allow_nan=False).encode()).hexdigest()


def comparisons(prices, held, lower):
    """Causal positions are provided by the caller; never fit on these outputs."""
    p, held = np.asarray(prices, dtype=float), np.asarray(held, dtype=float)
    raw = p[1:] / p[:-1] - 1
    turnover = np.abs(np.diff(np.r_[0., held]))
    costs = {str(bps): metrics((held * raw - turnover * bps / 10_000)[lower:])
             for bps in (8, 16, 32)}
    baseline = raw[lower:].copy()
    baseline[0] -= .0008
    # One extra closed-bar delay tests timing fragility without future prices.
    delayed = np.r_[0., held[:-1]]
    delayed_net = delayed * raw - np.abs(np.diff(np.r_[0., delayed])) * .0008
    net = held * raw - turnover * .0008
    return {"version": EVIDENCE_VERSION, "reporting_only": True,
            "baseline": metrics(baseline), "baseline_name": "buy_and_hold_8bps_entry",
            "cost_bps": costs, "one_bar_delay": metrics(delayed_net[lower:]),
            "holdout_folds": [metrics(x) for x in np.array_split(net[lower:], 3)],
            "position_changes": int(np.count_nonzero(turnover[lower:])),
            "exposure": float(np.mean(held[lower:])),
            "annualization_bars": 252}
