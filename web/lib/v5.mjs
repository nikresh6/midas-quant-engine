// Pure presentation helpers for the v5 terminal. They format and align recorded
// values; they never estimate, fill or invent one.
export const ETFS = ["SPY", "QQQ", "IWM", "TLT", "GLD"];
export const ETF_NAMES = {SPY: "S&P 500", QQQ: "Nasdaq 100", IWM: "US small companies", TLT: "Long Treasury bonds", GLD: "Gold"};
export const QUANT_ETFS = ["SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "GLD", "XLK", "XLE", "XLF"];
/** The three funds, in the order they are always shown. */
export const FUNDS = {alt: {label: "Alternative Data", token: "--gold", ink: "gold"}, etf: {label: "Balanced ETF", token: "--ivory", ink: "ink"}, quant: {label: "Adaptive Quant", token: "--violet", ink: "violet"}, spy: {label: "SPY", token: "--spy", ink: "spy"}};
export const FUND_PAGE = {alt: "alt", etf: "etfs", quant: "quant"};
export const REGIMES = {
  calm_up: {label: "Calm uptrend", token: "--c4", up: true}, turbulent_up: {label: "Turbulent uptrend", token: "--c1", up: true},
  calm_down: {label: "Quiet decline", token: "--c3", up: false}, turbulent_down: {label: "Stressed decline", token: "--c2", up: false}};
export const SLEEVES = {momentum: "Momentum", trend_filter: "Trend filter", breakout: "Breakout", pullback: "Pullback", relative_strength: "Relative strength"};
export const PORTFOLIO_NAMES = {"adaptive-etf-v5": "Adaptive ETF", "risk-balanced-v5": "Risk balanced", "equal-hold-v5": "Equal-weight hold", "thesis-v5": "Relationship model",
  "thesis-v6": "Relationship model", "thesis-v7": "Relationship model", "spy-hold-v5": "SPY hold", "alternative-primary": "Alternative Data", "quant-primary": "Balanced ETF"};

export const finite = v => typeof v === "number" && Number.isFinite(v);
const NONE = "Not recorded";
export const usd = (v, digits = 2) => finite(v) ? v.toLocaleString("en-US", {style: "currency", currency: "USD", minimumFractionDigits: digits, maximumFractionDigits: digits}) : NONE;
export const pct = (v, digits = 2) => finite(v) ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v * 100).toFixed(digits)}%` : NONE;
export const share = (v, digits = 0) => finite(v) ? `${v < -5e-7 ? "−" : ""}${Math.abs(v * 100).toFixed(digits)}%` : NONE;
export const bp = v => finite(v) ? `${v >= .5 ? "+" : v <= -.5 ? "−" : ""}${Math.abs(v).toFixed(0)} bp` : NONE;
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
// ---------- which open an order belongs to ----------
const NEW_YORK = {timeZone: "America/New_York"};
const nyDay = now => new Date(now).toLocaleDateString("sv-SE", NEW_YORK);
/** The moment a New York wall-clock time happens. Clocks change on Sundays, so a trading day has one offset. */
export function newYork(date, time) {
  const guess = Date.parse(`${date}T${time}:00Z`);
  return 2 * guess - Date.parse(new Date(guess).toLocaleString("sv-SE", NEW_YORK).replace(" ", "T") + "Z");
}
const weekday = d => new Date(d + "T12:00:00Z").toLocaleDateString("en-US", {weekday: "short", month: "short", day: "numeric", timeZone: "UTC"});
const hour = t => { const [h, m] = t.split(":").map(Number); return `${(h + 11) % 12 + 1}:${String(m).padStart(2, "0")} ${h >= 12 ? "PM" : "AM"} ET`; };
/** The daily record needs the official prices, so it is never written before this, even when trading ends early. */
export const SAVED_AFTER = "16:30", EXPECTED_BY = "18:00";
/** Where an order decided after one close stands now: planned, waiting to be saved, or late.
 *  It uses the exchange's own calendar, so holidays and short days are right. It never reports a price. */
export function orderTime(decided, sessions, now) {
  const rows = sessions || [], at = rows.findIndex(r => r.date > decided), row = rows[at];
  if (!decided || !row || rows[0].date > decided) return {phase: "unknown", decided, own: "the next open", short: "at the next open"};
  const today = nyDay(now), isToday = row.date === today, open = newYork(row.date, row.open), when = weekday(row.date), early = row.close < "16:00";
  const phase = now < open ? "planned" : now < newYork(row.date, EXPECTED_BY) ? "due" : "late";
  return {phase, decided, date: row.date, today: isToday, early, opens: hour(row.open), closes: hour(row.close), when: isToday ? "today" : when,
    own: isToday ? "today's open" : `the open on ${when}`, short: isToday ? "at today's open" : `at the open on ${when}`};
}
/** The plain words for that moment. "Planned" and "today's trades" are different things, so they never share a sentence. */
export function orderStory(t) {
  const early = t.early ? t.phase === "planned" ? ` Trading ends early that day, at ${t.closes}.` : ` Trading ends early, at ${t.closes}, but the record still waits for the official prices.` : "";
  if (t.phase === "unknown") return {title: "Planned for the next open", state: "Not traded yet", note: "They will use the opening price of the next trading day."};
  if (t.phase === "planned") return {title: `Planned for ${t.own}`, state: "Not traded yet", note: `They will use the opening price at ${t.opens}.${early}`};
  const title = t.today ? "Today's trades" : `Trades for ${t.when}`;
  if (t.phase === "late") return {title, state: "Record is late", note: `They were due at ${t.own}, and that is still the price they will use. The day's record is not saved yet. MiDAS keeps trying on its own.`};
  return {title, state: "Price not saved yet", note: `The market opened at ${t.opens}, so these are no longer plans. They use that opening price. The exact price and amount are saved after 4:30 PM ET, and then they move to the latest trades.${early}`};
}
/** Changes only when a sentence about time would change, so a page can watch it without redrawing. */
export const marketMoment = (sessions, now) => `${nyDay(now)}:${(sessions || []).filter(r => newYork(r.date, r.open) <= now).length}:${(sessions || []).filter(r => newYork(r.date, EXPECTED_BY) <= now).length}`;
/** The day a fund's values belong to, and if a newer day is under way but not saved yet. */
export function valuesFrom(last, sessions, now) {
  const next = orderTime(last, sessions, now);
  return {day: last, waiting: ["due", "late"].includes(next.phase) ? next : null};
}

