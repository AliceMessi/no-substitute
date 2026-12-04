"""Rules that the review of 28 Nov 2026 found broken, pinned. No pytest needed:

    python -I tests/test_rules.py [data/it]

A1  A shortage counts only once it has started (start <= snapshot): a group whose
    last pack is only announced as short for a later date is not in blackout.
A7  Group membership = the transparency list in force that day: one interval per
    stretch of lists, to = the day before the list that drops the pack, no slack;
    before the first list the first list is used, in an interval marked as backfill.
    The tables agree with the Blackout episodes on every group-snapshot.
B6  "permanente" counts as withdrawn for good, on every snapshot of an episode.
"""
import csv
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import it_rules  # noqa: E402
import it_tables  # noqa: E402

IT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "it"
SNAP_COLS = ["snapshot", "aic", "name", "substance", "form", "holder", "start", "end",
             "equivalent", "reason", "advice", "note", "class", "atc"]
GROUP_COLS = ["list_date", "group", "aic", "product", "pack", "holder", "atc", "substance", "reference"]


def read(name, folder=IT):
    return list(csv.DictReader(open(folder / name, encoding="utf-8")))


# ---------------------------------------------------------------- A1
def test_started_rule():
    row = lambda start: {"snapshot": "2024-03-01", "start": start}
    assert it_rules.started(row("2024-02-10"))
    assert it_rules.started(row("2024-03-01")), "starting on the snapshot day counts"
    assert it_rules.started(row("")), "an unknown start counts as started"
    assert not it_rules.started(row("2024-03-15")), "announced for later: not short yet"


