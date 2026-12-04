# Safety: what No Substitute says and never says

No Substitute reads public lists (AIFA, FDA). It is a lookup and research tool for pharmacists, prescribers, carers and analysts. It is not a medical device and gives no clinical advice.

## What it says

- **What the official list said on a date:** which packs of an equivalence group were on the shortage list, with AIFA's own reason, the "Equivalente: Sì" flag and the import-authorisation note when AIFA gives one.
- **Whether any other interchangeable pack was off the list that day,** as an answer with the source row and the rule used ("listed tier" or "strict tier").
- **Leads to discuss with a professional:** the same substance in another strength, then the same therapeutic class, always with the same route of administration.

## What it never says

| It never says… | because… | so instead it says… |
|---|---|---|
| "Switch to X" or "X is a substitute" | Only the prescriber and the pharmacist can decide a switch, for that patient | "Leads for a prescriber, not substitutions" |
| "X is in stock" or "X is not in stock" | The lists record official shortages, not what a pharmacy holds | "On the shortage list" / "off the shortage list" |
| "There is no substitute by law" | AIFA's transparency groups cover only class A packs with the same substance, strength, form and pack size | "No other pack is known in this group", in amber, never green |
| A dose, a regimen, or "safe to stop" | That is clinical advice | Nothing |
| "This medicine will be short" | The hold-out and the forecast measure ranking, not certainty | "Groups the graph ranks as most at risk", with the measured hit rate |

## Medicines that need extra care

Some medicines are not switched without the specialist even inside an equivalence group, for example anti-epileptics such as carbamazepine MR (dark on 1 Dec 2026), narrow-therapeutic-index drugs and anticoagulants such as heparin. Above all for these, the app is for knowing the situation, not for choosing.

## How the wording is enforced

- The verdict colours are pinned by `tests/verdict.test.mjs`: "membership unknown" or "no other pack known" is never green.
- Every number in the README is recomputed from the store by `tests/test_numbers.py`.
- The browser console refuses write clauses (CREATE, MERGE, DELETE, SET, REMOVE, DROP, LOAD), and the graph is rebuilt from the published data on every new version. The MCP server runs with `--read-only` at the engine level.
- The app calls no LLM. In the agent path, the agent can only read the graph.

## Data and privacy

The app uses only public, aggregated regulatory data: no patient data and no accounts. The graph lives in the browser's private storage (OPFS) and nothing is sent to a server.