export const tone = v => !finite(v) || Math.abs(v) < 5e-7 ? "" : v > 0 ? "up" : "down";

/** Allow-list for the server proxy. Anything else is refused before a request is made. */
export function enginePath(parts) {
  if (!Array.isArray(parts)) return null;
  const [kind, id] = parts;
  if (parts.length === 1 && ["overview", "laboratory", "relationships", "signals", "balance", "quant"].includes(kind)) return `/v1/v5/${kind}`;
  if (parts.length !== 2) return null;
  if (kind === "market" && /^[A-Z]{1,5}(-[A-Z])?$/.test(id)) return `/v1/v5/market/${id}`;
  if (kind === "quant" && QUANT_ETFS.includes(id)) return `/v1/v5/quant/${id}`;
  if (kind === "thesis") {
    let key;
    try { key = decodeURIComponent(id); } catch { return null; }
    if (/^[A-Za-z0-9:._-]{1,120}$/.test(key) && !/^\.+$/.test(key)) return `/v1/v5/thesis/${encodeURIComponent(key)}`;
  }
  return null;
}

export const PAGES = ["home", "alt", "etfs", "quant", "lab"];
// Saved links from the earlier v5 pages still open the right place.
const MOVED = {learn: id => ["lab", !id ? null : id === "found" ? "patterns" : "lessons/" + id], today: () => ["home"], ideas: id => ["alt", id], markets: id => ["etfs", id], funds: () => ["lab", "experiments"], system: () => ["lab", "system"],
  evidence: id => ["lab", {learning: "decisions", trials: "attempts"}[id] || "rules"]};
