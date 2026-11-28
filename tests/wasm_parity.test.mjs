// The browser graph is the CLI graph: load each country seed into Relate WASM
// with web/src/load.js and compare node counts and headline numbers with
// docs/numbers.json (computed by the Python loader + Relate embedded).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL, fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const pkg = join(root, "web", "node_modules", "@relate", "relate-wasm");
const relate = await import(pathToFileURL(join(pkg, "relate.js")).href);
const { loadSeed, createIndexes } = await import(pathToFileURL(join(root, "web", "src", "load.js")).href);
relate.initSync({ module: readFileSync(join(pkg, "relate_bg.wasm")) });
const numbers = JSON.parse(readFileSync(join(root, "docs", "numbers.json"), "utf8"));
const query = (name) => readFileSync(join(root, "queries", `${name}.cypher`), "utf8");

const db = new relate.RelateDb();
const exec = (q, p = {}) => {
  const r = JSON.parse(db.execute(q, JSON.stringify(p)));
  if (r.error) throw new Error(JSON.stringify(r.error));
  return r.rows;
};
for (const c of ["it", "us"]) loadSeed(exec, JSON.parse(readFileSync(join(root, "web", "public", `seed-${c}.json`), "utf8")));
createIndexes(exec);

test("same node counts as the CLI store", () => {
  const got = Object.fromEntries(exec("MATCH (n) RETURN labels(n)[0] AS l, count(*) AS n").map((r) => [r.l, r.n]));
  assert.deepEqual(got, numbers.nodes);
});

for (const c of ["IT", "US"]) {
  test(`${c}: same headline as the CLI store`, () => {
    const [h] = exec(query("headline"), { country: c });
    const want = { ...numbers[c].headline };
    delete want.flagSiPct;
    assert.deepEqual(h, want);
  });
  test(`${c}: same holder gradient as the CLI store`, () => {
    const [y0, y1] = numbers[c].holderGradient.years;
    for (const r of exec(query("holder-gradient"), { country: c, from: y0, to: y1 })) {
      assert.equal(r.withBlackout, numbers[c].holderGradient[r.bucket].withBlackout, r.bucket);
      assert.equal(r.groupYears, numbers[c].holderGradient[r.bucket].groupYears, r.bucket);
    }
  });
}
