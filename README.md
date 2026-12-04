# No Substitute

**When a medicine is short and the official list says "an equivalent exists", is any interchangeable pack still off the shortage list?**

**The finding:** Italy's medicines agency publishes the national shortage list twice a week. We read 656 of those lists (2018 to 1 Dec 2026) as a time series and joined them to the equivalence groups in force on each date. A shortage counts only from its declared start date. The graph shows:

- **109 blackouts in 76 equivalence groups**: periods in which **every** interchangeable pack of a medicine was on the shortage list at the same time;
- **55 of those stretches are in the strict tier**: no pack was even announced as rationed, intermittent or in reduced availability;
- during the blackouts, **97.4%** of the official shortage rows still said *"Equivalente: Sì"* ("an equivalent exists");
- the longest lasted **834 days** (heparin calcium, 2022–2024), in the strict tier the whole time.

The same Cypher, run on the US FDA list, finds **26 group blackouts**, 20 of them in groups held by two or more companies. In both countries, groups with many interchangeable packs (and so many holders) almost never go dark.

**[Watch the 2-minute demo](https://youtu.be/oYES7fAQVNM)** · **[Try it in your browser](https://no-substitute-hoken-tech.infocryptorepublic.workers.dev)**: no install and no server. Relate runs as WebAssembly in a web worker and keeps the graph in your browser's private storage (OPFS).

![Check a medicine: the whole heparin calcium group is on the shortage list while the list says an equivalent exists](docs/img/check.png)

## Who it is for

**A hospital pharmacist on 6 June 2023.** A ward asks for heparin calcium. The AIFA row for Ecasolv says it is short, with *"Equivalente: Sì"*: an equivalent exists. Today the pharmacist checks the other packs one by one, on a list of thousands of rows that does not say which packs are interchangeable. No Substitute answers in one look: every pack of the group was on the list that day, and had been since March 2022 (the group stayed dark for 834 days, until June 2024). The pharmacist can stop looking for an identical pack and call the prescriber about the alternatives.

The same check helps a **prescriber** deciding whether to rewrite a prescription, and a **carer** whose relative takes carbamazepine MR, which was dark on 1 Dec 2026. Anti-epileptics are not switched without the neurologist, so the app is for knowing the situation, not for choosing ([what the app never says](docs/SAFETY.md)).

## For judges: where each criterion is answered

| Criterion (weight) | Where to look |
|---|---|
| Relate and connected context (30) | [How it uses Relate](#how-it-uses-relate): WASM + OPFS app, dated membership intervals, `EXISTS` subqueries, ATC traversal, CLI and MCP; `queries/*.cypher` shared by the browser, tests and CLI |
| Functionality (25) | The [live app](https://no-substitute-hoken-tech.infocryptorepublic.workers.dev), with Italy and the US. Tests: 53 README numbers recomputed from the store, 1,508 app-vs-graph checks with 0 disagreements, WASM == CLI parity |
| Usefulness (20) | [Who it is for](#who-it-is-for) and the measured finding: 109 blackouts, 97.4% "Equivalente: Sì" |
| Documentation (15) | This README, [docs/DATA.md](docs/DATA.md), [docs/SAFETY.md](docs/SAFETY.md), [Definitions and limits](#definitions-and-limits) |
| Creativity (10) | Reading a shortage list as a time series of a graph; a hold-out and a forecast frozen before the deadline |

## For judges: 60 seconds

1. **Open the [heparin calcium case on 6 Jun 2023](https://no-substitute-hoken-tech.infocryptorepublic.workers.dev/#c=IT&tab=check&aic=024939148&date=2023-06-06).** The first visit loads the Italian graph in about 8 s; later visits are instant. All three packs of group 77B are on the list, none of them only rationed, and the row for Ecasolv still says *"Equivalente: Sì"*. Below: the four rungs of alternatives and the timeline of every pack in the group. Move the date slider.
2. **Open "Blackout atlas"** for all 109 episodes, with the strict-tier stretch inside each.
3. **Open "Group size and suppliers".** Italy and the US side by side, from the same query, and the packs × holders table.
4. **Open "Cypher" and run anything read-only.** Switch to the United States and the presets follow.
5. **Optional, the agent path:** the single-file store `data/shortages.rl` is in the repo, so after cloning run `relate serve -d data/shortages.rl --mcp stdio --read-only` (in `.mcp.json`; the CLI is Relate 1.3.0). Ask Claude Code *"On 2023-06-06, was any pack interchangeable with heparin calcium AIC 024939148 off Italy's shortage list?"*.

## What we measured

### 1. Blackouts and the "equivalent exists" flag (Italy)

| | |
|---|---|
| Official AIFA snapshots read | 656 (17 Jan 2018 → 1 Dec 2026) |
| Group blackouts: every interchangeable pack on the list (market exits excluded) | 109 in 76 groups; 37 lasted 90+ days |
| Strict tier: and no pack even rationed, intermittent or reduced | 55 in 43 groups; 17 lasted 90+ days |
| Only with a dated equivalence list (from 19 Oct 2021) | 91 in 67 groups; the other 18 start earlier and use the Oct 2021 list |
| Rows saying "Equivalente: Sì" during blackouts | 8,621 of 8,847 = 97.4% |
| Longest | heparin calcium 834 days · carbamazepine 200 mg MR 796 days · carbamazepine 400 mg MR 792 days (both to 30 Dec 2025, the last snapshot before the archive gap) |
| Longest in the strict tier | heparin calcium 834 days · piperacillin 2 g 590 days · frovatriptan 372 days |
| Dark on 1 Dec 2026 | carbamazepine 200 and 400 mg MR · estradiol + drospirenone · quetiapine 150 mg MR · voriconazole 50 mg |

"Equivalente: Sì" is AIFA's column saying that an equivalent medicine exists. The reasons on the list are in Italian; the app glosses them in English (for example *problemi produttivi* = production problems, *distribuzione contingentata* = rationed distribution, *forniture discontinue* = intermittent supply, *cessata commercializzazione temporanea* = temporarily withdrawn).

### 2. Group size and suppliers (Italy and US, same query)

Share of group-years in which every pack of the group was on the list at some point, by the number of companies holding its packs that year (`queries/holder-gradient.cypher`):

| | 2 holders | 3-4 holders | 5+ holders |
|---|---|---|---|
| Italy 2022–25 | 6.17% (46 of 745) | 3.12% (26 of 833) | 0.77% (17 of 2,205) |
| US 2024–26 | 0.56% (15 of 2,664) | 0.17% (5 of 2,954) | 0.00% (0 of 4,469) |

**Holders and group size are nearly the same variable.** In Italy 698 of the 713 two-pack group-years have two holders, so this table cannot separate "fewer companies" from "fewer interchangeable packs". Split by both (`queries/packs-holders.cypher`):

| Italy 2022–25 | 1 holder | 2 holders | 3-4 holders | 5+ holders |
|---|---|---|---|---|
| 2 packs | 0.0% (0 of 15) | 6.4% (45 of 698) | | |
| 3-4 packs | 0.0% (0 of 4) | 2.1% (1 of 47) | 3.4% (26 of 764) | |
| 5+ packs | | | 0.0% (0 of 69) | 0.8% (17 of 2,205) |

In Italy, once the number of packs is fixed, fewer holders do not mean more blackouts: the signal is group size. In the US the few groups with fewer holders than packs go dark more often (2 packs, 1 holder: 3.8%, 5 of 132; 3-4 packs, 2 holders: 3.8%, 3 of 78), but those cells are small. The hold-out below agrees: the holder rule and the size rule score almost the same.

The medicines differ: in Italy, tablets and hospital products; in the US, sterile injectables such as lorazepam 2 mg/mL (78 days), epinephrine + lidocaine (74 days, ongoing on 28 Nov 2026) and propranolol 1 mg/mL (ongoing). The US longest strict-tier stretch is 74 days (epinephrine + lidocaine); US strict = every listed pack Unavailable, none Limited: 15 in 10 groups.

### 3. Does the graph see blackouts coming? (hold-out)

On 1 January of each year, groups are ranked by the graph's state that day: the share of their packs already on the list, then fewer holders. Each rule is scored on whether the group has a blackout during the year. No parameter is fitted; 2022–2023 were looked at while building the rule and 2024–2025 are reported as hold-out (`eval/holdout.py`, results in `eval/holdout_it.json`). 2021 is skipped: its first snapshot predates the first equivalence list.

**Main result, groups not already dark on 1 January** (the prediction task):

| Year | Rule | AUC | Dark among the top 25 |
|---|---|---|---|
| 2024 (14 new blackouts in 940 groups) | group size (baseline) | 0.817 | 0 |
| | number of holders | 0.807 | 0 |
| | **graph state** | **0.843** | **3** |
| 2025 (17 new blackouts in 972 groups) | group size (baseline) | 0.720 | 2 |
| | number of holders | 0.711 | 2 |
| | **graph state** | **0.709** | **3** |

The graph rule puts more future blackouts in its top 25 in both years, but its AUC is better only in 2024; in 2025 it is slightly below the size baseline. Including groups already dark on 1 January, the graph rule leads clearly (AUC 0.912 and 0.817 against 0.793 and 0.783; 14 and 12 of the top 25 against 0 and 2), but most of that is persistence, not prediction.

### 4. Pre-registered forecast (to be scored before the deadline)

`eval/forecast-2026-11-28.json` was frozen and pushed on 28 Nov 2026. Its SHA-256 is `931c71ea3e94a4e17f4ac1818b31e17107e41a0ffd26667fcef5f9fa1705b7d5`.

It lists:
- the 6 groups dark that day, predicted to stay dark;
- the 25 groups the graph rule picks as most likely to go dark on an AIFA list published between 1 and 10 Dec 2026;
- the 25 picks of a supplier-count baseline.

**It was frozen under the first rule for "short"**, which also counted shortages announced for a later start date. We did not re-freeze it. `python -I eval/preregister.py score …` reports the registered rule first and the current rule (started shortages only) second. It will be scored on 10 Dec and the result added here **whatever it is**.

### 5. Can an agent reach the graph's answer? (MCP reachability)

30 pharmacist questions drawn at random (seed 7) from shortages flagged "Equivalente: Sì": *"was any other pack of the same equivalence group off the shortage list on date D?"*. 15 fall inside blackouts and 15 outside. Each was asked to Claude Code (Haiku, headless, no built-in tools) under three conditions (`eval/agent/`):

| Condition | Correct | On the 15 blackout cases | Cost |
|---|---|---|---|
| A. no data | 0/30 (all "unknown") | 0/15 | $0.08 |
| B. the official AIFA row only | 0/30 (all "unknown") | 0/15 | $0.08 |
| **C. Relate MCP server (`read_cypher`)** | **30/30** | **15/15** | $0.18 |

**What this measures:** the ground truth comes from the same graph and rules (`queries/substitutes.cypher`), so condition C tests whether an agent reaches the graph's answer through Relate's MCP server, not whether the graph is right. Conditions A and B cannot answer by construction: the official row does not say what the other packs of the group were doing. They are there to show that the question needs the graph.

## How it uses Relate

**Mode: single file**, `data/shortages.rl` (in the repo, Relate 1.3.0). **Why:** one portable file holds the whole graph for Italy and the US. The Python pipeline builds it with `relate-db`, the tests read it to recompute every README number, and `relate serve -d data/shortages.rl --mcp stdio --read-only` gives an agent the same graph right after `git clone`, with nothing to rebuild. The browser app runs the same engine in WebAssembly and keeps its copy in the browser's private storage (OPFS); in a private window it falls back to memory.


| Relate feature | What it does here | Where |
|---|---|---|
| **WebAssembly + OPFS** | The whole app; the graph is stored once in the browser's private file system and reopened instantly on later visits | `web/src/worker.js` |
| **Subqueries and date predicates** | "Is any other pack of the group off the list on date D?" in one statement: membership intervals valid on D, siblings, their shortage episodes, `EXISTS` and the strict tier | `queries/substitutes.cypher` |
| **ATC hierarchy traversal** | Alternatives: same substance (ATC level 5) in another strength, then the same therapeutic class (level 4), same route of administration | `queries/alternatives.cypher` |
| **Temporal properties** | Memberships carry `from`/`to` (one relationship per period on the transparency list), shortages `first`/`last`; holder counts are per year | `queries/holder-gradient.cypher`, `queries/packs-holders.cypher` |
| **Embedded Python** | Builds `data/shortages.rl` from the tables (43,992 packs and supply units, 23,554 shortage episodes, 11,342 groups) | `pipeline/load_relate.py` |
| **CLI and MCP server** | `relate serve --mcp stdio --read-only` for agents; one-off queries from the shell | `.mcp.json`, `eval/agent/` |
| **One query source** | The browser, the tests and the CLI run the same `queries/*.cypher` files | `pipeline/queries.py`, `web/src/queries.js` |

**The graph:**

```
(:Pack {country, aic, name, substance, route})-[:MEMBER_OF {from, to, source}]->(:Group {code, reference})
(:Pack)-[:HELD_BY]->(:Holder)        (:Pack)-[:IN_ATC]->(:ATC)-[:PARENT]->(:ATC)
(:Pack)-[:HAD_SHORTAGE]->(:Shortage {first, last, reason, flag, importAdvice})
(:Group)-[:HAD_BLACKOUT]->(:Blackout {first, last, days, composition})
(:Group)-[:HAD_STRICT_BLACKOUT]->(:StrictBlackout {first, last, days, composition})
(:Group)-[:OF_SUBSTANCE]->(:Substance)   (:Snapshot {country, date})
```

## What is real

| | Source | Licence |
|---|---|---|
| Italian shortage lists, 2018–2025 archives plus live copies | [AIFA, Farmaci carenti](https://www.aifa.gov.it/en/farmaci-carenti) | CC BY 4.0 |
| Equivalence (transparency) lists 2021–2026 | AIFA; earlier lists are [Internet Archive](https://web.archive.org) captures of AIFA's official URL | CC BY 4.0 |
| Class A and H lists, the universe of reimbursed packs | AIFA | CC BY 4.0 |
| US shortages, NDC Directory, Orange Book | openFDA / FDA | CC0 / public domain |
| US shortage history (05/2024–11/2026) | Internet Archive captures of FDA's shortage CSV | — |
| ATC codes and ingredients for US substances | NLM RxNav RxClass | NLM terms |

Nothing is synthetic. Every number in this README is recomputed by `tests/test_numbers.py` from the store and compared with `docs/numbers.json`.

## Run it yourself

```sh
# app (Node 18+)
cd web && npm ci && npm run dev          # http://localhost:5173
npm test                                  # WASM graph == CLI graph, verdict rules

# graph + numbers (Python 3.10+)
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt
.venv/Scripts/python -I pipeline/load_relate.py data/it/ data/shortages.rl IT data/us/ US
.venv/Scripts/python -I tests/test_numbers.py    # the README numbers, recomputed from the store
.venv/Scripts/python -I tests/test_store.py      # the app's query agrees with every Blackout node
python -I tests/test_rules.py                    # started shortages, membership intervals, market exits
python -I tests/test_us_tables.py                # the US tables

# rebuild the tables from the raw downloads (see docs/DATA.md for the sources)
sh pipeline/run_italy.sh <raw_dir>
python -I pipeline/us_tables.py <raw_dir>/us data/us --wide --no-fetch
```

The `relate` CLI for the MCP server is Relate 1.3.0 (the same release as the `relate-db` Python package and `@relate/relate-wasm`).

## Definitions and limits

- **Blackout (listed tier):** every pack of an equivalence group (2+ packs) is on the official list on the same snapshot.
  - **Italy:** AIFA lists it as short and the shortage has started: rows whose start date is after the snapshot (11.5% of all rows, shortages announced in advance) do not count.
  - **US:** FDA lists no pack of that supply unit as Available. Limited counts as short; this is the "wide" definition, closest to AIFA's list.
- **Strict tier:** a blackout in which no pack is only rationed, intermittent or in reduced availability (Italy), or Limited (US). Some Italian rows also say the shortage concerns only retail pharmacies or only hospitals; those still count as short in both tiers.
- **"On the shortage list" is not "off the shelf".** The lists say what is officially short, not what a given pharmacy holds.
- **Equivalence groups over time:** a pack belongs to a group from the first transparency list that has it to the day before the first list that drops it. Lists are available from Oct 2021; earlier snapshots use the first one, and those memberships are marked `transparency_backfill`. Class A/H groups are known only for 31 Jul 2026.
- **Not every interchangeable product is in a group.** AIFA's transparency list covers class A medicines and groups packs with the same substance, strength, form and pack size; hospital packs and other pack sizes are often outside it, and the app says so instead of claiming there is no substitute.
- **US groups** are (RxNorm ingredient, strength, form family, route family): salts and hydrates of one ingredient fall together (dextrose monohydrate and dextrose), and a plain solution given by injection joins the injection form. This is wider than Orange Book therapeutic equivalence. 6 of the 26 US blackouts are in groups held by a single company (for example tirzepatide, two brands of one firm).
- **Archive gaps:** episodes never span a gap of more than 35 days between snapshots, in either country. The AIFA archive has a gap from 30 Dec 2025 to 21 Sep 2026: 12 Italian episodes end on 30 Dec 2025, so their true length is unknown, and both carbamazepine MR groups are dark on both sides of it (the second time with a different member pack). The FDA history has five such gaps.
- **Short episodes:** 4 Italian blackouts last a single snapshot and 14 last 14 days or less.
- **Alternatives** (same substance, same ATC class, same route) are leads for a prescriber, not substitutions.

**Not medical advice.** This project reads public lists. Whether a patient can switch medicine, strength or form is a decision for the prescriber and the pharmacist.

## Built with

- Relate 1.3.0 (WASM, Python, CLI and MCP) and Vite 6;
- plain JavaScript;
- Python for the data pipeline (stdlib plus openpyxl).

**AI use:** Claude Code (Anthropic) was the coding agent for the pipeline, app, tests and docs; every result was run and checked. An independent review on 28 Nov 2026 found counting and wording problems; the fixes and the rebuilt numbers are in the commit history. The agent evaluation uses Claude Haiku through Claude Code.

**Pre-existing work:** none. The repository was started on 28 Nov 2026.

MIT © 2026 Hoken Tech S.R.L. (code). Data under the licences above.
