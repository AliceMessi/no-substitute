"""Italy, step 3: equivalence-group blackouts and their episodes.

Usage: python -I pipeline/it_blackouts.py work/it_snapshots.csv work/it_groups.csv work/

A group is in BLACKOUT on a snapshot date when it has 2+ interchangeable packs
in the transparency list in force that day and every one of them is on the
shortage list with a shortage that has already started (pipeline/it_rules.py:
AIFA also lists shortages announced for a later date; those do not count).
Single-pack groups are reported separately (sole source).
The list in force = the latest list dated on or before the snapshot; snapshots
older than the first list we have use that first list and are flagged.

Two tiers:
  listed  every interchangeable pack is on the shortage list (the main count);
  strict  ... and none of them is only rationed, intermittent or in reduced
          availability (it_rules.SOFT_RE): no stock at all is announced.

Outputs (CSV): it_group_days.csv (group x snapshot state), it_episodes.csv
(listed tier), it_episodes_strict.csv (strict tier), it_rates.csv (blackout
rate by number of holders, per year).
"""
import csv
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from it_rules import MAX_GAP, PERM_RE, SOFT_RE, list_for, started  # noqa: E402


def d(s):
    return date.fromisoformat(s)


def holder_bucket(n):
    return "1" if n == 1 else "2" if n == 2 else "3-4" if n <= 4 else "5+"


def episodes_of(day_rows, snaps):
    """Runs of consecutive snapshots (no gap over MAX_GAP days) for the same group."""
    idx = {s: i for i, s in enumerate(snaps)}
    by_group = defaultdict(list)
    for r in day_rows:
        by_group[r["group"]].append(r)
    runs = []
    for g, rows in by_group.items():
        rows.sort(key=lambda r: r["snapshot"])
        run = [rows[0]]
        for r in rows[1:]:
            if idx[r["snapshot"]] == idx[run[-1]["snapshot"]] + 1 and (d(r["snapshot"]) - d(run[-1]["snapshot"])).days <= MAX_GAP:
                run.append(r)
            else:
                runs.append(run)
                run = [r]
        runs.append(run)
    out = []
    for run in runs:
        first, last = run[0], run[-1]
        nxt = snaps[idx[last["snapshot"]] + 1] if idx[last["snapshot"]] + 1 < len(snaps) else ""
        out.append({
            "group": first["group"], "substance": first["substance"], "atc": first["atc"], "reference": first["reference"],
            "members": max(r["members"] for r in run), "holders": max(r["holders"] for r in run),
            "first_snapshot": first["snapshot"], "last_snapshot": last["snapshot"], "ended_by": nxt,
            "snapshots": len(run), "days": (d(last["snapshot"]) - d(first["snapshot"])).days + 1,
            "rows_flag_si": sum(r["flag_si"] for r in run), "rows_flag_no": sum(r["flag_no"] for r in run),
            "approx_list": max(r["approx_list"] for r in run),
            # all_permanent = every pack withdrawn for good on every snapshot of the run: a market exit, not a
            # shortage. Read on every snapshot, not only the first one.
            "composition": ("all_permanent" if all(r["permanent"] == r["on_list"] for r in run)
                            else "some_permanent" if any(r["permanent"] for r in run) else "all_temporary"),
        })
    out.sort(key=lambda r: (-r["days"], r["group"], r["first_snapshot"]))
    return out


EPISODE_FIELDS = ["group", "substance", "atc", "reference", "members", "holders", "first_snapshot", "last_snapshot",
                  "ended_by", "snapshots", "days", "rows_flag_si", "rows_flag_no", "approx_list", "composition"]


