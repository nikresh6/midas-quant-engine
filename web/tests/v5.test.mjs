import test from "node:test";
import assert from "node:assert/strict";
import {QUANT_ETFS, about, bp, checksAt, clock, closeness, decisions, edgeCurve, enginePath, etfReason, fundRace, legacyCurve, mainFunds, marketMoment, marketPlace, newYork, orderStory, orderTime, owned, parseRoute, patternName, pct, rebase, routeHash, share, soloRace, stance, usd, valuesFrom, visibleMarkers} from "../lib/v5.mjs";

test("proxy only forwards known resources", () => {
  assert.equal(enginePath(["overview"]), "/v1/v5/overview");
  assert.equal(enginePath(["relationships"]), "/v1/v5/relationships");
  assert.equal(enginePath(["market", "BRK-B"]), "/v1/v5/market/BRK-B");
  assert.equal(enginePath(["thesis", "form4%3Aabc"]), "/v1/v5/thesis/form4%3Aabc");
  for (const one of ["signals", "balance", "quant"]) assert.equal(enginePath([one]), `/v1/v5/${one}`);
  for (const s of QUANT_ETFS) assert.equal(enginePath(["quant", s]), `/v1/v5/quant/${s}`);
  for (const bad of [["quant", "TSLA"], ["quant", "spy"], ["quant", "../jobs"], ["signals", "x"], undefined, [], ["jobs"], ["market", "spy"], ["market", "..%2Fx"], ["thesis", "..%2F..%2Fjobs"], ["thesis", ".."], ["thesis", "%E0%A4%A"], ["overview", "x"], ["market", "SPY", "x"]])
    assert.equal(enginePath(bad), null);
});
test("routes round trip and fall back safely", () => {
  assert.deepEqual(parseRoute(routeHash("alt", "a:b/c")), {page: "alt", id: "a:b/c"});
  for (const bad of ["", "#/nope", "#/constructor", "#/__proto__"]) assert.deepEqual(parseRoute(bad), {page: "home", id: null});
  assert.deepEqual(parseRoute("#/alt/%E0%A4%A"), {page: "alt", id: null});
});
test("links saved before the redesign still open the right place", () => {
  const to = h => { const r = parseRoute(h); return [r.page, r.id]; };
  assert.deepEqual(to("#/today"), ["home", null]); assert.deepEqual(to("#/ideas/x"), ["alt", "x"]); assert.deepEqual(to("#/markets/GLD"), ["etfs", "GLD"]);
  assert.deepEqual(to("#/evidence/learning"), ["lab", "decisions"]); assert.deepEqual(to("#/evidence"), ["lab", "rules"]); assert.deepEqual(to("#/system"), ["lab", "system"]);
  assert.deepEqual(to("#/learn"), ["lab", null]); assert.deepEqual(to("#/learn/found"), ["lab", "patterns"]); assert.deepEqual(to("#/learn/luck"), ["lab", "lessons/luck"]);
});
test("missing values are said to be missing, never zero", () => {
  for (const f of [usd, pct, share]) { assert.equal(f(null), "Not recorded"); assert.equal(f(NaN), "Not recorded"); }
  assert.equal(pct(-.0123), "−1.23%"); assert.equal(share(-1e-9), "0%");
  assert.equal(clock(960), "4:00 pm"); assert.equal(clock(720), "12:00 pm"); assert.equal(clock(620), "10:20 am");
});
test("rebasing uses one shared start and keeps gaps", () => {
  const r = rebase([{key: "a", dates: ["2026-01-01", "2026-01-02", "2026-01-05"], values: [50, 100, 110]}, {key: "b", dates: ["2026-01-02", "2026-01-05"], values: [200, null]}]);
  assert.equal(r.base, "2026-01-02");
  assert.deepEqual(r.series[0].values.map(Math.round), [100, 110]); assert.deepEqual(r.series[1].values, [100, null]);
  assert.deepEqual(rebase([]), {dates: [], series: []});
});
test("incomplete valuations are gaps", () => {
  assert.deepEqual(legacyCurve({history: [{session: "2026-01-01", equity: 1, complete: true}, {session: "2026-01-02", equity: 2, complete: false}]}).values, [1, null]);
});
test("edge curve peaks at the estimate and includes the cost line", () => {
  const c = edgeCurve(80, 60, 20), top = c.reduce((a, b) => b.y > a.y ? b : a);
  assert.ok(Math.abs(top.x - 80) < 6 && c[0].x < 20 && c.at(-1).x > 80); assert.deepEqual(edgeCurve(1, 0, 1), []);
});
test("markers outside the chart are dropped, not moved", () => {
  const m = [{session: "2026-01-02", portfolio: "a"}, {session: "2025-01-02", portfolio: "a"}, {session: "2026-01-02", portfolio: "b"}];
  assert.equal(visibleMarkers(m, ["2026-01-02"], ["a"]).length, 1);
});
const curve = (...values) => ({history: values.map((v, i) => ({session: `2026-01-0${i + 1}`, equity: v, complete: v !== null}))});
const funds = (alt = {}, etf = {}) => ({experimental_funds: {alternative: {...curve(10000, 10100, null, 10200), ...alt}, quant: {...curve(10000, 9900, 9950, 9900), ...etf}, benchmarks: {"alternative-benchmark-v1": curve(10000, 10000, 10500, 11000)}}});

