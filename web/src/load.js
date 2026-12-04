// Loads a country seed (web/public/seed-XX.json) into a Relate database.
// Mirrors pipeline/load_relate.py statement for statement; tests compare the
// node counts of both, so the browser graph is the CLI graph.

import routesDoc from "../../queries/routes.json" with { type: "json" };

const BATCH = 2000;

// Route of administration from free text (same rule as pipeline/load_relate.py).
export function routeOf(...texts) {
  const t = " " + texts.map((x) => x || "").join(" ").toUpperCase() + " ";
  for (const [route, keys] of routesDoc.routes) if (keys.some((k) => t.includes(k))) return route;
  return null;
}

function atcLevels(code) {
  const c = (code || "").trim().toUpperCase();
  return [1, 3, 4, 5, 7].filter((n) => c.length >= n).map((n) => c.slice(0, n));
}

function rowsOf(table) {
  const { columns, rows } = table;
  return rows.map((r) => Object.fromEntries(columns.map((c, i) => [c, r[i]])));
}

export function loadSeed(exec, seed, onProgress = () => {}) {
  const c = seed.country;
  const t = Object.fromEntries(Object.entries(seed.tables).map(([k, v]) => [k, rowsOf(v)]));
  const run = (query, rows, label) => {
    for (let i = 0; i < rows.length; i += BATCH) exec(query, { rows: rows.slice(i, i + BATCH), c });
    onProgress(label, rows.length);
  };

  const atc = new Map();
  for (const r of [...t.packs, ...t.groups]) {
    const lv = atcLevels(r.atc);
    lv.forEach((code, i) => atc.set(code, i ? lv[i - 1] : null));
  }
  run("UNWIND $rows AS r MERGE (a:ATC {code: r.code}) SET a.level = r.level",
    [...atc.keys()].map((code) => ({ code, level: atcLevels(code).length })), "atc");
  run("UNWIND $rows AS r MATCH (a:ATC {code: r.code}), (p:ATC {code: r.parent}) MERGE (a)-[:PARENT]->(p)",
    [...atc].filter(([, p]) => p).map(([code, parent]) => ({ code, parent })), "atc parents");
  run(`UNWIND $rows AS r
       MERGE (p:Pack {country: $c, aic: r.aic})
       SET p.name = r.name, p.form = r.form, p.class = r.class, p.substance = r.substance, p.route = r.route
       MERGE (h:Holder {name: r.holder}) MERGE (p)-[:HELD_BY]->(h)`, t.packs.filter((r) => r.holder).map((r) => ({ ...r, route: routeOf(r.form, r.name) })), "packs");
  run("UNWIND $rows AS r MATCH (p:Pack {country: $c, aic: r.aic}), (a:ATC {code: r.atc}) MERGE (p)-[:IN_ATC]->(a)",
    t.packs.filter((r) => r.atc.trim()).map((r) => ({ aic: r.aic, atc: r.atc.trim().toUpperCase() })), "pack atc");
  run(`UNWIND $rows AS r
       MERGE (g:Group {country: $c, code: r.group}) SET g.reference = r.reference, g.substance = r.substance
       MERGE (s:Substance {name: r.substance}) MERGE (g)-[:OF_SUBSTANCE]->(s)`, t.groups, "groups");
  run("UNWIND $rows AS r MATCH (g:Group {country: $c, code: r.group}), (a:ATC {code: r.atc}) MERGE (g)-[:IN_ATC]->(a)",
    t.groups.filter((r) => r.atc.trim()).map((r) => ({ group: r.group, atc: r.atc.trim().toUpperCase() })), "group atc");
  run(`UNWIND $rows AS r
       MATCH (p:Pack {country: $c, aic: r.aic}), (g:Group {country: $c, code: r.group})
       CREATE (p)-[:MEMBER_OF {from: date(r.from), to: date(r.to), source: r.source}]->(g)`, t.memberships, "memberships");
  run(`UNWIND $rows AS r
       MATCH (p:Pack {country: $c, aic: r.aic})
       CREATE (p)-[:HAD_SHORTAGE]->(:Shortage {first: date(r.first_snapshot), last: date(r.last_snapshot),
         snapshots: toInteger(r.snapshots), declaredStart: CASE r.declared_start WHEN '' THEN null ELSE date(r.declared_start) END,
         reason: r.reason, flag: r.equivalent_flag, importAdvice: r.import_advice = '1'})`, t.shortages, "shortages");
  for (const [rel, label, table] of [["HAD_BLACKOUT", "Blackout", "blackouts"], ["HAD_STRICT_BLACKOUT", "StrictBlackout", "blackouts_strict"]]) {
    run(`UNWIND $rows AS r
       MATCH (g:Group {country: $c, code: r.group})
       CREATE (g)-[:${rel}]->(:${label} {first: date(r.first_snapshot), last: date(r.last_snapshot),
         endedBy: CASE r.ended_by WHEN '' THEN null ELSE date(r.ended_by) END, days: toInteger(r.days),
         snapshots: toInteger(r.snapshots), composition: r.composition, members: toInteger(r.members),
         holders: toInteger(r.holders), flagSi: toInteger(r.rows_flag_si), flagNo: toInteger(r.rows_flag_no),
         approxList: r.approx_list = '1'})`, t[table], table);
  }
  run("UNWIND $rows AS r CREATE (:Snapshot {country: $c, date: date(r.snapshot)})", t.snapshots, "snapshots");
}

// Indexes for query time. Created AFTER the load: in Relate 1.3.0 WASM, loading
// with these indexes in place took 223 s instead of 9 s (measured 28/11/2026).
export function createIndexes(exec) {
  for (const q of [
    "CREATE INDEX pack_aic IF NOT EXISTS FOR (p:Pack) ON (p.aic)",
    "CREATE INDEX group_code IF NOT EXISTS FOR (g:Group) ON (g.code)",
    "CREATE INDEX atc_code IF NOT EXISTS FOR (a:ATC) ON (a.code)",
  ]) exec(q, {});
}
