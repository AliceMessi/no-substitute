"""Hold-out test: can the graph state on 1 January predict which equivalence
groups will black out (every interchangeable pack short at once) during the year?

Usage: python -I eval/holdout.py work/ data/it/ eval/holdout_it.json

For every group-year we take the transparency list in force on the first
snapshot of the year and compute, from the state on that day only:
  packs        number of interchangeable packs in the group
  holders      number of distinct companies holding them
  short_frac   share of those packs already on the shortage list that day
               (started shortages only, as in the pipeline: pipeline/it_rules.py)
Target: a blackout episode (not a market exit) overlapping the year.

Three fixed scoring rules; no parameter is fitted on any year:
  size     fewer packs = riskier                      (baseline: "small groups are fragile")
  holders  fewer holders = riskier                    (supplier concentration)
  graph    short_frac first, then fewer holders       (graph state at a date)
Metrics: ROC AUC and precision among the 25 highest-risk groups, per year, on
all groups and on "new only" groups (not already in blackout on day one: the
honest prediction task, and the main result).
Years 2022-2023 are reported as "development", 2024-2025 as "hold-out". 2021 is
skipped: its first snapshot predates the first equivalence list we have.
"""
import bisect
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from it_rules import started  # noqa: E402

TOP_K = 25


def auc(scores, labels):
    """Probability that a random positive outranks a random negative (ties count half)."""
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    if not pos or not neg:
        return None
    pairs = sorted([(s, 1) for s in pos] + [(s, 0) for s in neg])
    # rank-sum with tie handling
    rank, i, rsum = 1, 0, 0.0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg = (rank + rank + (j - i) - 1) / 2
        rsum += avg * sum(1 for k in range(i, j) if pairs[k][1])
        rank += j - i
        i = j
    return (rsum - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def precision_at_k(scores, labels, k=TOP_K):
    order = sorted(range(len(scores)), key=lambda i: -scores[i])[:k]
    return sum(labels[i] for i in order) / k


def main():
    work, tables, out = sys.argv[1], sys.argv[2], sys.argv[3]
    snaps = defaultdict(set)
    for r in csv.DictReader(open(f"{work}/it_snapshots.csv", encoding="utf-8")):
        if started(r):
            snaps[r["snapshot"]].add(r["aic"])
        else:
            snaps[r["snapshot"]]  # the snapshot exists even if every row on it is a future shortage
    snap_dates = sorted(snaps)
    lists = defaultdict(lambda: defaultdict(list))
    for r in csv.DictReader(open(f"{work}/it_groups.csv", encoding="utf-8")):
        lists[r["list_date"]][r["group"]].append(r)
    list_dates = sorted(lists)
    episodes = [e for e in csv.DictReader(open(f"{tables}/blackouts.csv", encoding="utf-8")) if e["composition"] != "all_permanent"]

    results = {"method": __doc__.strip(), "years": {}}
    for year in range(2021, 2026):
        first = next(s for s in snap_dates if s >= f"{year}-01-01")
        li = bisect.bisect_right(list_dates, first) - 1
        if li < 0:
            continue
        groups = lists[list_dates[li]]
        rows = []
        for g, members in groups.items():
            aics = {m["aic"] for m in members}
            if len(aics) < 2:
                continue
            holders = len({m["holder"] for m in members})
            short_frac = sum(1 for a in aics if a in snaps[first]) / len(aics)
            hit = any(e["group"] == g and e["first_snapshot"] <= f"{year}-12-31" and e["last_snapshot"] >= f"{year}-01-01"
                      for e in episodes)
            # an episode already running on day one is "known"; we score the year's NEW risk too
            running = any(e["group"] == g and e["first_snapshot"] <= first <= e["last_snapshot"] for e in episodes)
            rows.append({"group": g, "packs": len(aics), "holders": holders, "short_frac": short_frac, "hit": hit, "running": running})
        labels = [r["hit"] for r in rows]
        scores = {
            "size": [-r["packs"] for r in rows],
            "holders": [-r["holders"] for r in rows],
            "graph": [r["short_frac"] * 100 - r["holders"] * 0.01 for r in rows],
        }
        # the same, excluding groups already in blackout on day one (pure prediction)
        fresh = [i for i, r in enumerate(rows) if not r["running"]]
        y = {"first_snapshot": first, "list": list_dates[li], "groups": len(rows), "positives": sum(labels),
             "new_positives": sum(labels[i] for i in fresh)}
        for name, sc in scores.items():
            y[name] = {
                "auc": round(auc(sc, labels), 3),
                f"precision@{TOP_K}": round(precision_at_k(sc, labels), 2),
                "auc_new_only": round(auc([sc[i] for i in fresh], [labels[i] for i in fresh]) or 0, 3),
                f"precision@{TOP_K}_new_only": round(precision_at_k([sc[i] for i in fresh], [labels[i] for i in fresh]), 2),
            }
        y["split"] = "hold-out" if year >= 2024 else "development"
        results["years"][year] = y
        print(f"{year} [{y['split']}] groups={y['groups']} blackout-years={y['positives']} (new {y['new_positives']})")
        for name in scores:
            m = y[name]
            print(f"   {name:8} AUC {m['auc']:.3f}  P@{TOP_K} {m[f'precision@{TOP_K}']:.2f}  | new only: AUC {m['auc_new_only']:.3f}  P@{TOP_K} {m[f'precision@{TOP_K}_new_only']:.2f}")
    json.dump(results, open(out, "w", encoding="utf-8"), indent=2)


if __name__ == "__main__":
    main()
