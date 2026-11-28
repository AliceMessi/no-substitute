// No Substitute: UI. Every number on the page comes from a Cypher query
// (queries/*.cypher) run by Relate in a web worker.
import * as Q from "./queries.js";

const worker = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
let nextId = 1;
const pending = new Map();
let lastMs = 0;

worker.onmessage = (ev) => {
  const m = ev.data;
  if (m.type === "progress") { $("#bootText").textContent = `Loading the graph… ${m.stage}`; return; }
  if (m.type === "ready") return onReady(m);
  if (m.type === "failed") { $("#boot").innerHTML = `<p class="err">Relate could not start: ${esc(m.error)}</p>`; return; }
  const p = pending.get(m.id);
  if (!p) return;
  pending.delete(m.id);
  lastMs = m.ms;
  m.error ? p.reject(new Error(m.error)) : p.resolve(m.result);
};
function call(type, args = {}) {
  const id = nextId++;
  return new Promise((resolve, reject) => { pending.set(id, { resolve, reject }); worker.postMessage({ id, type, ...args }); });
}
const named = (name, params = {}) => call("named", { name, params: { country: state.country, ...params } });
const q = (query, params = {}) => call("query", { query, params });

const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (iso) => iso ? new Date(iso + "T12:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
const pct = (a, b) => (b ? `${((100 * a) / b).toFixed(b > 200 ? 1 : 0)}%` : "–");
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const title = (s) => String(s || "").toLowerCase().replace(/(^|[\s(/-])\p{L}/gu, (m) => m.toUpperCase());

const state = { country: "IT", tab: "check", aic: null, date: null, snapshots: {}, lastList: {}, query: "" };

async function onReady(m) {
  $("#engine").textContent = `Relate 1.3.0 (WebAssembly) in a web worker · ${m.info.storage === "opfs" ? "graph kept in this browser's private storage (OPFS)" : "graph in memory"}` +
    ` · ${m.counts.map((c) => `${c.n.toLocaleString("en")} ${c.label}`).join(", ")} · ready in ${(m.ms / 1000).toFixed(1)} s · nothing leaves this tab.`;
  await initCountry("IT");
  // US loads on first use; if this browser already stored it, it is there already.
  const have = await q("MATCH (s:Snapshot {country: 'US'}) RETURN count(s) AS n");
  if (have[0].n) await initCountry("US");
  $("#boot").hidden = true;
  $("#app").hidden = false;
  bind();
  readHash();
  await render();
  if (state.pendingUS && !state.snapshots.US) $('[data-country="US"]').click();
}

async function initCountry(c) {
  const snaps = await q("MATCH (s:Snapshot {country: $c}) RETURN toString(s.date) AS d ORDER BY d", { c });
  state.snapshots[c] = snaps.map((r) => r.d);
  const ll = await q("MATCH (:Pack {country: $c})-[m:MEMBER_OF]->() RETURN toString(max(m.to)) AS d", { c });
  state.lastList[c] = ll[0].d;
}

function bind() {
  for (const t of document.querySelectorAll('[role="tab"]')) t.addEventListener("click", () => { state.tab = t.dataset.tab; render(); });
  for (const b of document.querySelectorAll("[data-country]")) b.addEventListener("click", async () => {
    const c = b.dataset.country;
    if (!state.snapshots[c]) {
      b.disabled = true;
      const label = b.textContent;
      b.textContent = "Loading US graph…";
      await call("loadCountry", { country: c });
      await initCountry(c);
      b.textContent = label;
      b.disabled = false;
    }
    state.country = c; state.aic = null; state.query = ""; render();
  });
}

function readHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get("c") === "US") state.pendingUS = true;
  if (h.get("c") && state.snapshots[h.get("c")]) state.country = h.get("c");
  if (h.get("tab")) state.tab = h.get("tab");
  if (h.get("aic")) state.aic = h.get("aic");
  if (h.get("date")) state.date = h.get("date");
}
function writeHash() {
  const p = new URLSearchParams({ c: state.country, tab: state.tab });
  if (state.aic) p.set("aic", state.aic);
  if (state.date) p.set("date", state.date);
  history.replaceState(null, "", "#" + p.toString());
}

