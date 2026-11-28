"""Italy, step 3: equivalence-group blackouts and their episodes.

Usage: python -I pipeline/it_blackouts.py work/it_snapshots.csv work/it_groups.csv work/

A group is in BLACKOUT on a snapshot date when it has 2+ interchangeable packs
in the transparency list in force that day and every one of them is on the
shortage list. Single-pack groups are reported separately (sole source).
The list in force = the latest list dated on or before the snapshot; snapshots
older than the first list we have use that first list and are flagged.

Outputs (CSV): it_group_days.csv (group x snapshot state), it_episodes.csv,
it_rates.csv (blackout rate by number of holders, per year).
"""
import bisect
import csv
import sys
from collections import Counter, defaultdict
from datetime import date


# Two snapshots further apart than this never count as consecutive: an episode
# is not stretched across a hole in the archive (e.g. Jan-Aug 2026).
MAX_GAP = 35


def d(s):
    return date.fromisoformat(s)


def holder_bucket(n):
    return "1" if n == 1 else "2" if n == 2 else "3-4" if n <= 4 else "5+"


def main():
    snap_path, groups_path, out = sys.argv[1], sys.argv[2], sys.argv[3].rstrip("/\\") + "/"

    short = defaultdict(dict)  # snapshot -> aic -> row
    for r in csv.DictReader(open(snap_path, encoding="utf-8")):
        short[r["snapshot"]][r["aic"]] = r
    snaps = sorted(short)

    lists = defaultdict(lambda: defaultdict(list))  # list_date -> group -> rows
    for r in csv.DictReader(open(groups_path, encoding="utf-8")):
        lists[r["list_date"]][r["group"]].append(r)
    list_dates = sorted(lists)

    def list_for(s):
        i = bisect.bisect_right(list_dates, s) - 1
        return (list_dates[0], True) if i < 0 else (list_dates[i], False)

    day_rows, state = [], {}
    exposure = defaultdict(lambda: defaultdict(set))  # year -> bucket -> groups present
    hit = defaultdict(lambda: defaultdict(set))  # year -> bucket -> groups with a blackout
    for s in snaps:
        ld, approx = list_for(s)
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
                permanent = sum(1 for a in onlist if "definitiv" in short[s][a]["reason"].lower())
                day_rows.append({
                    "snapshot": s, "group": g, "state": kind, "list_date": ld, "approx_list": int(approx),
                    "members": len(aics), "on_list": len(onlist), "holders": len(holders),
                    "substance": members[0]["substance"], "atc": members[0]["atc"], "reference": members[0]["reference"],
                    "flag_si": flags.get("sì", 0) + flags.get("si", 0), "flag_no": flags.get("no", 0),
                    "permanent": permanent,
                })

    with open(out + "it_group_days.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(day_rows[0]))
        w.writeheader()
        w.writerows(day_rows)

    # Episodes: runs of consecutive snapshots in blackout for the same group.
    idx = {s: i for i, s in enumerate(snaps)}
    by_group = defaultdict(list)
    for r in day_rows:
        if r["state"] == "blackout":
            by_group[r["group"]].append(r)
    episodes = []
    for g, rows in by_group.items():
        rows.sort(key=lambda r: r["snapshot"])
        run = [rows[0]]
        for r in rows[1:]:
            if idx[r["snapshot"]] == idx[run[-1]["snapshot"]] + 1 and (d(r["snapshot"]) - d(run[-1]["snapshot"])).days <= MAX_GAP:
                run.append(r)
            else:
                episodes.append(run)
                run = [r]
        episodes.append(run)
    ep_rows = []
    for run in episodes:
        first, last = run[0], run[-1]
        nxt = snaps[idx[last["snapshot"]] + 1] if idx[last["snapshot"]] + 1 < len(snaps) else ""
        ep_rows.append({
            "group": first["group"], "substance": first["substance"], "atc": first["atc"], "reference": first["reference"],
            "members": max(r["members"] for r in run), "holders": max(r["holders"] for r in run),
            "first_snapshot": first["snapshot"], "last_snapshot": last["snapshot"], "ended_by": nxt,
            "snapshots": len(run), "days": (d(last["snapshot"]) - d(first["snapshot"])).days + 1,
            "rows_flag_si": sum(r["flag_si"] for r in run), "rows_flag_no": sum(r["flag_no"] for r in run),
            "approx_list": max(r["approx_list"] for r in run),
            # all_permanent = every pack withdrawn for good: a market exit, not a shortage.
            "composition": ("all_permanent" if first["permanent"] == first["on_list"]
                            else "some_permanent" if first["permanent"] else "all_temporary"),
        })
    ep_rows.sort(key=lambda r: -r["days"])
    with open(out + "it_episodes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(ep_rows[0]))
        w.writeheader()
        w.writerows(ep_rows)

    with open(out + "it_rates.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["year", "holders", "groups", "groups_with_blackout", "rate"])
        for y in sorted(exposure):
            for b in ["1", "2", "3-4", "5+"]:
                n, h = len(exposure[y][b]), len(hit[y][b])
                w.writerow([y, b, n, h, f"{h / n:.4f}" if n else ""])

    print(f"snapshots {len(snaps)} ({snaps[0]}..{snaps[-1]}), lists {len(list_dates)}")
    real = [r for r in ep_rows if r["composition"] != "all_permanent"]
    print(f"blackout episodes {len(ep_rows)} ({len(real)} excluding market exits), groups {len({r['group'] for r in real})}")
    print(f"  >=30 days: {sum(1 for r in real if r['days'] >= 30)}, >=90 days: {sum(1 for r in real if r['days'] >= 90)}, "
          f"composition: {dict(Counter(r['composition'] for r in ep_rows))}")
    tot = Counter(); totn = Counter()
    for y in exposure:
        for b in exposure[y]:
            tot[b] += len(hit[y][b]); totn[b] += len(exposure[y][b])
    for b in ["2", "3-4", "5+"]:
        print(f"  holders {b:>3}: group-years with a blackout {tot[b]}/{totn[b]} = {tot[b] / max(totn[b], 1):.2%}")
    si = sum(r["rows_flag_si"] for r in real); no = sum(r["rows_flag_no"] for r in real)
    print(f"  shortage rows inside blackouts flagged 'Equivalente: Sì' {si} vs 'No' {no}")
    for r in real[:12]:
        print(f"  {r['substance'][:28]:28} {r['atc']:8} members={r['members']} holders={r['holders']} "
              f"{r['first_snapshot']}..{r['last_snapshot']} {r['days']}d ({r['snapshots']} snaps) approx={r['approx_list']}")


if __name__ == "__main__":
    main()