def write_csv(path, rows, fields=None):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields or list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    snap_path, groups_path, out = sys.argv[1], sys.argv[2], sys.argv[3].rstrip("/\\") + "/"

    short = defaultdict(dict)  # snapshot -> aic -> row (started shortages only)
    all_snaps, rows_total, rows_future = set(), 0, 0
    for r in csv.DictReader(open(snap_path, encoding="utf-8")):
        all_snaps.add(r["snapshot"])
        rows_total += 1
        if started(r):
            short[r["snapshot"]][r["aic"]] = r
        else:
            rows_future += 1
    snaps = sorted(all_snaps)

    lists = defaultdict(lambda: defaultdict(list))  # list_date -> group -> rows
    for r in csv.DictReader(open(groups_path, encoding="utf-8")):
        lists[r["list_date"]][r["group"]].append(r)
    list_dates = sorted(lists)

    day_rows = []
    exposure = defaultdict(lambda: defaultdict(set))  # year -> bucket -> groups present
    hit = defaultdict(lambda: defaultdict(set))  # year -> bucket -> groups with a blackout
    for s in snaps:
        ld, approx = list_for(list_dates, s)
        for g, members in lists[ld].items():
            aics = {m["aic"] for m in members}
            holders = {m["holder"] for m in members}
            onlist = [a for a in aics if a in short[s]]
            if len(aics) < 2:
                kind = "sole_source_out" if onlist else "ok"
            else:
                kind = "blackout" if len(onlist) == len(aics) else ("partial" if onlist else "ok")
            b = holder_bucket(len(holders))
            if len(aics) >= 2:
                exposure[s[:4]][b].add(g)
                if kind == "blackout":
                    hit[s[:4]][b].add(g)
            if kind in ("blackout", "partial", "sole_source_out"):
                flags = Counter(short[s][a]["equivalent"].strip().lower()[:2] for a in onlist)
                day_rows.append({
                    "snapshot": s, "group": g, "state": kind, "list_date": ld, "approx_list": int(approx),
                    "members": len(aics), "on_list": len(onlist), "holders": len(holders),
                    "substance": members[0]["substance"], "atc": members[0]["atc"], "reference": members[0]["reference"],
                    "flag_si": flags.get("sì", 0) + flags.get("si", 0), "flag_no": flags.get("no", 0),
                    "permanent": sum(1 for a in onlist if PERM_RE.search(short[s][a]["reason"])),
                    "soft": sum(1 for a in onlist if SOFT_RE.search(short[s][a]["reason"])),
                })

    write_csv(out + "it_group_days.csv", day_rows)

    dark = [r for r in day_rows if r["state"] == "blackout"]
    ep_rows = episodes_of(dark, snaps)
    strict_rows = episodes_of([r for r in dark if r["soft"] == 0], snaps)
    write_csv(out + "it_episodes.csv", ep_rows, EPISODE_FIELDS)
    write_csv(out + "it_episodes_strict.csv", strict_rows, EPISODE_FIELDS)

    with open(out + "it_rates.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["year", "holders", "groups", "groups_with_blackout", "rate"])
        for y in sorted(exposure):
            for b in ["1", "2", "3-4", "5+"]:
                n, h = len(exposure[y][b]), len(hit[y][b])
                w.writerow([y, b, n, h, f"{h / n:.4f}" if n else ""])

    print(f"snapshots {len(snaps)} ({snaps[0]}..{snaps[-1]}), lists {len(list_dates)}")
    print(f"shortage rows {rows_total}; not started yet on their snapshot (left out) {rows_future} = {rows_future / rows_total:.1%}")
    for label, eps in (("listed", ep_rows), ("strict", strict_rows)):
        real = [r for r in eps if r["composition"] != "all_permanent"]
        si = sum(r["rows_flag_si"] for r in real)
        no = sum(r["rows_flag_no"] for r in real)
        print(f"{label}: blackout episodes {len(eps)} ({len(real)} excluding market exits), groups {len({r['group'] for r in real})}; "
              f">=90 days {sum(1 for r in real if r['days'] >= 90)}; 'Equivalente: Sì' {si} vs 'No' {no}; "
              f"composition {dict(Counter(r['composition'] for r in eps))}")
    tot, totn = Counter(), Counter()
    for y in exposure:
        for b in exposure[y]:
            tot[b] += len(hit[y][b])
            totn[b] += len(exposure[y][b])
    for b in ["2", "3-4", "5+"]:
        print(f"  holders {b:>3}: group-years with a blackout {tot[b]}/{totn[b]} = {tot[b] / max(totn[b], 1):.2%}")
    for r in [r for r in ep_rows if r["composition"] != "all_permanent"][:12]:
        print(f"  {r['substance'][:28]:28} {r['atc']:8} members={r['members']} holders={r['holders']} "
              f"{r['first_snapshot']}..{r['last_snapshot']} {r['days']}d ({r['snapshots']} snaps) approx={r['approx_list']}")


if __name__ == "__main__":
    main()