async function render() {
  for (const b of document.querySelectorAll("[data-country]")) b.setAttribute("aria-checked", String(b.dataset.country === state.country));
  for (const t of document.querySelectorAll('[role="tab"]')) {
    const on = t.dataset.tab === state.tab;
    t.setAttribute("aria-selected", String(on));
    $("#tab-" + t.dataset.tab).hidden = !on;
  }
  await renderHero();
  await ({ check: renderCheck, atlas: renderAtlas, suppliers: renderSuppliers, cypher: renderCypher })[state.tab]();
  writeHash();
}

// ------------------------------------------------------------------ hero
async function renderHero() {
  const [h] = await named("HEADLINE");
  const flagged = h.flagSi + h.flagNo;
  const official = state.country === "IT" ? "AIFA's list" : "FDA's list";
  $("#hero").innerHTML = `
    <div class="big"><span class="n">${h.episodes}</span><span>times a whole group of interchangeable medicines was short at once, ${fmt(h.since).slice(-4)}–${fmt(h.until).slice(-4)} (${h.groups} groups, ${h.over90} lasting 90+ days, longest ${h.longest} days)</span></div>
    ${state.country === "IT" ? `<div class="big alert"><span class="n">${pct(h.flagSi, flagged)}</span><span>of the shortage rows during those blackouts still said <q>Equivalente: Sì</q> — an equivalent exists</span></div>` : ""}
    <div class="big"><span class="n">${h.snapshots}</span><span>official snapshots of ${official} read as a time series, joined to the equivalence groups in force on each date</span></div>`;
}

// ------------------------------------------------------------------ check
async function renderCheck() {
  const el = $("#tab-check");
  el.innerHTML = `
    <div class="search">
      <label for="q">Medicine (brand or active substance)</label>
      <input id="q" type="search" placeholder="e.g. carbamazepina, eparina, piperacillina, tegretol" value="${esc(state.query)}" autocomplete="off" />
      <div id="results" class="results"></div>
    </div>
    <div id="answer"></div>`;
  const input = $("#q");
  let timer;
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => search(input.value), 180); });
  if (state.query) await search(state.query);
  if (state.aic) await renderAnswer();
  else $("#answer").innerHTML = await examplesHtml();
  for (const b of el.querySelectorAll("[data-open]")) b.addEventListener("click", () => openPack(b.dataset.open, b.dataset.date));
}

async function packInBlackout(grp, date) {
  // a pack that was in the group and on the shortage list on that date
  const r = await q(`MATCH (g:Group {country: $c, code: $g})<-[m:MEMBER_OF]-(p:Pack)-[:HAD_SHORTAGE]->(s:Shortage)
    WHERE s.first <= date($d) <= s.last AND m.from <= date($d) + duration('P45D')
    RETURN p.aic AS aic ORDER BY m.from LIMIT 1`, { c: state.country, g: grp, d: date });
  return r[0]?.aic;
}

async function examplesHtml() {
  const top = (await named("BLACKOUTS")).slice(0, 6);
  const cards = [];
  for (const b of top) {
    const mid = midDate(b.first, b.last);
    const aic = await packInBlackout(b.grp, mid);
    if (aic) cards.push(`<button class="example" data-open="${esc(aic)}" data-date="${mid}"><b>${esc(title(b.substance))}</b><span>${esc(b.reference)}</span><span class="bad">${b.days} days with no interchangeable pack · ${fmt(b.first)} → ${fmt(b.last)}</span></button>`);
  }
  return `<h2>Start from a real blackout</h2><div class="examples">${cards.join("")}</div>`;
}