test("the race compares both funds with the same money in SPY and keeps gaps", () => {
  const r = fundRace(funds());
  assert.equal(r.base, "2026-01-01"); assert.equal(r.values.alt[2], null);
  assert.equal(Math.round(r.funds), 100); assert.equal(Math.round(r.spy), 2000);
  assert.equal(fundRace(null), null); assert.equal(fundRace({}), null);
});
test("a holding without a price has no value and no gain", () => {
  const position = {qty: 2, entry: 100, entry_session: "2026-01-02", reason: {}}, ledger = {last_session: "2026-01-04", positions: {A: {...position, mark: 110}, B: position}};
  const [a, b] = owned(ledger, curve(10000, 10000, 10500, 11000));
  assert.equal(a.value, 220); assert.ok(Math.abs(a.gain - .1) < 1e-9 && Math.abs(a.spy - .1) < 1e-9);
  assert.equal(b.value, null); assert.equal(b.gain, null);
});
test("ETF reasons repeat the stored evidence and admit when there is none", () => {
  const why = reason => etfReason({title: "raw", math_evidence: {match_count: 12, selected_rule: "reversion", reason}});
  assert.match(why("Chosen rule is not active"), /buy the dip rule did best, and it says stay out/);
  assert.match(why("No positive rule"), /no simple rule made money/); assert.match(why("Too few"), /too few to judge/);
  assert.equal(etfReason({title: "Old title"}), "Old title"); assert.match(etfReason(null), /did not store a reason/);
});
test("a sale is judged against SPY over the same days", () => {
  const trade = (side, session, notional) => ({fill_id: side, side, session, symbol: "A", price: 1, notional, reason: {title: "Why"}});
  const [sold, bought] = decisions(funds({trades: [trade("buy", "2026-01-02", 500), trade("sell", "2026-01-04", 520)]}), null);
  assert.equal(sold.verb, "Sold"); assert.match(sold.text, /Made \$20, \$30 less than SPY/); assert.equal(bought.text, "Why");
  assert.deepEqual(decisions(null, null), []);
});
test("news that did not move the estimate says so", () => {
  const v5 = {thesis: {main: [{id: "t", symbol: "A", entry_session: "2026-01-02", probability: .7, updates: [{session: "2026-01-03", probability: .7, new: [{text: "A report."}]}, {session: "2026-01-04", probability: .6}]}]}};
  const [weaker, news] = decisions(funds(), v5);
  assert.equal(weaker.verb, "Weaker"); assert.equal(news.verb, "News"); assert.match(news.text, /did not change the estimate/);
});
test("titles do not repeat the ticker, and rounding to zero has no sign", () => {
  assert.equal(about("PLTR", "PLTR received $1 million"), "received $1 million"); assert.equal(about("PLTR", "Insider bought $2 million of PLTR"), "Insider bought $2 million");
  assert.equal(bp(-.2), "0 bp"); assert.equal(bp(.6), "+1 bp"); assert.equal(bp(null), "Not recorded");
  assert.equal(patternName({key: "signal:insider:delay", label: "Slow disclosure"}), "Slow disclosure, for insider purchases");
  assert.equal(patternName({key: "pair:congress+contract", label: "Both"}), "Both");
});
test("market checks never pass or fail on a value that is not known", () => {
  assert.equal(marketPlace({}), null);
  assert.deepEqual(marketPlace({regime_probabilities: {calm_up: .5, turbulent_up: .25, calm_down: .25, turbulent_down: 0}}), {up: .75, rough: .25});
  const early = checksAt("momentum", {close: [1, 2, 3], indicators: {}}, 2);
  assert.ok(early.length === 4 && early.every(c => c.passed === null)); const slow = checksAt("trend_filter", {close: [5], indicators: {sma_slow: [null], sma_fast: [null]}}, 0);
  assert.ok(slow.every(c => c.passed === null)); assert.deepEqual(checksAt("nothing", {close: [1]}, 0), []);
});

