"""Pre-registered forecast, frozen before the outcome exists.

Usage:
  freeze: python -I eval/preregister.py freeze work/ eval/forecast-2026-11-28.json
  score:  python -I eval/preregister.py score  eval/forecast-2026-11-28.json <live_dir> <from> <to>

Freeze ranks every multi-pack equivalence group by the same "graph" rule as the
hold-out test (share of its packs short on the latest snapshot, then fewer
holders) and writes:
  - persist: groups in blackout today, predicted to still be in blackout on
    every AIFA list published in the scoring window;
  - new:     the 25 highest-risk groups NOT in blackout today, predicted to
    have at least one fully-dark list in the window;
  - baseline_new: the 25 groups a supplier-count rule (fewest holders) picks.
The file's SHA-256 is printed; it goes in the README and a commit before the
window opens, so the forecast cannot be edited after the fact.

Score reads the AIFA lists saved in <live_dir> (elenco_YYYYMMDD.csv, the dated
copies of AIFA's live list) with dates in [from, to] and reports hits.

The forecast of 2026-11-28 was frozen under the first rule for "short": every
row on the list, including shortages announced for a later start date. The
pipeline now counts a row only once its shortage has started
(pipeline/it_rules.py). Score reports the registered rule first (that is the
pre-registered result) and the current rule second, for comparison. The frozen
file is never rewritten.
"""
import bisect
import csv
import datetime as dt
import hashlib
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

TOP_K = 25


def latest_state(work):
    snaps = defaultdict(set)
    for r in csv.DictReader(open(f"{work}/it_snapshots.csv", encoding="utf-8")):
        snaps[r["snapshot"]].add(r["aic"])
    last = max(snaps)
    lists = defaultdict(lambda: defaultdict(list))
    for r in csv.DictReader(open(f"{work}/it_groups.csv", encoding="utf-8")):
        lists[r["list_date"]][r["group"]].append(r)
    ld = sorted(lists)
    li = ld[bisect.bisect_right(ld, last) - 1]
    return last, li, snaps[last], lists[li]


def freeze(work, out):
    last, li, short, groups = latest_state(work)
    rows = []
    for g, members in groups.items():
        aics = sorted({m["aic"] for m in members})
        if len(aics) < 2:
            continue
        holders = len({m["holder"] for m in members})
        frac = sum(1 for a in aics if a in short) / len(aics)
        rows.append({"group": g, "substance": members[0]["substance"], "reference": members[0]["reference"],
                     "packs": aics, "holders": holders, "short_frac": round(frac, 3)})
    dark = [r for r in rows if r["short_frac"] == 1]
    rest = [r for r in rows if r["short_frac"] < 1]
    new = sorted(rest, key=lambda r: (-r["short_frac"], r["holders"], r["group"]))[:TOP_K]
    base = sorted(rest, key=lambda r: (r["holders"], -len(r["packs"]), r["group"]))[:TOP_K]
    doc = {
        "frozen_on": "2026-11-28",
        "state_from_snapshot": last,
        "equivalence_list": li,
        "rule": "graph: share of the group's packs on the shortage list, then fewer holders (same rule as eval/holdout.py)",
        "window": "every AIFA shortage list published from 2026-12-01 to 2026-12-10 inclusive",
        "persist": [{k: r[k] for k in ("group", "substance", "reference", "holders", "packs")} for r in dark],
        "new": [{k: r[k] for k in ("group", "substance", "reference", "holders", "short_frac", "packs")} for r in new],
        "baseline_new": [{k: r[k] for k in ("group", "substance", "reference", "holders", "short_frac", "packs")} for r in base],
    }
    data = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    Path(out).write_bytes(data)
    print(f"{out}: {len(dark)} groups dark now, {len(new)} new-risk picks, {len(base)} baseline picks")
    print("sha256", hashlib.sha256(data).hexdigest())


def read_live(path, list_date=None):
    """AICs on a saved AIFA list. With list_date, only shortages started on or before it (current rule)."""
    text = Path(path).read_bytes().decode("cp1252", errors="replace")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    hi = next(i for i, r in enumerate(rows) if any(c.strip().lower() == "codice aic" for c in r))
    head = [c.strip().lower() for c in rows[hi]]
    ai, si = head.index("codice aic"), head.index("data inizio")
    out = set()
    for r in rows[hi + 1:]:
        if len(r) <= ai or not r[ai].strip():
            continue
        if list_date and len(r) > si:
            m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", r[si])
            if m and dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat() > list_date:
                continue
        out.add(re.sub(r"\D", "", r[ai]).zfill(9)[-9:])
    return out


def score(forecast, live_dir, start, end):
    doc = json.loads(Path(forecast).read_text(encoding="utf-8"))
    paths = {}
    for p in sorted(Path(live_dir).glob("elenco_*.csv")):
        iso = "-".join(re.search(r"(\d{4})(\d{2})(\d{2})", p.name).groups())
        if start <= iso <= end:
            paths[iso] = p
    if not paths:
        raise SystemExit("no AIFA lists in the window yet")
    print(f"lists in window: {sorted(paths)}")
    for label, current in (("registered rule (every row on the list)", False),
                           ("current rule (started shortages only)", True)):
        lists = {d: read_live(p, d if current else None) for d, p in paths.items()}
        dark = lambda g: [d for d, s in lists.items() if set(g["packs"]) <= s]
        persist = sum(1 for g in doc["persist"] if len(dark(g)) == len(lists))
        new_hits = [g["group"] for g in doc["new"] if dark(g)]
        base_hits = [g["group"] for g in doc["baseline_new"] if dark(g)]
        print(f"{label}:")
        print(f"  persist: {persist}/{len(doc['persist'])} still dark on every list")
        print(f"  new (graph rule): {len(new_hits)}/{len(doc['new'])} went fully dark: {new_hits}")
        print(f"  new (baseline: fewest holders): {len(base_hits)}/{len(doc['baseline_new'])}: {base_hits}")


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        freeze(sys.argv[2], sys.argv[3])
    else:
        score(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
