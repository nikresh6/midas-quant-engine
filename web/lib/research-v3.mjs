export const FUNDS = ["SPY", "QQQ", "IWM", "TLT", "GLD"];

export function dataCoverage(data) {
  const rows = new Map();
  const add = (symbol, period, evaluation) => {
    if (!["daily", "hourly"].includes(period)) return;
    const result = evaluation.result || evaluation;
    const coverage = evaluation.data_coverage || result.data_coverage;
    const asof = evaluation.asof || coverage?.last_bar;
    if (!symbol || !period || !coverage || !asof) return;
    const key = `${symbol}:${period}`;
    const old = rows.get(key);
    if (old && old.asof >= asof) return;
    rows.set(key, {
      symbol, period, asof, data_coverage: coverage,
      bars: coverage.bars ?? result.bars,
      source: result.source || coverage.feed || "Unavailable",
    });
  };
  for (const result of data?.research || []) add(result.symbol, result.period, result);
  // Recent activity can contain only hourly jobs. The saved per-strategy
  // evaluations retain daily coverage even after hourly records fill that list.
  for (const row of data?.strategies || [])
    for (const [period, evaluation] of Object.entries(row.evaluations || {}))
      add(row.symbol, period, evaluation);
  return [...rows.values()].sort((a, b) =>
    FUNDS.indexOf(a.symbol) - FUNDS.indexOf(b.symbol) || a.period.localeCompare(b.period));
}
export const NAMES = {
  SPY: "US large cap",
  QQQ: "Nasdaq 100",
  IWM: "US small cap",
  TLT: "Long Treasuries",
  GLD: "Gold",
};
export const finite = (n) => typeof n === "number" && Number.isFinite(n);
export const number = (n, d = 0) =>
  finite(n)
    ? n.toLocaleString("en-US", {
        maximumFractionDigits: d,
        minimumFractionDigits: d,
      })
    : "—";
export const pct = (n) =>
  finite(n) ? `${n > 0 ? "+" : ""}${number(n * 100, 1)}%` : "—";
export const date = (s, time = false) => {
  if (!s) return "Unavailable";
  const d = new Date(
    !time || s.length === 10
      ? `${s.slice(0, 10)}T12:00:00Z`
      : s.includes("T") && !s.endsWith("Z") && !/[+-]\d\d:\d\d$/.test(s)
        ? `${s}Z`
        : s.replace(" ", "T") + (s.includes("T") || s.endsWith("Z") ? "" : "Z"),
  );
  return Number.isNaN(+d)
    ? "Unavailable"
    : new Intl.DateTimeFormat("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
        timeZone: "America/Chicago",
        ...(time ? { hour: "numeric", minute: "2-digit" } : {}),
      }).format(d);
};
export const title = (r) =>
  r?.name || `${r?.family || "Strategy"} · ${r?.fast ?? "—"}/${r?.slow ?? "—"}`;
export function ranked(rows) {
  return [...rows]
    .filter((r) => r.research_quality?.status !== "Retired")
    .sort((a, b) => {
      const av = a.research_quality?.score,
        bv = b.research_quality?.score;
      return (
        Number(finite(bv)) -
          Number(finite(av)) +
          (finite(av) && finite(bv) ? bv - av : 0) || a.key.localeCompare(b.key)
      );
    });
}
export function winners(rows) {
  return FUNDS.map((symbol) => ({
    symbol,
    row: ranked(
      rows.filter(
        (r) => r.symbol === symbol && finite(r.research_quality?.score),
      ),
    )[0],
  }));
}
export function latest(r, period = "daily") {
  return r?.evaluations?.[period];
}
export function stateClass(s) {
  return [
    "completed",
    "healthy",
    "connected",
    "reconciled",
    "Established",
  ].includes(s)
    ? "positive"
    : ["failed", "blocked", "Retired", "stale"].includes(s)
      ? "negative"
      : "muted";
}
