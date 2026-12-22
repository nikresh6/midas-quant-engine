// Pure presentation helpers for the v5 terminal. They format and align recorded
// values; they never estimate, fill or invent one.
export const ETFS = ["SPY", "QQQ", "IWM", "TLT", "GLD"];
export const ETF_NAMES = {SPY: "S&P 500", QQQ: "Nasdaq 100", IWM: "US small companies", TLT: "Long Treasury bonds", GLD: "Gold"};
export const REGIMES = {
  calm_up: {label: "Calm uptrend", token: "--c1", up: true}, turbulent_up: {label: "Turbulent uptrend", token: "--c3", up: true},
  calm_down: {label: "Quiet decline", token: "--c2", up: false}, turbulent_down: {label: "Stressed decline", token: "--c4", up: false}};
export const SLEEVES = {momentum: "Momentum", trend_filter: "Trend filter", breakout: "Breakout", pullback: "Pullback", relative_strength: "Relative strength"};
export const PORTFOLIO_NAMES = {"adaptive-etf-v5": "Adaptive ETF", "risk-balanced-v5": "Risk balanced", "equal-hold-v5": "Equal-weight hold",
  "thesis-v5": "Thesis book", "spy-hold-v5": "SPY hold", "alternative-primary": "Alternative fund", "quant-primary": "ETF fund"};