test("a moved fund shows its new record, keeps the old one as a control, and changes nothing before the move", () => {
  const old = funds(), spy = {...curve(10000, 10000, 10500, 11000), last_session: "2026-01-04"}, moved = {...curve(10000, 10100, null, 10300), spy};
  assert.equal(mainFunds(old, {funds: {alternative: null, quant: null}}), old); assert.equal(mainFunds(null, null), null);
  const x = mainFunds(old, {funds: {alternative: moved, quant: null}});
  assert.equal(x.experimental_funds.alternative, moved); assert.equal(x.experimental_funds.quant, old.experimental_funds.quant); assert.equal(x.experimental_funds.controls.alternative, old.experimental_funds.alternative);
  assert.equal(Math.round(fundRace(x).last.alt), 10300);
  assert.equal(mainFunds(null, {funds: {alternative: moved, quant: moved}}).experimental_funds.benchmarks["alternative-benchmark-v1"], spy, "the funds still show if the old record cannot be read");
});
test("partial trades say what they did and use their own recorded gain", () => {
  const t = (id, side, before, after, extra) => ({fill_id: id, symbol: "SPY", side, session: `2026-01-0${id}`, notional: 100, price: 1, weight_before: before, weight_after: after, reason: {title: "Why."}, ...extra});
  const rows = decisions(funds({}, {trades: [t(1, "buy", 0, .1), t(2, "buy", .1, .2), t(3, "sell", .2, .1, {realized: -4}), t(4, "sell", .1, 0, {realized: 7})]}), null).reverse();
  assert.deepEqual(rows.map(r => r.verb), ["Bought", "Added", "Trimmed", "Sold"]);
  assert.match(rows[2].text, /^Lost \$4\. Why\.$/); assert.match(rows[3].text, /^Made \$7\./);
});

test("risk-balanced reasons are put in plain words", () => {
  assert.match(etfReason({title: "Base weight 18%, cut to 14% because trusted rules stand aside: breakout"}), /from 18% to 14%/);
  assert.match(etfReason({title: "Risk-balanced weight 21%. No timing rule has earned the right to reduce it here."}), /set at 21%/);
  assert.equal(etfReason({title: "Something else"}), "Something else");
});

