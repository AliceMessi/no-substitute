"""Italy, step 4: graph tables (CSV) from the snapshots, groups and episodes.

Usage: python -I pipeline/it_tables.py work/ data/it/ [class_lists_dir]

class_lists_dir holds AIFA's lists of every reimbursed pack (class A and H,
"Liste farmaci A-H", CC BY 4.0). They complete the pack universe (brands and
hospital packs that were never short) and give hospital equivalence groups,
as of the list date only.

Writes:
  packs.csv         aic, name, holder, substance, atc, form, class
  shortages.csv     one row per pack shortage episode (consecutive snapshots on the list)
  memberships.csv   aic, group, from, to, source: one row per interval in which the pack is in the group
                    on the list in force (see membership_intervals); class-list rows are known on one date only
  groups.csv        group, substance, atc, reference
  blackouts.csv     group blackout episodes, listed tier (from it_episodes.csv)
  blackouts_strict.csv  strict tier: no pack even rationed (from it_episodes_strict.csv)
  snapshots.csv     the publication dates we have (needed to read "consecutive")
"""
import csv
import io
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from it_rules import MAX_GAP, started  # noqa: E402

IMPORT_RE = re.compile(r"importazion|importat|confezioni estere|analogo autorizzato all.estero", re.I)


def membership_intervals(dates_of, list_dates, first_snapshot, open_end):
    """(aic, group) -> list of [from, to, source] intervals, read as "the list in force".

    A list is in force from its date to the day before the next list. A pack is in
    a group from the first list that has it to the day before the first list that
    drops it (no slack). While it is still on the newest list, `to` is open_end.
    Before the first list we have (Oct 2021) the pipeline uses that first list
    (it_rules.list_for), so its memberships are extended back to the first
    snapshot in a separate interval marked source = "transparency_backfill".
    """
    pos = {d: i for i, d in enumerate(list_dates)}
    out = {}
    for key, ds in dates_of.items():
        ii = sorted({pos[d] for d in ds})
        runs, run = [], [ii[0]]
        for i in ii[1:]:
            if i == run[-1] + 1:
                run.append(i)
            else:
                runs.append(run)
                run = [i]
        runs.append(run)
        rows = []
        for run in runs:
            start = list_dates[run[0]]
            nxt = run[-1] + 1
            end = (date.fromisoformat(list_dates[nxt]) - timedelta(days=1)).isoformat() if nxt < len(list_dates) else open_end
            if run[0] == 0 and first_snapshot < start:
                rows.append([first_snapshot, (date.fromisoformat(start) - timedelta(days=1)).isoformat(), "transparency_backfill"])
            rows.append([start, end, "transparency"])
        out[key] = rows
    return out


def read_class_lists(folder):
    """Yield dicts from AIFA class A/H lists ('per principio attivo' editions)."""
    for cp in sorted(Path(folder).glob("Classe-*_per_principio-attivo_*.csv")):
        cls = cp.name.split("_")[0].replace("Classe-", "")
        m = re.search(r"(\d{2})-(\d{2})-(\d{4})", cp.name)
        as_of = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
        rows = list(csv.reader(io.StringIO(cp.read_bytes().decode("cp1252", errors="replace")), delimiter=";"))
        head = [re.sub(r"\s+", " ", c).strip().lower() for c in rows[0]]

        def col(name):
            return next(i for i, c in enumerate(head) if name in c)

        i_sub, i_pack, i_hold = col("principio attivo"), col("denominazione"), col("titolare")
        # exact match: "titolare aic" also contains "aic"
        i_aic = next(i for i, c in enumerate(head) if c in ("aic", "codice aic"))
        i_grp = col("gruppo equivalenza")
        for r in rows[1:]:
            if len(r) <= max(i_aic, i_grp):
                continue
            aic = re.sub(r"\D", "", r[i_aic]).zfill(9)[-9:]
            if not re.fullmatch(r"\d{9}", aic) or aic == "000000000":
                continue
            yield {"aic": aic, "class": cls, "as_of": as_of, "substance": r[i_sub].strip(), "name": r[i_pack].strip(),
                   "holder": r[i_hold].strip(), "group": r[i_grp].strip()}


