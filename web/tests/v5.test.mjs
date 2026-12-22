import test from "node:test";
import assert from "node:assert/strict";
import {brief, clock, edgeCurve, enginePath, legacyCurve, parseRoute, pct, rebase, routeHash, share, usd, visibleMarkers} from "../lib/v5.mjs";

test("proxy only forwards known resources", () => {
  assert.equal(enginePath(["overview"]), "/v1/v5/overview");
  assert.equal(enginePath(["market", "BRK-B"]), "/v1/v5/market/BRK-B");
  assert.equal(enginePath(["thesis", "form4%3Aabc"]), "/v1/v5/thesis/form4%3Aabc");
  for (const bad of [undefined, [], ["jobs"], ["market", "spy"], ["market", "..%2Fx"], ["thesis", "..%2F..%2Fjobs"], ["thesis", ".."], ["thesis", "%E0%A4%A"], ["overview", "x"], ["market", "SPY", "x"]])
    assert.equal(enginePath(bad), null);
});
test("routes round trip and fall back safely", () => {
  assert.deepEqual(parseRoute(routeHash("ideas", "a:b/c")), {page: "ideas", id: "a:b/c"});
  assert.deepEqual(parseRoute("#/nope"), {page: "today", id: null});
  assert.deepEqual(parseRoute("#/ideas/%E0%A4%A"), {page: "ideas", id: null});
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
test("brief states only recorded facts", () => {
  assert.match(brief(null).headline, /not recorded/);
  const assets = [{regime: "calm_up", base_weight: .5, target_weight: .5}, {regime: "turbulent_down", base_weight: .5, target_weight: .2}];
  const b = brief({etf: {decision: {assets}}});
  assert.equal(b.headline, "One of two markets is in an uptrend."); assert.match(b.lines[0], /100% invested to 70%/);
});