test("the new fund's line starts on its own first day and is compared with SPY from that day", () => {
  const adaptive = {capital: 10000, equity: 9900, since: "2026-01-03", history: [{session: "2026-01-03", equity: 10000, complete: true}, {session: "2026-01-04", equity: 9900, complete: true}], spy: {capital: 10000, equity: 10200}};
  const before = fundRace(funds()), r = fundRace(funds(), {funds: {adaptive}});
  assert.equal(before.values.quant, undefined);
  assert.deepEqual(r.values.quant.slice(0, 2), [null, null], "no value is drawn before it opened"); assert.equal(r.values.quant.at(-1), 9900);
  assert.equal(r.count, 3); assert.equal(Math.round(r.funds), Math.round(before.funds) - 100); assert.equal(Math.round(r.spy), Math.round(before.spy) + 200);
  const solo = soloRace("quant", adaptive, {history: [{session: "2026-01-03", equity: 10000, complete: true}, {session: "2026-01-04", equity: 10200, complete: true}]});
  assert.equal(solo.base, "2026-01-03"); assert.deepEqual(solo.last, {quant: 9900, spy: 10200}); assert.equal(soloRace("quant", {history: []}, null), null);
});
test("the state of each market is said in words that match the record", () => {
  const fund = {pending: {}, open: {}, strategies: {trend: {label: "Trend following"}, pullback: {label: "Buy the dip"}}}, asset = (...stages) => ({symbol: "SPY", strategies: stages.map((stage, i) => ({stage, strategy: i ? "trend" : "pullback"}))});
  assert.equal(stance(asset("quiet", "quiet"), fund), "No setup. Waiting"); assert.match(stance(asset("quiet", "close"), fund), /Trend following is getting close/);
  assert.match(stance(asset("followed", "followed"), fund), /Passed on 2 setups/); assert.match(stance(asset("setup"), fund), /setup, not bought/);
  assert.equal(stance(asset("quiet"), {...fund, open: {SPY: {strategy: "trend"}}}), "Holding, on trend following");
  assert.equal(stance(asset("quiet"), {...fund, pending: {SPY: {side: "buy", reason: {strategy: "trend"}}}}), "Buying at the next open, on trend following");
  assert.deepEqual([.2, .5, .8, 1.4].map(closeness), ["Very close", "Close", "Loose", "Weak"]);
});

