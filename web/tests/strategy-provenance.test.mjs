import test from "node:test";
import assert from "node:assert/strict";
import { provenanceForStrategy, STRATEGY_PROVENANCE } from "../lib/strategy-provenance.mjs";

test("all seven registered seed families explain their signal", () => {
  for (const family of ["trend","reversion","breakout","momentum","volatility","variance_ratio","efficiency_ratio"]) {
    const result=provenanceForStrategy({family,fast:20,slow:90});
    assert.ok(result.mechanism.length>45);
    assert.ok(result.risk.length>15);
    assert.equal(result.source_url,null);
  }
});
test("unknown strategies do not inherit fabricated external sources", () => {
  const result=provenanceForStrategy({family:"unregistered",fast:10,slow:50});
  assert.equal(result.source_type,"unknown");
  assert.equal(result.source_title,"Not documented");
  assert.equal(result.source_url,null);
});
test("variant-specific metadata takes priority over family metadata", () => {
  STRATEGY_PROVENANCE["trend:11:61"]={source_type:"verified paper",source_title:"Test source",source_url:"https://example.org/paper",source_status:"Test only",mechanism:"Test rule",risk:"Test risk"};
  const v=provenanceForStrategy({family:"trend",fast:11,slow:61});
  assert.equal(v.source_title,"Test source");
  assert.equal(v.variant_status,"Variant-specific attribution");
  delete STRATEGY_PROVENANCE["trend:11:61"];
});
test("use verified runtime rules only for the exact requested variant", () => {
  const row={family:"ordinal_lift",fast:12,slow:126,
    provenance:{variant_id:"ordinal_lift:12:126",verified:true,mechanism:"Count matched outcomes",expected_failure_conditions:"Unstable order patterns"}};
  assert.equal(provenanceForStrategy(row).risk,"Unstable order patterns");
  assert.equal(provenanceForStrategy({...row,fast:13}).source_type,"unknown");
});

test("the documented extrema-recency rule is available when runtime metadata is missing", () => {
  const row = {family:"extrema_recency",fast:5,slow:25};
  const result = provenanceForStrategy(row);
  assert.match(result.mechanism, /26 completed closes/);
  assert.match(result.risk, /whipsaws/);
  assert.equal(result.variant_status, "Variant-specific attribution");
  assert.match(result.source_url, /store.traders.com/);
  assert.equal(provenanceForStrategy({...row,fast:8}).source_type, "unknown");
});

test("verified runtime provenance always overrides static extrema fallback", () => {
  const result = provenanceForStrategy({
    family:"extrema_recency", fast:5, slow:25,
    provenance: {variant_id:"extrema_recency:5:25",verified:true,mechanism:"Exact verified new rule",
      expected_failure_conditions:"Exact verified failures",source_url:"https://example.org"}
  });
  assert.equal(result.mechanism, "Exact verified new rule");
  assert.equal(result.variant_status, "Variant-specific registry rules");
});
