# No Substitute: plan (28/11/2026)

> **Historical.** This is the plan written on 28 Nov 2026, before the independent review. The numbers below are early drafts and some definitions changed (started shortages only, two tiers, dated membership intervals, US ingredient groups). The current numbers and definitions are in the README and `docs/DATA.md`.

**Question:** when a medicine is short and the official list says "an equivalent exists", is any interchangeable pack still off the shortage list that day?

**Answer it gives:** a graph of packs, equivalence groups (dated), holders and the active-substance and ATC hierarchy, for Italy (AIFA) and the US (FDA). The same Cypher runs on both.

## Bar to clear (from the analysis of the 175 competitors)

A top-3 contender has:
- real data of 10^5–10^6 rows;
- a headline finding in the first screen of the README;
- a baseline plus a time hold-out or a pre-registered test;
- tests that recompute the README numbers;
- WASM, CLI and MCP with an agent eval;
- a video, a 60-second "for judges" section, and a "real vs not" table.

## Findings so far (pipeline in `pipeline/`)

**Italy, 2018–2025:**
- 651 snapshots and 1.95M rows;
- 116 blackout episodes in 78 groups; 94 last 30 days or more, 47 last 90 days or more;
- 95% of the shortage rows inside blackouts say "Equivalente: Sì";
- blackout rate per group-year by number of holders: 5.8% (2), 2.25% (3-4), 0.45% (5+);
- longest: heparin calcium 834 days, carbamazepine 796 (ongoing at 30/12/2025), piperacillin 765.

**US, 05/2024–11/2026** (Wayback history of the FDA CSV, CC0):
- same holder gradient: 1.55% (2), 0.32% (3-4), 0.06% (5+);
- live cases: propranolol injection, dopamine 40 mg/mL.

## Build order

1. **Graph model and loader** (Python, `relate-db` embedded): Pack, Group (versioned by list date), Holder, Substance, ATC level 1-5, ShortageEpisode (per pack), BlackoutEpisode (per group), ImportAdvice; US: NDC package, Application, Applicant, EquivGroup, ATC via RxNav. Single-file `.rl` stores, committed.
2. **Evaluation (`eval/`):**
   - **(a) Flag audit:** share of "Equivalente: Sì" rows with no available equivalent.
   - **(b) Holders → blackout:** fit 2021–2023, test 2024–2025, against a size-only baseline.
   - **(c) Pre-registered forecast:** freeze on 30/11 the list of groups at risk of being in blackout on 10/12 (from the live AIFA list plus the graph), score it on the AIFA list of 10/12, before the deadline.
   - **(d) Agent eval:** a Claude Code agent with and without the MCP server, on 30 pharmacist questions with ground truth from the graph.
3. **Web app (Relate WASM in a worker),** for a pharmacist or a hospital buyer:
   - "Is there really a substitute?": search a medicine and a date, then see the group state, the timeline of its blackout episodes, and the alternatives. The alternatives are ranked: same group, then same substance in another strength or form, then same ATC level 4, then import advice.
   - Italy/US switch.
   - A Cypher console.
4. **Surfaces:** CLI (`relate`), MCP (`relate serve --mcp stdio --read-only`) plus our query pack.
5. **README in the format of the best entries:**
   - finding first, then "for judges" in 60 seconds;
   - a table of Relate features (each with the file that uses it);
   - "measured results and limits", data licences, a "not medical advice" notice, and the AI-use statement.
6. **Video** of about 2 minutes, CI that recomputes the numbers, and an independent review before submitting.

## Data licences

- AIFA shortage list and transparency lists: CC BY 4.0.
- Past transparency lists are Internet Archive captures of the official URL.
- openFDA and FDA NDC/Orange Book: CC0 / public domain.
- RxNav: NLM terms (free).
