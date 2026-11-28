# Data sources and how to fetch them

Raw downloads are not committed: the yearly AIFA archives alone are about 350 MB. The tables derived from them are committed in `data/it` and `data/us`. To rebuild from scratch, put the files below in a raw folder and run the pipeline.

## Italy (AIFA, CC BY 4.0)

| Folder | What | URL |
|---|---|---|
| `aifa-archive/` | Yearly ZIPs of the shortage list as published, twice a week, 2018–2025 | `https://www.aifa.gov.it/documents/20142/1864033/archivio_carenze_<YEAR>.zip` |
| `aifa-live/` | Dated copies of the live list (`elenco_YYYYMMDD.csv`); save new ones with `python -I tools/fetch_aifa_live.py <dir>` | `https://www.aifa.gov.it/documents/20142/847339/elenco_medicinali_carenti.csv` (live), plus Internet Archive captures of the same URL for Sep–Nov 2026 |
| `aifa-transparency/` | Transparency (equivalence) lists, `lista_YYYYMMDD.csv` | Current list: `https://www.aifa.gov.it/documents/20142/825643/Lista_farmaci_equivalenti.csv`. Earlier lists are Internet Archive captures of that URL (CDX query: `https://web.archive.org/cdx/search/cdx?url=aifa.gov.it/documents/20142/825643/Lista_farmaci_equivalenti.csv&output=json&collapse=timestamp:6`). Some captures are gzip-compressed; the pipeline handles both |
| `aifa-classi/` | Class A and H lists (every reimbursed pack, with equivalence group code) | `https://www.aifa.gov.it/liste-farmaci-a-h` (the "per principio attivo" CSVs) |

**Quirks handled by `pipeline/it_snapshots.py`:**
- From November 2023 each publication folder holds the list in an old and a new format, plus AIFA's own test files ("prova") and partial lists. For each date we keep the largest full list.
- Header names changed over the years ("Codice AIC" / "AIC", "Equivalente" / "EQUIVALENTI").
- Three folders or files carry a wrong year, e.g. `08_26.01.2023` inside the 2024 archive. The archive's year wins, and the fix is logged.
- Some sheets declare a single column; `reset_dimensions()` reads the real cells.

## United States

| Folder | What | URL |
|---|---|---|
| `us/` | openFDA drug shortages (CC0) | `https://api.fda.gov/download.json` → `drug/shortages` |
| `us/` | FDA NDC Directory (public domain) | `https://www.accessdata.fda.gov/cder/ndctext.zip` |
| `us/` | Orange Book via openFDA (CC0) | `https://api.fda.gov/download.json` → `drug/orangebook` |
| `us/wayback_csv/` | History of FDA's shortage CSV | Internet Archive captures of `https://www.accessdata.fda.gov/scripts/drugshortages/Drugshortages.cfm` |
| `us/rxnav_cache/` | ATC classes per ingredient | NLM RxNav RxClass API, cached; `--no-fetch` re-runs from the cache |

**US definitions** (`pipeline/us_tables.py`):
- **Supply unit:** an application (NDA/ANDA/BLA) within an equivalence group, which is (substances, strength per unit, dosage-form family, route family).
- **Short:** the unit has listed packs and none of them is Available (`--wide`: Limited counts as short).