function midDate(a, b) {
  const t = (new Date(a).getTime() + new Date(b).getTime()) / 2;
  return nearestSnapshot(new Date(t).toISOString().slice(0, 10));
}
function nearestSnapshot(d) {
  const s = state.snapshots[state.country];
  let best = s[0];
  for (const x of s) if (x <= d) best = x;
  return best;
}

async function search(text) {
  state.query = text;
  const box = $("#results");
  if (!box) return;
  if (text.trim().length < 3) { box.innerHTML = ""; return; }
  const rows = await named("SEARCH", { q: text.trim() });
  box.innerHTML = rows.length ? rows.map((r) => `<button class="hit" data-open="${esc(r.aic)}">
      <b>${esc(r.name)}</b> <span class="muted">${esc(title(r.substance))} · ${esc(r.holder || "")} · ${r.grp ? `group ${esc(r.grp)}` : "no equivalence group"}</span>
      ${r.everShort ? '<span class="pill bad">has been short</span>' : ""}</button>`).join("") : `<p class="muted">No pack matches.</p>`;
  for (const b of box.querySelectorAll("[data-open]")) b.addEventListener("click", () => openPack(b.dataset.open));
}

async function openPack(aic, date) {
  state.aic = aic;
  if (date) state.date = date;
  else {
    // default date: the latest snapshot on which this pack was short, else the latest snapshot
    const r = await q("MATCH (p:Pack {country: $c, aic: $a})-[:HAD_SHORTAGE]->(s) RETURN toString(max(s.last)) AS d", { c: state.country, a: aic });
    state.date = nearestSnapshot(r[0]?.d || state.snapshots[state.country].at(-1));
  }
  await renderAnswer();
  writeHash();
  $("#answer").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
}

