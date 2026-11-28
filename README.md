# No Substitute

**When a medicine is short and the official list says "an equivalent exists", is one actually on the shelf?**

**The finding:** Italy's medicines agency publishes the national shortage list twice a week. We read 655 of those lists (2018 to 27 Nov 2026) as a time series and joined them to the equivalence groups in force on each date. The graph shows:

- **124 blackouts in 83 equivalence groups**: periods in which **every** interchangeable pack of a medicine was short at the same time;
- during those blackouts, **97.2%** of the official shortage rows still said *"Equivalente: Sì"* (an equivalent exists);
- the longest lasted **834 days** (heparin calcium, 2022–2024).

The same Cypher, run on the US FDA list, finds **32 group blackouts**. In both countries the groups held by five or more companies almost never go dark.

**[Try it in your browser](https://no-substitute-hoken-tech.infocryptorepublic.workers.dev)**: no install and no server. Relate runs as WebAssembly in a web worker and keeps the graph in your browser's private storage (OPFS).

![Check a medicine: the whole heparin calcium group is short while the list says an equivalent exists](docs/img/check.png)

## For judges: 60 seconds

1. **Open the [live app](https://no-substitute-hoken-tech.infocryptorepublic.workers.dev).** The first visit loads the Italian graph in about 8 s; later visits are instant.
2. **Under "Start from a real blackout", click "Eparina Calcica".** You get the verdict for that date, the four rungs of alternatives and the timeline of every pack in the group. Move the date slider.
3. **Open "Why suppliers matter".** Italy and the US appear side by side, from the same query.
4. **Open "Cypher" and run anything read-only.**
5. **Optional, the agent path:** `relate serve -d data/shortages.rl --mcp stdio --read-only` (in `.mcp.json`). Ask Claude Code *"On 2025-05-27, was any equivalent of octreotide AIC 040014045 available in Italy?"*.

## What we measured

### 1. Blackouts and the "equivalent exists" flag (Italy)

| | |
|---|---|
| Official AIFA snapshots read | 655 (17 Jan 2018 → 27 Nov 2026) |
| Group blackouts (market exits excluded) | 124 in 83 groups; 46 lasted 90+ days |
| Rows saying "Equivalente: Sì" during blackouts | 10,607 of 10,907 = 97.2% |
| Longest | heparin calcium 834 days · carbamazepine 200 mg MR 796 days (to the end of the archive) · piperacillin 765 days |
| Dark on 27 Nov 2026 | adrenaline 0.5 mg injection · quetiapine 150 mg MR · voriconazole 50 mg · carbamazepine 200 and 400 mg MR · estradiol + drospirenone |

### 2. Supplier concentration (Italy and US, same query)

Share of group-years in which the whole group was short at some point, by the number of companies holding its packs that year (`queries/holder-gradient.cypher`):

| | 2 holders | 3-4 holders | 5+ holders |
|---|---|---|---|
| Italy 2022–25 | 7.12% (53 of 744) | 3.70% (31 of 838) | 0.87% (19 of 2,196) |
| US 2024–26 | 0.55% (15 of 2,752) | 0.24% (7 of 2,965) | 0.00% (0 of 4,418) |

The medicines differ: in Italy, tablets and hospital products; in the US, sterile injectables such as dextrose 50% (136 days), lorazepam injection (114 days) and propranolol injection (ongoing on 28 Nov 2026). The pattern is the same.

### 3. Does the graph see blackouts coming? (hold-out)

On 1 January of each year, groups are ranked by the graph's state that day: the share of their packs already short, then fewer holders. Each rule is scored on whether the group goes fully dark during the year. The rules were fixed on 2022–2023, and 2024–2025 were held out (`eval/holdout.py`, results in `eval/holdout_it.json`).

| Year | Rule | AUC | Dark among the top 25 |
|---|---|---|---|
| 2024 (hold-out) | group size (baseline) | 0.791 | 1 |
| | number of holders | 0.786 | 1 |
| | **graph state** | **0.908** | **16** |
| 2025 (hold-out) | group size (baseline) | 0.783 | 2 |
| | number of holders | 0.772 | 2 |
| | **graph state** | **0.847** | **15** |

**Limit:** part of the signal is groups already dark on 1 January. Without them the graph rule still leads (AUC 0.839 and 0.745; 4 of the top 25 against 1 for the baselines), but by less.

### 4. Pre-registered forecast (to be scored before the deadline)

`eval/forecast-2026-11-28.json` was frozen and pushed on 28 Nov 2026. Its SHA-256 is `931c71ea3e94a4e17f4ac1818b31e17107e41a0ffd26667fcef5f9fa1705b7d5`.

It lists:
- the 6 groups dark that day, predicted to stay dark;
- the 25 groups the graph rule picks as most likely to go dark on an AIFA list published between 1 and 10 Dec 2026;
- the 25 picks of a supplier-count baseline.

It will be scored with `python -I eval/preregister.py score …` on 10 Dec, and the result will be added here **whatever it is**.

### 5. An agent with and without the graph

30 pharmacist questions drawn at random (seed 7) from shortages flagged "Equivalente: Sì": *"was any interchangeable pack available on date D?"*. 15 fall inside blackouts and 15 outside. Each was asked to Claude Code (Haiku, headless, no built-in tools) under three conditions (`eval/agent/`):

| Condition | Correct | On the 15 blackout cases | Cost |
|---|---|---|---|
| A. no data | 0/30 (all "unknown") | 0/15 | $0.06 |
| B. the official AIFA row only | 0/30 (all "unknown") | 0/15 | $0.06 |
| **C. Relate MCP server (`read_cypher`)** | **30/30** | **15/15** | $0.14 |

**Limit:** the ground truth comes from the same graph and rules, so condition C measures whether an agent can reach the graph's answer through MCP, not an external truth. Condition B shows that the official row alone does not answer the question.

## How it uses Relate

| Relate feature | What it does here | Where |
|---|---|---|
| **WebAssembly + OPFS** | The whole app; the graph is stored once in the browser's private file system and reopened instantly on later visits | `web/src/worker.js` |
| **Quantified paths and subqueries** | "Is any interchangeable pack available on date D?" in one statement: group membership valid on D, siblings, nested `EXISTS` on shortage episodes | `queries/substitutes.cypher` |
| **ATC hierarchy traversal** | Alternatives: same substance (ATC level 5) in another strength, then the same therapeutic class (level 4), same route of administration | `queries/alternatives.cypher` |
| **Temporal properties** | Memberships carry `from`/`to` (the transparency list in force), shortages `first`/`last`; holder counts are per year | `queries/holder-gradient.cypher` |
| **Embedded Python** | Builds `data/shortages.rl` from the tables (44,088 packs and supply units, 23,190 shortage episodes, 11,711 groups) | `pipeline/load_relate.py` |
| **CLI and MCP server** | `relate serve --mcp stdio --read-only` for agents; one-off queries from the shell | `.mcp.json`, `eval/agent/` |
| **One query source** | The browser, the tests and the CLI run the same `queries/*.cypher` files | `pipeline/queries.py`, `web/src/queries.js` |

**The graph:**

```
(:Pack {country, aic, name, substance, route})-[:MEMBER_OF {from, to}]->(:Group {code, reference})
(:Pack)-[:HELD_BY]->(:Holder)        (:Pack)-[:IN_ATC]->(:ATC)-[:PARENT]->(:ATC)
(:Pack)-[:HAD_SHORTAGE]->(:Shortage {first, last, reason, flag, importAdvice})
(:Group)-[:HAD_BLACKOUT]->(:Blackout {first, last, days, composition})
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
| ATC codes for US ingredients | NLM RxNav RxClass | NLM terms |

Nothing is synthetic. Every number in this README is recomputed by `tests/test_numbers.py` from the store and compared with `docs/numbers.json`.

## Run it yourself

```sh
# app (Node 18+)
cd web && npm ci && npm run dev          # http://localhost:5173
npm test                                  # WASM graph == CLI graph (5 tests)

# graph + numbers (Python 3.10+)
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt
.venv/Scripts/python -I pipeline/load_relate.py data/it/ data/shortages.rl IT data/us/ US
.venv/Scripts/python -I tests/test_numbers.py    # 13 checks on the README numbers
python -I tests/test_us_tables.py                # 8 checks on the US tables

# rebuild the tables from the raw downloads (see docs/DATA.md for the sources)
sh pipeline/run_italy.sh <raw_dir>
python -I pipeline/us_tables.py <raw_dir>/us data/us --wide --no-fetch
```

## Definitions and limits

- **Blackout:** every pack of an equivalence group (2+ packs) is on the official list on the same snapshot.
  - **Italy:** "on the list" means AIFA lists it as short.
  - **US:** "on the list" means FDA lists no pack of that supply unit as Available. Limited counts as short; this is the "wide" definition, closest to AIFA's list. With "Unavailable only", the US gradient keeps its shape and the counts drop.
- **Archive gaps:** episodes never span a gap of more than 35 days between snapshots. The AIFA archive has a gap from January to August 2026, and the FDA history has gaps.
- **Equivalence groups over time:** transparency lists are available from Oct 2021. Earlier snapshots use the first one (flagged `approxList`). Class A/H groups are known only for 31 Jul 2026.
- **Not every interchangeable product is in a group.** Some hospital packs have none, and the app says so.
- **Alternatives** (same substance, same ATC class, same route) are leads for a prescriber, not substitutions.

**Not medical advice.** This project reads public lists. Whether a patient can switch medicine, strength or form is a decision for the prescriber and the pharmacist.

## Built with

- Relate 1.3.0 (WASM, Python, CLI and MCP) and Vite 6;
- plain JavaScript;
- Python for the data pipeline (stdlib plus openpyxl).

**AI use:** Claude Code (Anthropic) was the coding agent for the pipeline, app, tests and docs; every result was run and checked. The agent evaluation uses Claude Haiku through Claude Code.

**Pre-existing work:** none. The repository was started on 28 Nov 2026.

MIT © 2026 Hoken Tech S.R.L. (code). Data under the licences above.