def main():
    work, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)

    packs = {}
    on_list = defaultdict(dict)  # aic -> snapshot -> row
    all_snaps = set()
    for r in csv.DictReader(open(work / "it_snapshots.csv", encoding="utf-8")):
        all_snaps.add(r["snapshot"])
        packs[r["aic"]] = dict(r)  # last seen wins (newest data)
        if started(r):  # announced shortages that have not started yet are not shortages (it_rules.started)
            on_list[r["aic"]][r["snapshot"]] = r
    snaps = sorted(all_snaps)
    idx = {s: i for i, s in enumerate(snaps)}

    groups, members, list_dates = {}, defaultdict(list), set()
    for r in csv.DictReader(open(work / "it_groups.csv", encoding="utf-8")):
        groups[r["group"]] = {"substance": r["substance"], "atc": r["atc"], "reference": r["reference"]}
        members[(r["aic"], r["group"])].append(r["list_date"])
        list_dates.add(r["list_date"])
        if r["aic"] not in packs:
            packs[r["aic"]] = {"name": r["product"], "holder": r["holder"], "substance": r["substance"],
                               "atc": r["atc"], "form": r["pack"], "class": ""}

    class_members = []
    if len(sys.argv) > 3:
        added = 0
        for r in read_class_lists(sys.argv[3]):
            if r["aic"] not in packs:
                packs[r["aic"]] = {"name": r["name"], "holder": r["holder"], "substance": r["substance"],
                                   "atc": "", "form": r["name"], "class": r["class"]}
                added += 1
            elif not packs[r["aic"]].get("class"):
                packs[r["aic"]]["class"] = r["class"]
            if r["group"]:
                class_members.append(r)
        print(f"class lists: {added} packs added, {len(class_members)} group rows")

    # ATC for packs that lack one: the most common ATC among packs with the same substance.
    by_sub = defaultdict(Counter)
    for r in packs.values():
        if (r.get("atc") or "").strip():
            by_sub[(r.get("substance") or "").strip().lower()][r["atc"].strip().upper()] += 1
    filled = 0
    for r in packs.values():
        if not (r.get("atc") or "").strip():
            c = by_sub.get((r.get("substance") or "").strip().lower())
            if c:
                r["atc"] = c.most_common(1)[0][0]
                filled += 1
    print(f"ATC filled from substance for {filled} packs")

    with open(out / "snapshots.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["snapshot"])
        w.writerows([[s] for s in snaps])

    with open(out / "packs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["aic", "name", "holder", "substance", "atc", "form", "class"])
        for aic, r in sorted(packs.items()):
            w.writerow([aic, r["name"], (r.get("holder") or "").strip().upper(), r.get("substance", ""),
                        (r.get("atc") or "").strip().upper(), r.get("form", ""), r.get("class", "")])

    n_ep = 0
    with open(out / "shortages.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["aic", "first_snapshot", "last_snapshot", "snapshots", "declared_start", "reason",
                    "equivalent_flag", "import_advice", "advice"])
        for aic, days in on_list.items():
            ss = sorted(days)
            run = [ss[0]]
            for s in ss[1:] + [None]:
                if s is not None and idx[s] == idx[run[-1]] + 1 and (date.fromisoformat(s) - date.fromisoformat(run[-1])).days <= MAX_GAP:
                    run.append(s)
                    continue
                rows = [days[x] for x in run]
                reason = Counter(r["reason"] for r in rows).most_common(1)[0][0]
                flag = Counter(r["equivalent"].strip().lower()[:2] for r in rows).most_common(1)[0][0]
                advice = " ".join(sorted({r["advice"] for r in rows if r["advice"]}))
                w.writerow([aic, run[0], run[-1], len(run), min((r["start"] for r in rows if r["start"]), default=""),
                            reason, "si" if flag in ("sì", "si") else "no" if flag == "no" else "",
                            int(bool(IMPORT_RE.search(advice))), rows[-1]["advice"][:400]])
                n_ep += 1
                if s is not None:
                    run = [s]

    list_dates = sorted(list_dates)
    open_end = max(snaps[-1], list_dates[-1])
    intervals = membership_intervals(members, list_dates, snaps[0], open_end)
    n_rows = 0
    with open(out / "memberships.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["aic", "group", "from", "to", "source"])
        for (aic, g), rows in sorted(intervals.items()):
            for fr, to, source in rows:
                w.writerow([aic, g, fr, to, source])
                n_rows += 1
        seen = set(members)
        for r in class_members:
            key = (r["aic"], r["group"])
            if key in seen:
                continue
            seen.add(key)
            w.writerow([r["aic"], r["group"], r["as_of"], r["as_of"], f"class_{r['class']}"])
            n_rows += 1
            if r["group"] not in groups:
                groups[r["group"]] = {"substance": r["substance"], "atc": packs[r["aic"]].get("atc", ""), "reference": ""}

    with open(out / "groups.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group", "substance", "atc", "reference"])
        for g, r in sorted(groups.items()):
            w.writerow([g, r["substance"], (r["atc"] or "").strip().upper(), r["reference"]])

    for name, target in (("it_episodes.csv", "blackouts.csv"), ("it_episodes_strict.csv", "blackouts_strict.csv")):
        reader = csv.DictReader(open(work / name, encoding="utf-8"))
        src = list(reader)
        with open(out / target, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=reader.fieldnames)
            w.writeheader()
            w.writerows(src)
        print(f"{target}: {len(src)} episodes")

    print(f"snapshots {len(snaps)}, packs {len(packs)}, shortage episodes {n_ep}, groups {len(groups)}, "
          f"membership intervals {n_rows}")


if __name__ == "__main__":
    main()