async function renderAnswer() {
  const c = state.country;
  const date = state.date || state.snapshots[c].at(-1);
  const [s] = await named("SUBSTITUTES", { aic: state.aic, date, lastList: state.lastList[c] });
  if (!s) { $("#answer").innerHTML = `<p class="err">Unknown pack.</p>`; return; }
  const ms1 = lastMs;
  const alts = await named("ALTERNATIVES", { aic: state.aic, date });
  const tl = s.grp ? (await named("GROUP_TIMELINE", { grp: s.grp }))[0] : null;
  const snaps = state.snapshots[c];
  const idx = Math.max(0, snaps.indexOf(nearestSnapshot(date)));
  const sameSub = alts.filter((a) => a.sameSubstance);
  const otherSub = alts.filter((a) => !a.sameSubstance);
  const groupDark = s.packShort && s.siblings.length > 0 && s.availableSiblings === 0;

  let verdict;
  if (!s.packShort) verdict = `<div class="verdict ok"><b>${esc(s.name)} was not on the shortage list on ${fmt(date)}.</b></div>`;
  else if (!s.grp) verdict = `<div class="verdict warn"><b>${esc(s.name)} was short on ${fmt(date)}</b> and has no equivalence group: there is no interchangeable pack by law. Look at the alternatives below.</div>`;
  else if (groupDark) verdict = `<div class="verdict bad"><b>No interchangeable pack was available on ${fmt(date)}.</b> ${esc(s.name)} was short${s.reason ? ` (${esc(s.reason.toLowerCase())})` : ""} and so ${s.siblings.length === 1 ? "was the only other pack" : `were all ${s.siblings.length} other packs`} of its equivalence group.${s.flag === "si" ? ` The official list still said <q>Equivalente: Sì</q>.` : ""}</div>`;
  else verdict = `<div class="verdict ok"><b>${s.availableSiblings} of ${s.siblings.length} interchangeable packs were available on ${fmt(date)}.</b> ${esc(s.name)} itself was short${s.reason ? ` (${esc(s.reason.toLowerCase())})` : ""}.</div>`;

  $("#answer").innerHTML = `
    <article class="card">
      <header class="card-h">
        <div><h2>${esc(s.name)}</h2><p class="muted">${[title(s.substance), s.reference, s.holder].filter(Boolean).map(esc).join(" · ")} · ${c === "IT" ? "AIC" : "id"} ${esc(s.aic)}</p></div>
        <label class="when">Date <input type="range" id="when" min="0" max="${snaps.length - 1}" value="${idx}" aria-label="Snapshot date" /> <output id="whenOut">${fmt(snaps[idx])}</output></label>
      </header>
      ${verdict}
      <div class="rungs">
        <section><h3><span class="rung">1</span> Same equivalence group <small>interchangeable by law</small></h3>
          ${s.grp ? `<ul class="packs">${s.siblings.map((x) => `<li class="${x.short ? "bad" : "ok"}"><span class="dot"></span>${esc(x.name)} <span class="muted">${esc(x.holder || "")}</span> <b>${x.short ? "short" : "available"}</b></li>`).join("") || `<li class="muted">No other pack in the group: a single source.</li>`}</ul>` : `<p class="muted">Not in any equivalence group.</p>`}
        </section>
        <section><h3><span class="rung">2</span> Same substance, other strength or form <small>ask the prescriber</small></h3>
          ${sameSub.length ? sameSub.map((a) => `<p><b>${a.packs}</b> ${a.packs === 1 ? "pack" : "packs"} of ${esc(title(a.substance))} not short, e.g. ${a.examples.map(esc).join(", ")}</p>`).join("") : `<p class="muted">None available.</p>`}
        </section>
        <section><h3><span class="rung">3</span> Same therapeutic class <small>ATC ${esc(alts[0]?.atcClass || "")} · a clinical decision</small></h3>
          ${otherSub.length ? `<ul class="alts">${otherSub.map((a) => `<li><b>${esc(title(a.substance))}</b> <span class="muted">${esc(a.atc)}</span> · ${plural(a.packs, "pack")} not short</li>`).join("")}</ul>` : `<p class="muted">None available.</p>`}
        </section>
        <section><h3><span class="rung">4</span> Import <small>official advice</small></h3>
          <p>${s.packShort ? (s.importAdvice ? "The official advice for this shortage authorises importing an equivalent medicine from abroad." : "The official advice for this shortage does not mention importing.") : "—"}</p>
        </section>
      </div>
      ${tl ? timelineSvg(tl, snaps[idx]) : ""}
      <details class="cy"><summary>The Cypher behind this answer · ${ms1.toFixed(1)} ms</summary><pre>${esc(Q.SUBSTITUTES.trim())}</pre></details>
    </article>`;
  const slider = $("#when");
  slider.addEventListener("input", () => { $("#whenOut").textContent = fmt(snaps[+slider.value]); });
  slider.addEventListener("change", async () => { state.date = snaps[+slider.value]; await renderAnswer(); writeHash(); });
}

function timelineSvg(tl, at) {
  const s = state.snapshots[state.country];
  const t0 = new Date(s[0]).getTime(), t1 = new Date(s.at(-1)).getTime();
  const W = 1000, L = 230, rowH = 26, H = 40 + tl.packs.length * rowH;
  const x = (d) => L + ((new Date(d).getTime() - t0) / (t1 - t0)) * (W - L - 10);
  const years = [];
  for (let y = +s[0].slice(0, 4) + 1; y <= +s.at(-1).slice(0, 4); y++) years.push(y);
  return `<figure class="timeline"><figcaption>Shortage episodes of every pack in group ${esc(tl.grp)} · shaded = the whole group was short</figcaption>
  <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Timeline of shortages in this group">
    ${tl.blackouts.map((b) => `<rect class="bo" x="${x(b.first)}" y="18" width="${Math.max(2, x(b.last) - x(b.first))}" height="${H - 18}"/>`).join("")}
    ${years.map((y) => `<g class="yr"><line x1="${x(`${y}-01-01`)}" x2="${x(`${y}-01-01`)}" y1="14" y2="${H}"/><text x="${x(`${y}-01-01`) + 3}" y="12">${y}</text></g>`).join("")}
    ${tl.packs.map((p, i) => `<g transform="translate(0 ${24 + i * rowH})"><text class="pn" x="${L - 8}" y="14" text-anchor="end">${esc(p.name.slice(0, 28))}</text>
      ${p.episodes.map((e) => `<rect class="ep ${e.reason && /definitiv/i.test(e.reason) ? "perm" : ""}" x="${x(e.first)}" y="3" width="${Math.max(2, x(e.last) - x(e.first))}" height="16" rx="3"><title>${esc(e.first)} → ${esc(e.last)} · ${esc(e.reason || "")}</title></rect>`).join("")}</g>`).join("")}
    <line class="now" x1="${x(at)}" x2="${x(at)}" y1="14" y2="${H}"/>
  </svg></figure>`;
}