def run_blackouts(snap_rows, group_rows):
    """Run pipeline/it_blackouts.py on a tiny synthetic input; return its listed and strict episodes."""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for name, cols, rows in (("s.csv", SNAP_COLS, snap_rows), ("g.csv", GROUP_COLS, group_rows)):
            with open(t / name, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                for r in rows:
                    w.writerow({c: r.get(c, "") for c in cols})
        subprocess.run([sys.executable, "-X", "utf8", "-I", str(ROOT / "pipeline" / "it_blackouts.py"),
                        str(t / "s.csv"), str(t / "g.csv"), str(t) + "/"], check=True, capture_output=True)
        return read("it_episodes.csv", t), read("it_episodes_strict.csv", t)


def test_future_start_is_not_a_blackout():
    groups = [{"list_date": "2024-01-01", "group": "G1", "aic": a, "holder": h, "substance": "X", "reference": "X 10 mg"}
              for a, h in (("000000001", "A"), ("000000002", "B"))]
    snaps = []
    for s in ("2024-03-01", "2024-03-05", "2024-03-08"):
        snaps.append({"snapshot": s, "aic": "000000001", "start": "2024-02-01", "equivalent": "Sì", "reason": "Problemi produttivi"})
        # the second pack is listed on every snapshot, but its shortage starts on 2024-03-05
        snaps.append({"snapshot": s, "aic": "000000002", "start": "2024-03-05", "equivalent": "Sì",
                      "reason": "Problemi produttivi: distribuzione contingentata" if s == "2024-03-08" else "Elevata richiesta"})
    listed, strict = run_blackouts(snaps, groups)
    assert [(e["first_snapshot"], e["last_snapshot"]) for e in listed] == [("2024-03-05", "2024-03-08")], listed
    # strict tier: on 2024-03-08 one pack is only rationed
    assert [(e["first_snapshot"], e["last_snapshot"]) for e in strict] == [("2024-03-05", "2024-03-05")], strict


def test_permanente_is_a_market_exit():
    groups = [{"list_date": "2024-01-01", "group": "G1", "aic": a, "holder": a, "substance": "X"} for a in ("000000001", "000000002")]
    snaps = [{"snapshot": s, "aic": a, "start": "2024-01-01", "reason": r}
             for s in ("2024-03-01", "2024-03-05")
             for a, r in (("000000001", "Cessata commercializzazione permanente"),
                          ("000000002", "Cessata commercializzazione definitiva"))]
    listed, _ = run_blackouts(snaps, groups)
    assert [e["composition"] for e in listed] == ["all_permanent"], listed


def test_no_blackout_day_rests_on_an_unstarted_shortage():
    """On real data: no snapshot of a Blackout episode has a member pack whose row on that snapshot announces a
    later start. Needs work/it_snapshots.csv (built by pipeline/run_italy.sh, not committed); skipped without it."""
    work = ROOT / "work" / "it_snapshots.csv"
    if not work.exists():
        print("skip test_no_blackout_day_rests_on_an_unstarted_shortage (no work/it_snapshots.csv)")
        return
    snaps = [r["snapshot"] for r in read("snapshots.csv")]
    members = defaultdict(list)
    for m in read("memberships.csv"):
        members[m["group"]].append(m)
    need = set()  # (snapshot, aic) pairs inside blackout episodes
    for e in read("blackouts.csv"):
        for s in snaps:
            if e["first_snapshot"] <= s <= e["last_snapshot"]:
                need |= {(s, m["aic"]) for m in members[e["group"]] if m["from"] <= s <= m["to"]}
    seen, future = set(), []
    for r in csv.DictReader(open(work, encoding="utf-8")):
        k = (r["snapshot"], r["aic"])
        if k in need:
            if it_rules.started(r):
                seen.add(k)
            else:
                future.append(k)
    assert not (set(future) - seen), sorted(set(future) - seen)[:5]
    assert seen == need, f"{len(need - seen)} pack-days of blackouts are not on the list: {sorted(need - seen)[:5]}"


# ---------------------------------------------------------------- A7
def test_membership_intervals():
    lists = ["2021-10-19", "2022-03-02", "2022-04-19", "2022-08-03"]
    got = it_tables.membership_intervals(
        {("P1", "G"): ["2021-10-19", "2022-03-02", "2022-08-03"],  # dropped by the 2022-04-19 list, back in 2022-08-03
         ("P2", "G"): ["2022-03-02"]},
        lists, "2018-01-17", "2026-12-01")
    assert got[("P1", "G")] == [["2018-01-17", "2021-10-18", "transparency_backfill"],
                                ["2021-10-19", "2022-04-18", "transparency"],
                                ["2022-08-03", "2026-12-01", "transparency"]], got
    assert got[("P2", "G")] == [["2022-03-02", "2022-04-18", "transparency"]], got


def test_memberships_do_not_overlap():
    by = defaultdict(list)
    for m in read("memberships.csv"):
        assert m["from"] <= m["to"], m
        by[(m["aic"], m["group"])].append((m["from"], m["to"]))
    for k, iv in by.items():
        iv.sort()
        for (a0, a1), (b0, b1) in zip(iv, iv[1:]):
            assert a1 < b0, (k, iv)


def test_tables_agree_with_blackouts():
    """Recompute 'every pack of the group on the list' on every group-snapshot from memberships.csv and
    shortages.csv, exactly as the app does (membership valid on D: from <= D <= to; short: first <= D <= last),
    and compare with the Blackout episodes. The review found 268 disagreements with the old 45-day slack."""
    snaps = [r["snapshot"] for r in read("snapshots.csv")]
    short = defaultdict(list)
    for r in read("shortages.csv"):
        short[r["aic"]].append((r["first_snapshot"], r["last_snapshot"]))
    members = defaultdict(list)
    for m in read("memberships.csv"):
        members[m["group"]].append(m)
    dark_days = defaultdict(set)
    for e in read("blackouts.csv"):
        for s in snaps:
            if e["first_snapshot"] <= s <= e["last_snapshot"]:
                dark_days[e["group"]].add(s)
    bad = []
    for g, ms in members.items():
        for s in snaps:
            on = {m["aic"] for m in ms if m["from"] <= s <= m["to"]}
            dark = len(on) >= 2 and all(any(a <= s <= z for a, z in short[x]) for x in on)
            if dark != (s in dark_days[g]):
                bad.append((g, s, dark))
    assert not bad, f"{len(bad)} group-snapshots disagree, e.g. {bad[:5]}"


if __name__ == "__main__":
    tests = [(n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print(f"{len(tests)} tests passed on {IT}")
