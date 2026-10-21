#!/usr/bin/env python3
"""Reproduce the dated hypothesis check from an exported Alpaca bar response.

The export and optional additions remain local evidence inputs and are never
committed. Candidate selection uses only the first 55% through `evaluate`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from midas.core import TRAIN_SHARE, backtest, metrics, signal
from midas.pipeline import evaluate
from midas.research import daily_idea
from datetime import date


def net_returns(held, prices, cost_bps):
    returns = prices[1:] / prices[:-1] - 1
    costs = np.abs(np.diff(np.r_[0., held])) * cost_bps / 10_000
    return held * returns - costs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('export', type=Path)
    parser.add_argument('--append', type=Path)
    args = parser.parse_args()
    payload = json.loads(args.export.read_text())
    by_symbol = payload['bars']
    if args.append:
        additions = json.loads(args.append.read_text())
        for symbol, bar in additions.items():
            if all(existing['timestamp'] != bar['timestamp'] for existing in by_symbol[symbol]):
                by_symbol[symbol].append(bar)
    normalized = {symbol: sorted(rows, key=lambda row: row['timestamp'])
                  for symbol, rows in sorted(by_symbol.items())}
    source_hash = hashlib.sha256(json.dumps(normalized, sort_keys=True,
                                            separators=(',', ':')).encode()).hexdigest()
    idea = daily_idea(date(2026, 10, 21))
    report = {
        'research_date': '2026-10-21',
        'status': 'RESEARCH_ONLY',
        'source': 'Alpaca IEX completed daily bars',
        'source_sha256': source_hash,
        'candidate_parameters_predeclared': [[20,126],[40,126],[60,126]],
        'training_share': TRAIN_SHARE,
        'bootstrap_requested_per_eligible_selected_asset': 10_000,
        'assets': {},
    }
    for symbol, rows in normalized.items():
        bars = [{'t': row['timestamp'], 'c': row['close']} for row in rows]
        prices = np.asarray([row['close'] for row in rows], dtype=float)
        result = evaluate(symbol, bars, idea, 'daily', 10_000)
        selected = next(candidate for candidate in idea['candidates']
                        if candidate.fast == result['fast'] and candidate.slow == result['slow'])
        lower = int(len(prices) * TRAIN_SHARE) - 1
        selected_signal = signal(selected, prices)
        one_bar_late = np.r_[0., selected_signal[:-2]]
        trend = np.zeros(len(prices))
        for t in range(selected.slow - 1, len(prices)):
            trend[t] = float(prices[t] > prices[t-selected.slow+1])
        report['assets'][symbol] = {
            'bars': len(rows),
            'from': rows[0]['timestamp'],
            'through': rows[-1]['timestamp'],
            'selected': [result['fast'], result['slow']],
            'training_score': result['selection_score_train'],
            'training': result['train'],
            'holdout': result['out_of_sample'],
            'holdout_entries': result['holdout_entries'],
            'holdout_active_bars': result['holdout_active_bars'],
            'stress': result['robustness'],
            'gates': result['gates'],
            'passed_research_gates': result['passed_research_gates'],
            'controls': {
                'unscaled_same_trend_gate': metrics(net_returns(trend[:-1], prices, 8)[lower:]),
                'buy_and_hold': result['baseline_oos'],
                'one_additional_bar_latency': metrics(net_returns(one_bar_late, prices, 8)[lower:]),
            },
            'cost_sensitivity': {
                str(bps): metrics(backtest(selected, prices, bps)[lower:])
                for bps in (8, 16, 32)
            },
        }
    report['qualified_assets'] = [symbol for symbol, value in report['assets'].items()
                                  if value['passed_research_gates']]
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