// ------------------------------------------------------------------ atlas
async function renderAtlas() {
  const rows = await named("BLACKOUTS");
  const ms = lastMs;
  $("#tab-atlas").innerHTML = `
    <h2>Every time a whole equivalence group was short</h2>
    <p class="lead">${rows.length} episodes. Each row is a period in which every interchangeable pack of the group was on the official shortage list at the same time. Click one to see it from a pharmacist's side.</p>
    <div class="tablewrap"><table class="atlas"><thead><tr><th>Medicine</th><th>Reference pack</th><th>ATC</th><th>From</th><th>To</th><th>Days</th><th>Packs</th><th>Holders</th>${state.country === "IT" ? "<th>Rows saying “equivalent exists”</th>" : ""}</tr></thead>
    <tbody>${rows.map((r) => `<tr data-grp="${esc(r.grp)}" data-first="${r.first}" data-last="${r.last}" tabindex="0"><td><b>${esc(title(r.substance))}</b></td><td>${esc(r.reference)}</td><td>${esc(r.atc || "")}</td><td>${fmt(r.first)}</td><td>${fmt(r.last)}</td><td class="num">${r.days}</td><td class="num">${r.members}</td><td class="num">${r.holders}</td>${state.country === "IT" ? `<td class="num">${pct(r.flagSi, r.flagSi + r.flagNo)}</td>` : ""}</tr>`).join("")}</tbody></table></div>
    <p class="muted">Query ran in ${ms.toFixed(1)} ms.</p>`;
  for (const tr of document.querySelectorAll(".atlas tbody tr")) {
    const go = async () => {
      const mid = midDate(tr.dataset.first, tr.dataset.last);
      state.tab = "check"; state.aic = await packInBlackout(tr.dataset.grp, mid); state.date = mid;
      await render();
    };
    tr.addEventListener("click", go);
    tr.addEventListener("keydown", (e) => e.key === "Enter" && go());
  }
}

// ------------------------------------------------------------------ suppliers
async function renderSuppliers() {
  const spans = { IT: { from: 2022, to: 2025, label: "Italy · AIFA" }, US: { from: 2024, to: 2026, label: "United States · FDA" } };
  const countries = Object.keys(spans).filter((c) => state.snapshots[c]);
  const data = {};
  let ms = 0;
  for (const c of countries) {
    data[c] = (await call("named", { name: "HOLDER_GRADIENT", params: { country: c, from: spans[c].from, to: spans[c].to } })).filter((r) => r.bucket !== "1");
    ms += lastMs;
  }
  const col = (c) => {
    const rows = data[c];
    const max = Math.max(...rows.map((r) => r.withBlackout / r.groupYears), 1e-9);
    return `<section class="gcol"><h3>${esc(spans[c].label)} <small>${spans[c].from}–${spans[c].to}</small></h3><div class="bars">${rows.map((r) => {
      const v = r.withBlackout / r.groupYears;
      return `<div class="bar"><span class="lab">${esc(r.bucket)} holders</span><span class="track"><i style="width:${(100 * v) / max}%"></i></span><span class="val">${(100 * v).toFixed(2)}% <small>${r.withBlackout} of ${r.groupYears.toLocaleString("en")}</small></span></div>`;
    }).join("")}</div></section>`;
  };
  $("#tab-suppliers").innerHTML = `
    <h2>Different medicines, same fragility</h2>
    <p class="lead">Share of group-years in which the whole equivalence group was short at some point, by how many different companies held its packs that year. Italy's blackouts are mostly tablets and hospital products, the US ones sterile injectables; the same Cypher query gives the same answer in both.</p>
    <div class="gcols">${countries.map(col).join("")}</div>
    ${countries.length < 2 ? `<p class="muted">Switch to the other country once to add it to this comparison.</p>` : ""}
    <p class="muted">Groups held by a single company are left out: with one holder, "the group" is one product. Group-years are counted with the holders listed that year. Queries ran in ${ms.toFixed(0)} ms.</p>
    <details class="cy"><summary>The Cypher behind this chart</summary><pre>${esc(Q.HOLDER_GRADIENT.trim())}</pre></details>`;
}

