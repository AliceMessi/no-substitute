// Relate runs here. First visit: load the seed into an OPFS-backed store
// (durable, per browser). Later visits: reopen the same store instantly.
// If OPFS is unavailable (private window, old browser) fall back to memory.
import init, { RelateDb } from "@relate/relate-wasm";
import wasmUrl from "@relate/relate-wasm/relate_bg.wasm?url";
import { isWasmTrap } from "@relate/relate-wasm/trap.js";
import { loadSeed, createIndexes } from "./load.js";
import * as Q from "./queries.js";

// Bump when the seed or the load statements change: a new store name forces a reload.
const DATA_VERSION = "2026-11-28d";
let db;
let storage = "memory";

function exec(query, params = {}) {
  const env = JSON.parse(db.execute(query, JSON.stringify(params)));
  if (env.error) throw new Error(typeof env.error === "string" ? env.error : env.error.message || JSON.stringify(env.error));
  return env.rows;
}

async function openStore(countries) {
  if (!db) {
    const name = `opfs://nosub-${DATA_VERSION.replace(/[^A-Za-z0-9-]/g, "")}`;
    try {
      db = await RelateDb.open(name);
      storage = "opfs";
    } catch {
      db = new RelateDb();
      storage = "memory";
    }
  }
  const have = exec("MATCH (s:Snapshot) RETURN DISTINCT s.country AS c").map((r) => r.c);
  const loaded = [];
  for (const c of countries) {
    if (have.includes(c)) continue;
    post({ type: "progress", stage: `downloading ${c} data` });
    const seed = await (await fetch(`${import.meta.env.BASE_URL}seed-${c.toLowerCase()}.json`)).json();
    loadSeed(exec, seed, (label, n) => post({ type: "progress", stage: `${c}: ${label} (${n.toLocaleString("en")})` }));
    loaded.push(c);
  }
  if (loaded.length) createIndexes(exec); // IF NOT EXISTS: safe to repeat
  return { storage, loaded, cached: countries.filter((c) => !loaded.includes(c)) };
}

const post = (m) => self.postMessage(m);

const handlers = {
  loadCountry: async ({ country }) => openStore([country]),
  query: ({ query, params }) => exec(query, params),
  named: ({ name, params }) => exec(Q[name], params),
  script: ({ text }) => db.executeScript(text, null).map((s) => JSON.parse(s)),
};

self.onmessage = async (ev) => {
  const { id, type, ...args } = ev.data;
  const t0 = performance.now();
  try {
    const result = await handlers[type](args);
    post({ id, result, ms: performance.now() - t0 });
  } catch (err) {
    post({ id, error: isWasmTrap(err) ? "The engine stopped on that query; reload the page." : err.message || String(err), ms: 0 });
  }
};

(async () => {
  try {
    await init({ module_or_path: wasmUrl });
    const t0 = performance.now();
    const info = await openStore(["IT"]);
    const counts = exec("MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label");
    post({ type: "ready", info, counts, ms: performance.now() - t0 });
  } catch (err) {
    post({ type: "failed", error: err.message || String(err) });
  }
})();
