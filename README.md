# No Substitute

**When a medicine is short and the official list says "an equivalent exists", is one actually on the shelf?**

No Substitute turns ten years of public drug-shortage lists from Italy (AIFA) and the United States (FDA) into one [Relate](https://github.com/relatedb/relate) graph. The graph holds:

- packs;
- equivalence groups, dated;
- companies;
- active substances and the ATC hierarchy;
- every shortage episode.

From it, the project finds the times when **every interchangeable pack of a medicine was short at the same time**.

> Work in progress for the Relate by Neo4j Hackathon (deadline 11 Dec 2026). This README is being written; the numbers below are recomputed by the pipeline and the tests.

## Findings so far

**Italy, 2018 to 27 Nov 2026** (655 official snapshots, twice-weekly):

- **124 blackouts in 83 equivalence groups**: periods in which every interchangeable pack was on AIFA's shortage list at once. 46 of them lasted 90 days or more.
- **97.2%** of the shortage rows during those blackouts still said *"Equivalente: Sì"* (an equivalent exists).
- **Longest blackouts:** heparin calcium 834 days, carbamazepine 200 mg modified-release 796 days, piperacillin 765 days.
- **Groups with no available pack on 27 Nov 2026:** adrenaline 0.5 mg injection, quetiapine 150 mg modified-release, voriconazole, carbamazepine, estradiol + drospirenone.

**United States, May 2024 to 28 Nov 2026** (FDA list, 78 snapshots rebuilt from Internet Archive):

- **32 group blackouts**. Examples: dextrose 50% (136 days), lorazepam injection (114 days), propranolol injection (ongoing).

**More companies, fewer blackouts.** The share of group-years in which the whole group went dark, by number of companies holding its packs:

| | 2 holders | 3-4 holders | 5+ holders |
|---|---|---|---|
| Italy 2022–25 | 7.1% | 3.7% | 0.9% |
| US 2024–26 | 0.55% | 0.24% | 0.00% (0 of 4,418) |

**The graph state predicts blackouts.** Hold-out years 2024 and 2025 were scored with a rule fixed beforehand on 2022–2023. Of the 25 groups the graph flags on 1 January, **16 (2024) and 15 (2025)** went fully dark during the year. A rule based on group size or holder count finds 1–2. See `eval/holdout.py`.

## Pre-registered forecast

`eval/forecast-2026-11-28.json` was frozen on 28 Nov 2026. Its SHA-256 is `931c71ea3e94a4e17f4ac1818b31e17107e41a0ffd26667fcef5f9fa1705b7d5`.

It names the groups dark today and the 25 groups most at risk of going dark on any AIFA list published between 1 and 10 Dec 2026, next to a supplier-count baseline. It will be scored with `python -I eval/preregister.py score …` before the deadline, and the result will be added here whatever it is.

## Not medical advice

This project reads public shortage lists. Whether a patient can switch medicine, strength or form is a decision for the prescriber and the pharmacist.

## Data

- **Italy (AIFA, CC BY 4.0):**
  - shortage-list archives 2018–2025 and the live list;
  - transparency (equivalence) lists 2021–2026: the past ones are Internet Archive captures of AIFA's official URL;
  - class A/H lists.
- **United States:**
  - openFDA drug shortages, NDC Directory and Orange Book (CC0 / public domain);
  - FDA shortage history from Internet Archive captures;
  - ATC classes from NLM RxNav.

MIT © 2026 Hoken Tech S.R.L. (code). Data under the licences above.
