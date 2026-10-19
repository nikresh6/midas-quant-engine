// v0.4 compatibility: use real persisted comparisons while backend upgrades.
export function strategyRows(data) {
  if (data?.strategies?.length) return data.strategies;
  const rows = new Map();
  const ensure = (key, fields = {}) => {
    if (!rows.has(key)) {
      const [symbol, family, fast, slow] = key.split(':');
      rows.set(key, {key, symbol, family, fast: Number(fast), slow: Number(slow), evaluations: {}, forward: null, ...fields});
    }
    return rows.get(key);
  };
  for (const e of data?.experiments || []) for (const trial of e.trials || []) {
    const key = `${e.symbol}:${trial.family}:${trial.fast}:${trial.slow}`;
    const row = ensure(key, {name: trial.name});
    const old = row.evaluations[e.period];
    if (!old || e.asof > old.asof) row.evaluations[e.period] = {asof: e.asof, trial, selected: key === e.selected, out_of_sample: trial.out_of_sample};
  }
  for (const r of data?.research || []) {
    if (!r.strategy_key || !r.period) continue;
    const row = ensure(r.strategy_key, {name: r.name});
    const old = row.evaluations[r.period];
    if (!old || r.asof >= old.asof) row.evaluations[r.period] = {...(old?.asof === r.asof ? old : {}), asof: r.asof, result: r, out_of_sample: r.out_of_sample};
  }
  for (const r of data?.shadow_leaders || []) ensure(r.key).forward = r;
  return [...rows.values()];
}
export function rankedStrategies(rows, period, metric = 'training') {
  const score = r => metric === 'forward' ? r.forward?.return : metric === 'holdout' ? r.evaluations[period]?.out_of_sample?.total_return : r.evaluations[period]?.trial?.score;
  return [...rows].sort((a,b) => {
    const av = score(a), bv = score(b);
    const validA = Number.isFinite(av), validB = Number.isFinite(bv);
    return Number(validB)-Number(validA) || (validA && validB ? bv-av : 0) || a.key.localeCompare(b.key);
  });
}