const EXCHANGE = [["2026-12-23", "16:00"], ["2026-12-24", "13:00"], ["2026-12-28", "16:00"], ["2026-12-29", "16:00"], ["2026-12-30", "16:00"], ["2026-12-31", "16:00"], ["2027-01-04", "16:00"]].map(([date, close]) => ({date, open: "09:30", close}));
const at = s => Date.parse(s);
test("an order moves from planned to waiting for its price, and is never called future after its open", () => {
  // Dec 24 2026 opens at 9:30 AM ET, which is 14:30 UTC, and trading ends early at 1:00 PM.
  const before = orderTime("2026-12-23", EXCHANGE, at("2026-12-24T14:29:59Z")), open = orderTime("2026-12-23", EXCHANGE, at("2026-12-24T14:30:00Z")), midday = orderTime("2026-12-23", EXCHANGE, at("2026-12-24T17:43:00Z")), shut = orderTime("2026-12-23", EXCHANGE, at("2026-12-24T20:00:00Z"));
  assert.deepEqual([before, open, midday, shut].map(t => t.phase), ["planned", "due", "due", "due"]);
  assert.equal(before.own, "today's open"); assert.match(orderStory(before).title, /^Planned for today's open$/); assert.match(orderStory(before).note, /ends early that day, at 1:00 PM ET/);
  const story = orderStory(midday);
  assert.equal(story.title, "Today's trades"); assert.match(story.note, /no longer plans/); assert.match(story.note, /ends early, at 1:00 PM ET/);
  assert.doesNotMatch(`${story.title} ${story.state} ${story.note} ${midday.short}`, /next open/);
  const late = orderTime("2026-12-23", EXCHANGE, at("2026-12-24T23:30:00Z")); assert.equal(late.phase, "late"); assert.match(orderStory(late).note, /still the price they will use/);
  assert.equal(orderTime("2026-12-23", EXCHANGE, at("2026-12-26T17:00:00Z")).short, "at the open on Thu, Dec 24");
});
test("holidays and weekends are skipped, and the year end too", () => {
  const eve = orderTime("2026-12-24", EXCHANGE, at("2026-12-24T22:00:00Z")), day = orderTime("2026-12-24", EXCHANGE, at("2026-12-25T17:00:00Z"));
  for (const t of [eve, day]) assert.deepEqual([t.phase, t.date, t.short, t.early], ["planned", "2026-12-28", "at the open on Mon, Dec 28", false]);
  assert.equal(orderTime("2026-12-31", EXCHANGE, at("2027-01-02T17:00:00Z")).short, "at the open on Mon, Jan 4");
  const asset = {symbol: "SPY", strategies: [{strategy: "trend", stage: "quiet"}]}, fund = {strategies: {trend: {label: "Trend following"}}, open: {}, pending: {SPY: {side: "buy", reason: {strategy: "trend"}}}};
  assert.equal(stance(asset, fund, orderTime("2026-12-23", EXCHANGE, at("2026-12-24T17:43:00Z"))), "Buying at today's open, on trend following");
});
test("without a calendar nothing is claimed about the date", () => {
  for (const rows of [undefined, [], EXCHANGE.slice(2)]) { const t = orderTime("2026-12-23", rows, at("2026-12-24T17:43:00Z")); assert.equal(t.phase, "unknown"); assert.equal(t.short, "at the next open"); assert.equal(orderStory(t).title, "Planned for the next open"); }
  assert.equal(orderTime(undefined, EXCHANGE, 0).phase, "unknown"); assert.equal(orderTime("2027-01-04", EXCHANGE, at("2027-01-05T17:00:00Z")).phase, "unknown");
});
test("values say which close they are from, and New York time survives the clock change", () => {
  assert.equal(valuesFrom("2026-12-24", EXCHANGE, at("2026-12-25T17:00:00Z")).waiting, null); assert.equal(valuesFrom("2026-12-23", EXCHANGE, at("2026-12-24T17:43:00Z")).waiting.today, true);
  assert.equal(new Date(newYork("2026-12-24", "09:30")).toISOString(), "2026-12-24T14:30:00.000Z"); assert.equal(new Date(newYork("2027-03-15", "09:30")).toISOString(), "2027-03-15T13:30:00.000Z"); assert.equal(new Date(newYork("2027-07-01", "18:00")).toISOString(), "2027-07-01T22:00:00.000Z");
  const m = t => marketMoment(EXCHANGE, at(t)); assert.equal(m("2026-12-24T15:00:00Z"), m("2026-12-24T20:00:00Z")); assert.notEqual(m("2026-12-24T14:29:00Z"), m("2026-12-24T14:31:00Z")); assert.notEqual(m("2026-12-24T22:59:00Z"), m("2026-12-24T23:01:00Z"));
});

test("missed closes are named once, with where the values came from", async () => {
  const {missedNote} = await import("../lib/v5.mjs");
  assert.equal(missedNote({gaps: []}), null);
  assert.equal(missedNote(undefined), null);
  const some = missedNote({gaps: [{sessions: ["2026-12-29", "2026-12-30"]}], valued: {sessions: ["2026-12-30", "2026-12-31"]}});
  assert.match(some, /on Dec 29, Dec 30 and Dec 31\. .*official prices\. It decided nothing new on those days, and nothing was added afterwards\.$/);
  assert.match(missedNote({gaps: [{sessions: ["2026-12-29"]}]}), /on Dec 29\. .*that day/);
  assert.match(missedNote({gaps: [{sessions: Array.from({length: 9}, (_, i) => `2026-12-0${i + 1}`)}]}), /on 9 days between Dec 1 and Dec 9\./);
});