export const finite = v => typeof v === "number" && Number.isFinite(v);
const NONE = "Not recorded";
export const usd = (v, digits = 2) => finite(v) ? v.toLocaleString("en-US", {style: "currency", currency: "USD", minimumFractionDigits: digits, maximumFractionDigits: digits}) : NONE;
export const pct = (v, digits = 2) => finite(v) ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v * 100).toFixed(digits)}%` : NONE;
export const share = (v, digits = 0) => finite(v) ? `${v < -5e-7 ? "−" : ""}${Math.abs(v * 100).toFixed(digits)}%` : NONE;
export const bp = v => finite(v) ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(0)} bp` : NONE;
export const num = (v, digits = 2) => finite(v) ? `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}` : NONE;
export const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
export function day(v, year = false) {
  if (typeof v !== "string" || !/^\d{4}-\d{2}-\d{2}/.test(v)) return NONE;
  return new Date(v.slice(0, 10) + "T12:00:00Z").toLocaleDateString("en-US", {month: "short", day: "numeric", timeZone: "UTC", ...(year ? {year: "numeric"} : {})});
}
export function stamp(v) {
  const d = new Date(v);
  return typeof v === "string" && !Number.isNaN(+d) ? d.toLocaleString("en-US", {month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York"}) + " ET" : NONE;
}
export const clock = m => finite(m) ? `${((Math.floor(m / 60) + 11) % 12) + 1}:${String(m % 60).padStart(2, "0")} ${m >= 720 ? "pm" : "am"}` : NONE;
export const tone = v => !finite(v) || Math.abs(v) < 5e-7 ? "" : v > 0 ? "up" : "down";

/** Allow-list for the server proxy. Anything else is refused before a request is made. */
export function enginePath(parts) {
  if (!Array.isArray(parts)) return null;
  const [kind, id] = parts;
  if (parts.length === 1 && ["overview", "laboratory"].includes(kind)) return `/v1/v5/${kind}`;
  if (parts.length !== 2) return null;
  if (kind === "market" && /^[A-Z]{1,5}(-[A-Z])?$/.test(id)) return `/v1/v5/market/${id}`;
  if (kind === "thesis") {
    let key;
    try { key = decodeURIComponent(id); } catch { return null; }
    if (/^[A-Za-z0-9:._-]{1,120}$/.test(key) && !/^\.+$/.test(key)) return `/v1/v5/thesis/${encodeURIComponent(key)}`;
  }
  return null;
}

export const PAGES = ["today", "funds", "markets", "ideas", "evidence", "system"];
export function parseRoute(hash) {
  const [page, ...rest] = String(hash || "").replace(/^#\/?/, "").split("/");
  let id = null;
  try { id = rest.length ? decodeURIComponent(rest.join("/")) : null; } catch { id = null; }
  return PAGES.includes(page) ? {page, id: id || null} : {page: "today", id: null};
}
export const routeHash = (page, id) => `#/${page}${id ? "/" + encodeURIComponent(id) : ""}`;

/** Rebase series to 100 at their first shared date. Never compares different windows. */
export function rebase(series) {
  const usable = series.filter(s => s.dates?.length > 1);
  if (!usable.length) return {dates: [], series: []};
  const maps = usable.map(s => new Map(s.dates.map((d, i) => [d, s.values[i]])));
  const start = usable.map(s => s.dates[0]).sort().at(-1);
  const base = [...maps[0].keys()].sort().find(d => d >= start && maps.every(m => finite(m.get(d)) && m.get(d) > 0));
  if (!base) return {dates: [], series: []};
  const dates = [...new Set(usable.flatMap(s => s.dates))].filter(d => d >= base).sort();
  return {dates, base, series: usable.map((s, i) => ({...s, values: dates.map(d => finite(maps[i].get(d)) ? 100 * maps[i].get(d) / maps[i].get(base) : null)}))};
}
/** v2 fund history to {dates, values}. Incomplete valuations become gaps. */
export function legacyCurve(ledger) {
  const rows = (ledger?.history || []).filter(r => typeof r.session === "string");
  return {dates: rows.map(r => r.session), values: rows.map(r => r.complete === true && finite(r.equity) ? r.equity : null)};
}

/** Normal density of the estimated edge, for drawing the actual decision rule. */
export function edgeCurve(edge, sd, cost, points = 81) {
  if (!finite(edge) || !finite(sd) || sd <= 0) return [];
  const low = Math.min(edge - 3.2 * sd, cost - sd, -sd * .5), high = Math.max(edge + 3.2 * sd, cost + sd);
  return Array.from({length: points}, (_, i) => {
    const x = low + (high - low) * i / (points - 1);
    return {x, y: Math.exp(-.5 * ((x - edge) / sd) ** 2)};
  });
}

/** Keep only fills on charted sessions, one portfolio set, newest style for the chart library. */
export function visibleMarkers(markers, dates, portfolios) {
  const known = new Set(dates);
  return (markers || []).filter(m => known.has(m.session) && portfolios.includes(m.portfolio));
}

/** Plain-language summary built only from recorded state. */
export function brief(v5) {
  const assets = v5?.etf?.decision?.assets || [];
  if (!assets.length) return {headline: "MiDAS has not recorded its first v5 session yet.", lines: ["The new models start with the first completed market close after release. Nothing is backfilled."]};
  const up = assets.filter(a => REGIMES[a.regime]?.up).length, n = assets.length;
  const words = ["None", "One", "Two", "Three", "Four", "Five"];
  const headline = up === n ? `All ${words[n].toLowerCase()} markets are in uptrends.` : up === 0 ? `All ${words[n].toLowerCase()} markets are below trend.` : `${words[up]} of ${words[n].toLowerCase()} markets ${up === 1 ? "is" : "are"} in ${up === 1 ? "an uptrend" : "uptrends"}.`;
  const base = assets.reduce((s, a) => s + a.base_weight, 0), target = assets.reduce((s, a) => s + a.target_weight, 0);
  const lines = [base - target > .005
    ? `Timing rules that have earned trust cut the ETF model from ${share(base)} invested to ${share(target)}.`
    : `The ETF model is ${share(target)} invested. ${up < n ? "Several rules want out, but none" : "No timing rule"} has earned the right to overrule risk balancing yet.`];
  const t = v5.thesis;
  if (t) {
    const latest = t.recent.filter(c => c.session === t.last_session);
    const acted = latest.filter(c => ["ordered", "open"].includes(c.status)).length;
    lines.push(`The company model holds ${plural(t.portfolio.holdings.length, "position")}. It read ${plural(latest.length, "new event")} at the last close and acted on ${acted || "none"}.`);
  }
  return {headline, lines};
}