// ------------------------------------------------------------------ cypher console
const PRESETS = [
  ["Longest blackouts", "MATCH (g:Group {country: 'IT'})-[:HAD_BLACKOUT]->(b:Blackout)\nRETURN g.substance AS substance, g.reference AS pack, b.days AS days, toString(b.first) AS since\nORDER BY days DESC LIMIT 10"],
  ["Companies whose packs were short the longest", "MATCH (h:Holder)<-[:HELD_BY]-(p:Pack {country: 'IT'})-[:HAD_SHORTAGE]->(s:Shortage)\nRETURN h.name AS holder, count(DISTINCT p) AS packs, sum(duration.inDays(s.first, s.last).days) AS shortDays\nORDER BY shortDays DESC LIMIT 10"],
  ["Therapeutic classes with most blackouts", "MATCH (g:Group {country: 'IT'})-[:HAD_BLACKOUT]->(:Blackout), (g)-[:IN_ATC]->(:ATC)-[:PARENT*3]->(c:ATC)\nRETURN c.code AS class, count(*) AS blackouts ORDER BY blackouts DESC LIMIT 10"],
];
async function renderCypher() {
  const el = $("#tab-cypher");
  if (el.dataset.built) return;
  el.dataset.built = "1";
  el.innerHTML = `<h2>Ask the graph yourself</h2><p class="lead">Read-only Cypher on the same graph, in your browser.</p>
    <div class="presets">${PRESETS.map(([t], i) => `<button class="chip" data-p="${i}">${esc(t)}</button>`).join("")}</div>
    <textarea id="cq" rows="6" spellcheck="false" aria-label="Cypher query">${esc(PRESETS[0][1])}</textarea>
    <div class="runrow"><button id="run" class="primary">Run</button><span class="muted">Ctrl+Enter</span><span id="cms" class="muted"></span></div>
    <div id="cout"></div>`;
  for (const b of el.querySelectorAll("[data-p]")) b.addEventListener("click", () => { $("#cq").value = PRESETS[+b.dataset.p][1]; runConsole(); });
  $("#run").addEventListener("click", runConsole);
  $("#cq").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) runConsole(); });
  await runConsole();
}
async function runConsole() {
  const text = $("#cq").value;
  if (/\b(CREATE|MERGE|DELETE|SET|REMOVE|DROP|LOAD)\b/i.test(text)) { $("#cout").innerHTML = `<p class="err">This console is read-only.</p>`; return; }
  try {
    const envs = await call("script", { text });
    $("#cms").textContent = `${lastMs.toFixed(1)} ms`;
    $("#cout").innerHTML = envs.map((env) => {
      if (env.error) return `<p class="err">${esc(typeof env.error === "string" ? env.error : env.error.message || JSON.stringify(env.error))}</p>`;
      const cols = env.columns || [];
      return `<div class="tablewrap"><table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${env.rows.slice(0, 200).map((r) => `<tr>${cols.map((c) => `<td>${esc(typeof r[c] === "object" ? JSON.stringify(r[c]) : r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    }).join("");
  } catch (e) { $("#cout").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}