export function parseRoute(hash) {
  let [page, ...rest] = String(hash || "").replace(/^#\/?/, "").split("/"), id = null;
  try { id = rest.length ? decodeURIComponent(rest.join("/")) : null; } catch { id = null; }
  if (Object.hasOwn(MOVED, page)) [page, id] = MOVED[page](id);
  return PAGES.includes(page) ? {page, id: id || null} : {page: "home", id: null};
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

// ---------- the funds, told simply ----------

/** The two main funds as they stand. Once a fund has moved to a new strategy, its unbroken record replaces
 *  the old one, and the old rules stay available as a control. */
export function mainFunds(legacy, v5) {
  const f = legacy?.experimental_funds, moved = v5?.funds || {}, spy = [moved.alternative?.spy, moved.quant?.spy].filter(Boolean).sort((a, b) => a.last_session < b.last_session ? 1 : -1)[0];
  if (!moved.alternative && !moved.quant) return legacy;
  return {...legacy, experimental_funds: {...f, alternative: moved.alternative || f?.alternative, quant: moved.quant || f?.quant, controls: {alternative: f?.alternative, quant: f?.quant},
    benchmarks: {...f?.benchmarks, "alternative-benchmark-v1": spy}}};
}
/** What a recorded trade did to the position. Old records traded whole positions only. */
export const tradeVerb = t => t.side === "buy" ? t.weight_before > .0005 ? "Added" : "Bought" : t.weight_after > .0005 ? "Trimmed" : "Sold";

/** Closes that passed while MiDAS was away: which days, where the values came from, and that nothing was decided. */
export function missedNote(fund) {
  const days = [...new Set([...(fund?.gaps || []).flatMap(g => g.sessions || []), ...(fund?.valued?.sessions || [])])].sort();
  if (!days.length) return null;
  const names = days.map(d => day(d)), list = names.length === 1 ? names[0] : names.length <= 6 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : `${names.length} days between ${names[0]} and ${names.at(-1)}`;
  return `MiDAS was away at the close on ${list}. What the fund owned, and any trade it had already decided, carried on at official prices. It decided nothing new ${days.length === 1 ? "that day" : "on those days"}, and nothing was added afterwards.`;
}

/** The funds and SPY from their first shared complete close, each set to $10,000 there. Gaps stay gaps. */
export function fundRace(legacy, v5) {
  const f = legacy?.experimental_funds;
  const lines = [["alt", f?.alternative], ["etf", f?.quant], ["spy", f?.benchmarks?.["alternative-benchmark-v1"]]].map(([key, l]) => ({key, ...legacyCurve(l)}));
  const r = rebase(lines);
  if (!r.base || lines.some(l => l.dates.length < 2)) return null;
  const values = Object.fromEntries(r.series.map(s => [s.key, s.values.map(v => finite(v) ? v * 100 : null)]));
  const last = k => values[k].findLast(finite), gain = k => last(k) - 10000, out = {dates: r.dates, base: r.base, values, last: {alt: last("alt"), etf: last("etf"), spy: last("spy")}, funds: gain("alt") + gain("etf"), spy: 2 * gain("spy")};
  const q = v5?.funds?.adaptive;
  if (!q) return out;
  // The newest fund opened later, so its line starts at its own first close. The past is never drawn for it.
  const own = legacyCurve(q), at = new Map(own.dates.map((d, i) => [d, own.values[i]])), dates = [...new Set([...r.dates, ...own.dates.filter(d => d >= r.base)])].sort(), where = new Map(r.dates.map((d, i) => [d, i]));
  const moved = Object.fromEntries(Object.entries(values).map(([k, v]) => [k, dates.map(d => where.has(d) ? v[where.get(d)] : null)]));
  return {...out, dates, values: {...moved, quant: dates.map(d => at.get(d) ?? null)}, last: {...out.last, quant: q.equity}, since: q.since, funds: out.funds + q.equity - q.capital, spy: out.spy + q.spy.equity - q.spy.capital, count: 3};
}
/** One fund against the same money in SPY, both in dollars from the fund's own start. */
export function soloRace(key, ledger, benchmark) {
  const r = rebase([[key, ledger], ["spy", benchmark]].map(([key, l]) => ({key, ...legacyCurve(l)})));
  if (!r.base || r.dates.length < 2) return null;
  const values = Object.fromEntries(r.series.map(s => [s.key, s.values.map(v => finite(v) ? v * 100 : null)])), last = k => values[k].findLast(finite);
  return {dates: r.dates, base: r.base, values, last: {[key]: last(key), spy: last("spy")}};
}

const RULES = {trend: "trend", reversion: "buy the dip", breakout: "breakout", momentum: "momentum", volatility: "steady breakout"};
export const ruleName = k => RULES[k] || "stay in cash";
/** Why the ETF fund traded, from the stored evidence. Says so when the record is too old to explain itself. */
export function etfReason(reason) {
  const m = reason?.math_evidence;
  if (!m) {
    const t = reason?.title || "", cut = /^Base weight (\d+%), cut to (\d+%)/.exec(t), set = /^Risk-balanced weight (\d+%)/.exec(t);
    return cut ? `Its share went from ${cut[1]} to ${cut[2]}, because a timing rule it trusts says step aside.` : set ? `Its share is set at ${set[1]} by how much its price swings.` : t || "The old record did not store a reason.";
  }
  const n = m.match_count;
  if (/^Too few/.test(m.reason || "")) return `Only ${n} past markets looked like this one, too few to judge.`;
  if (/^No positive/.test(m.reason || "")) return `After ${n} similar past markets, no simple rule made money. So it stays in cash.`;
  if (/^Chosen rule/.test(m.reason || "")) return `After ${n} similar past markets, the ${ruleName(m.selected_rule)} rule did best, and it says stay out.`;
  return `After ${n} similar past markets, the ${ruleName(m.selected_rule)} rule did best, and it says buy.`;
}

const between = (curve, a, b) => {
  const at = d => { const i = curve.dates.findLastIndex(x => x <= d); return i < 0 ? null : curve.values[i]; };
  const x = at(a), y = at(b);
  return finite(x) && finite(y) ? y / x - 1 : null;
};
/** What each fund owns now, with the result of the same money in SPY where both are recorded. */
export function owned(ledger, benchmark) {
  const spy = legacyCurve(benchmark);
  return Object.entries(ledger?.positions || {}).map(([symbol, p]) => {
    const mark = finite(p.mark) ? p.mark : null, cost = p.qty * p.entry;
    return {symbol, cost, value: mark === null ? null : p.qty * mark, gain: mark === null ? null : mark / p.entry - 1, spy: between(spy, p.entry_session, ledger.last_session),
      since: p.entry_session, weight: p.weight, stale: Boolean(p.mark_stale), reason: p.reason || {}};
  }).sort((a, b) => (b.value || 0) - (a.value || 0));
}

/** Main-fund positions MiDAS keeps a living thesis for, by company and entry day. */
export const watched = v5 => new Map([...(v5?.thesis?.main_closed || []), ...(v5?.thesis?.main || [])].filter(t => t.entry_session).map(t => [`${t.symbol}:${t.entry_session}`, t]));

/** An event title next to its ticker, without saying the ticker twice. */
export function about(symbol, title) {
  let t = String(title || "");
  if (t.startsWith(symbol + " ")) t = t.slice(symbol.length + 1);
  if (t.endsWith(" of " + symbol)) t = t.slice(0, -symbol.length - 4);
  return t.endsWith(" buying " + symbol) ? t.slice(0, -symbol.length - 7) + "a purchase" : t;
}

const threshold = .02;
/** Recorded trades and changes of mind, newest first. Nothing is inferred beyond the stored records. */
export function decisions(legacy, v5, limit = 40) {
  const f = legacy?.experimental_funds, out = [], theses = watched(v5);
  for (const [fund, ledger] of [["alt", f?.alternative], ["etf", f?.quant]]) {
    const cost = {}, spy = legacyCurve(f?.benchmarks?.["alternative-benchmark-v1"]);
    for (const t of ledger?.trades || []) {
      const row = {key: t.fill_id, fund, date: t.session, symbol: t.symbol, verb: tradeVerb(t), price: t.price, dollars: t.notional};
      const story = t.side === "buy" && fund === "alt" ? theses.get(`${t.symbol}:${t.session}`) : null;
      row.ref = fund === "etf" ? {page: "etfs", id: t.symbol} : story ? {page: "alt", id: story.id} : null;
      if (t.side === "buy") { cost[t.symbol] = {paid: t.notional, session: t.session, ref: row.ref}; row.text = fund === "etf" ? etfReason(t.reason) : story?.title ? about(t.symbol, story.title) + "." : (t.reason?.title || "The old record did not store a reason."); }
      else {
        // A partial or carried-over position has its own recorded gain, which a buy-to-sell SPY window would not match.
        const b = cost[t.symbol], kept = finite(t.realized), made = kept ? t.realized : b ? t.notional - b.paid : null, market = b && !kept ? between(spy, b.session, t.session) : null;
        row.ref ||= b?.ref || null; row.made = made;
        const result = finite(made) ? `${made < 0 ? "Lost" : "Made"} ${usd(Math.abs(made), 0)}${finite(market) ? `, ${usd(Math.abs(made - b.paid * market), 0)} ${made >= b.paid * market ? "more" : "less"} than SPY` : ""}. ` : "";
        row.text = result + (fund === "etf" ? etfReason(t.reason) : t.reason?.title ? t.reason.title.replace(/\.$/, "") + "." : "");
      }
      out.push(row);
    }
  }
  for (const t of v5?.funds?.adaptive?.trades || []) {
    const verb = tradeVerb(t), made = t.side === "sell" && finite(t.realized) ? t.realized : null;
    out.push({key: t.fill_id, fund: "quant", date: t.session, symbol: t.symbol, verb, price: t.price, dollars: t.notional, made, ref: {page: "quant", id: t.symbol + (t.reason?.strategy ? "/" + t.reason.strategy : "")},
      text: (made === null ? "" : `${made < 0 ? "Lost" : "Made"} ${usd(Math.abs(made), 0)}. `) + (t.reason?.title || "").replace(/\.?$/, ".")});
  }
  for (const h of watched(v5).values()) {
    let before = h.probability;
    for (const u of h.updates || []) {
      const move = u.probability - before; before = u.probability;
      if (Math.abs(move) < threshold && !u.new?.length) continue;
      const news = (u.new || []).map(n => n.text).join(" ");
      out.push({key: h.id + u.session, fund: "alt", date: u.session, symbol: h.symbol, verb: move >= threshold ? "Stronger" : move <= -threshold ? "Weaker" : "News", text: news ? `${news} ${Math.abs(move) < threshold ? "It did not change the estimate." : ""}`.trim() : "Outcomes elsewhere changed what this kind of evidence is worth.", ref: {page: "alt", id: h.id}, before: u.probability - move, after: u.probability});
    }
  }
  return out.sort((a, b) => a.date < b.date ? 1 : a.date > b.date ? -1 : 0).slice(0, limit);
}

export const TIERS = {supported: {label: "Supported", plain: "Held up across enough past cases to count."}, possible: {label: "Possible", plain: "Leaning one way, not proven."},
  no_effect: {label: "No effect found", plain: "Tested, and nothing useful was there."}, unproven: {label: "Unproven", plain: "Too few cases to say."}};
export const GROUPS = {facts: {label: "Facts", plain: "Recorded in a filing or a price. Not an opinion."}, supported: {label: "Supported", plain: "Patterns that held up across enough past cases."},
  possible: {label: "Possible", plain: "Reasonable, but not proven."}, against: {label: "Against", plain: "What argues the other way."}, unproven: {label: "Unknown", plain: "What MiDAS cannot say yet. It counts for nothing."}};

const KINDS = {insider: "insider purchases", contract: "federal funding", congress: "lawmakers' purchases", owner: "new large owners", report: "company reports"};
/** Two kinds of single sign share a label, so say which kind of event each one belongs to. */
export const patternName = r => { const kind = /^signal:([a-z]+):(priced_in|delay)$/.exec(r.key)?.[1]; return KINDS[kind] ? `${r.label}, for ${KINDS[kind]}` : r.label; };

/** Where a market sits: long-run trend against how unusual its swings are. Both come from recorded values. */
export function marketPlace(asset) {
  const p = asset?.regime_probabilities;
  if (!p) return null;
  return {up: p.calm_up + p.turbulent_up, rough: p.turbulent_up + p.turbulent_down};
}

/** Recorded daily checks of one experimental strategy at bar i, in words. */
export function checksAt(kind, m, i) {
  const c = m.close, x = m.indicators || {}, f = v => finite(v) ? v.toFixed(v < 100 ? 2 : 0) : "not known yet", now = c[i];
  // A comparison with a value that is not known yet is unknown. JavaScript would call 5 > null true.
  const row = (a, b, yes, no, detail, same = false) => finite(a) && finite(b) ? {passed: a > b || same && a === b, title: a > b || same && a === b ? yes : no, detail} : {passed: null, title: "Too early to check", detail: "It needs more price history."};
  if (kind === "trend_filter") return [row(now, x.sma_slow?.[i], "Price is above its 200-day average", "Price is below its 200-day average", `${f(now)} against ${f(x.sma_slow?.[i])}. Worth half a position.`),
    row(x.sma_fast?.[i], x.sma_slow?.[i], "The 50-day average is above it too", "The 50-day average is below it", `${f(x.sma_fast?.[i])} against ${f(x.sma_slow?.[i])}. The other half.`)];
  if (kind === "breakout") return [row(now, x.channel_high?.[i], "A new 55-day high", "Not a new 55-day high", `${f(now)} against ${f(x.channel_high?.[i])}. This is the signal to buy.`),
    row(now, x.channel_low?.[i], "Still above its 20-day low", "Fell below its 20-day low", `${f(now)} against ${f(x.channel_low?.[i])}. Below it means sell.`, true)];
  if (kind === "momentum") return [[21, "1 month"], [63, "3 months"], [126, "6 months"], [252, "1 year"]].map(([n, w]) => i >= n ? row(now, c[i - n], `Higher than ${w} ago`, `Lower than ${w} ago`, `${pct(now / c[i - n] - 1, 1)}. Worth a quarter position.`) : {passed: null, title: `${w} ago is before this chart`, detail: ""});
  if (kind === "pullback") return [row(now, x.sma_slow?.[i], "The long-run trend is up", "The long-run trend is down", "It only buys dips in rising markets."),
    row(-1, x.pullback_z?.[i], "An unusually bad five days", "The last five days were not unusually bad", `${finite(x.pullback_z?.[i]) ? Math.abs(x.pullback_z?.[i]).toFixed(1) : "Unknown"} times its normal move${finite(x.pullback_z?.[i]) ? x.pullback_z?.[i] < 0 ? " down" : " up" : ""}. It needs 1.0 down.`)];
  return [];
}

// ---------- Adaptive Quant ----------
export const REGIME_KEYS = ["up-calm", "up-wild", "mixed-calm", "mixed-wild", "down-calm", "down-wild"];
export const STAGES = {trade: {label: "In a trade", plain: "The fund owns this setup now."}, setup: {label: "New setup", plain: "Every condition was met at the last close."}, followed: {label: "Watched, not bought", plain: "The setup started. The fund passed, and MiDAS follows it to see if that was right."},
  close: {label: "Getting close", plain: "Within about a day's normal move of starting."}, under_way: {label: "Already moving", plain: "The conditions hold, but the move started earlier. This strategy only buys at the start."}, quiet: {label: "Nothing yet", plain: "The conditions are not met."}};
export const REFUSED = {evidence: "Its past results do not cover trading costs", held: "The fund already owned this ETF", full: "The fund already held six positions", loss_limit: "The fund was at its loss limit", room: "There was no room left under the fund's limits"};
/** One plain sentence about what the fund is doing with an ETF. */
export function stance(asset, fund, time) {
  const next = fund.pending[asset.symbol], own = fund.open[asset.symbol], best = asset.strategies[0], name = k => fund.strategies[k].label.toLowerCase();
  if (next) return next.side === "buy" ? `Buying ${time?.short || "at the next open"}, on ${name(next.reason.strategy)}` : `Selling ${time?.short || "at the next open"}`;
  if (own) return `Holding, on ${name(own.strategy)}`;
  if (best.stage === "setup") return `New ${name(best.strategy)} setup, not bought`;
  const close = asset.strategies.find(s => s.stage === "close");
  if (close) return `Waiting. ${fund.strategies[close.strategy].label} is getting close`;
  const seen = asset.strategies.filter(s => s.stage === "followed").length;
  return seen ? `Passed on ${plural(seen, "setup")}, still watching` : "No setup. Waiting";
}
/** A distance between two moments, in words. Seven measures, each in units of its usual spread. */
export const closeness = d => d < .35 ? "Very close" : d < .6 ? "Close" : d < .9 ? "Loose" : "Weak";
export const amount = (v, kind) => !finite(v) ? "not known" : kind === "percent" ? pct(v, 1) : kind === "rank" ? `number ${num(v, 0)} of 10` : kind === "index" ? num(v, 0) : usd(v);
