import test from "node:test";
import assert from "node:assert/strict";
import { winners, ranked, date, pct, dataCoverage } from "../lib/research-v3.mjs";
import { spawnSync } from "node:child_process";

test("coverage shows each fund/frequency once and retains daily data beyond recent hourly activity", () => {
  const hourly = {symbol:"SPY", period:"hourly", asof:"2026-11-03T14:00:00Z", bars:1020,
    data_coverage:{first_bar:"2026-04-07",last_bar:"2026-11-03T14:00:00Z",bars:1020},source:"Alpaca IEX"};
  const data = {research:[hourly,hourly,{...hourly,asof:"2026-11-02T20:00:00Z"}],
    strategies:[{symbol:"SPY",evaluations:{daily:{asof:"2026-11-02",data_coverage:{first_bar:"2016-01-04",last_bar:"2026-11-02",bars:2724,feed:"sip"}}}}]};
  const rows = dataCoverage(data);
  assert.equal(rows.length,2);
  assert.deepEqual(rows.map(r=>r.period),["daily","hourly"]);
  assert.equal(rows[0].bars,2724);
  assert.equal(rows[1].asof,hourly.asof);
  assert.deepEqual(dataCoverage(null),[]);
});
test("winners require actual scores and exclude retired strategies", () => {
  const rows = [
    {
      key: "a",
      symbol: "SPY",
      research_quality: { score: 99, status: "Retired" },
    },
    {
      key: "b",
      symbol: "SPY",
      research_quality: { score: 40, status: "Evaluating" },
    },
    { key: "c", symbol: "QQQ" },
  ];
  assert.equal(winners(rows)[0].row.key, "b");
  assert.equal(winners(rows)[1].row, undefined);
  assert.equal(ranked(rows)[0].key, "b");
});
test("missing and nonfinite observations are explicit", () => {
  assert.equal(pct(null), "—");
  assert.equal(pct(NaN), "—");
  assert.equal(date(null), "Unavailable");
  assert.equal(date("invalid"), "Unavailable");
  assert.match(date("2026-11-02T22:00:00+00:00", true), /Nov 2, 2026/);
});
test("Netlify ignores all nonproduction contexts before build", () => {
  for (const context of ["deploy-preview", "branch-deploy", "dev", ""])
    assert.equal(
      spawnSync(process.execPath, ["scripts/ignore-build.cjs"], {
        env: { CONTEXT: context },
      }).status,
      0,
    );
  assert.equal(
    spawnSync(process.execPath, ["scripts/ignore-build.cjs"], {
      env: { CONTEXT: "production" },
    }).status,
    1,
  );
});

test("daily session dates never shift to the prior Central calendar date", () => {
  assert.match(date("2004-11-18T00:00:00-05:00"), /Nov 18, 2004/);
  assert.match(date("2026-11-02T00:00:00-05:00"), /Nov 2, 2026/);
});
