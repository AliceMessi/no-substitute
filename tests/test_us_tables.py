"""Checks on data/us/*.csv (written by pipeline/us_tables.py). No pytest needed:

    python -I tests/test_us_tables.py [data/us] [data/it]
"""
import csv
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
US = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "us"
IT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "it"
FILES = ["snapshots.csv", "packs.csv", "shortages.csv", "groups.csv", "memberships.csv", "blackouts.csv", "blackouts_strict.csv"]
MAX_GAP = 35


def read(folder, name):
    with open(folder / name, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    return rows[0], [dict(zip(rows[0], r)) for r in rows[1:]]


def is_date(s):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return False
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


def test_same_files_and_columns_as_italy():
    assert sorted(p.name for p in US.glob("*.csv")) == sorted(FILES), "data/us must hold exactly the seven tables"
    for name in FILES:
        assert read(US, name)[0] == read(IT, name)[0], f"{name}: columns differ from Italy"
        assert read(US, name)[1], f"{name} is empty"


def test_ids_are_unique():
    packs = [r["aic"] for r in read(US, "packs.csv")[1]]
    assert len(packs) == len(set(packs)), "duplicate unit id in packs.csv"
    groups = [r["group"] for r in read(US, "groups.csv")[1]]
    assert len(groups) == len(set(groups)), "duplicate group in groups.csv"
    members = [(r["aic"], r["group"]) for r in read(US, "memberships.csv")[1]]
    assert len(members) == len(set(members)), "duplicate membership"
    snaps = [r["snapshot"] for r in read(US, "snapshots.csv")[1]]
    assert snaps == sorted(set(snaps)), "snapshots must be unique and sorted"
    short = [(r["aic"], r["first_snapshot"]) for r in read(US, "shortages.csv")[1]]
    assert len(short) == len(set(short)), "two shortage episodes of a unit start on the same snapshot"
    black = [(r["group"], r["first_snapshot"]) for r in read(US, "blackouts.csv")[1]]
    assert len(black) == len(set(black)), "two blackout episodes of a group start on the same snapshot"


def test_ids_have_the_documented_shape():
    for r in read(US, "packs.csv")[1]:
        app, _, group = r["aic"].rpartition("|")
        assert re.fullmatch(r"G[0-9a-f]{10}", group), r["aic"]
        assert re.fullmatch(r"[A-Z]{1,4}\d+|UNAPPROVED:[A-Z0-9 ]*", app), r["aic"]
        assert r["holder"] and r["substance"] and r["class"], r
        assert r["atc"] == "" or re.fullmatch(r"[A-Z]\d{2}[A-Z]{2}\d{2}", r["atc"]), r["atc"]
    for r in read(US, "memberships.csv")[1]:
        assert r["aic"].endswith("|" + r["group"]), "a unit belongs to the group in its id"
        assert r["source"] == "ndc_directory"


def test_dates_are_iso():
    snaps = [r["snapshot"] for r in read(US, "snapshots.csv")[1]]
    assert all(is_date(s) for s in snaps) and snaps[0] >= "2024-05-07"
    known = set(snaps)
    for r in read(US, "shortages.csv")[1]:
        assert r["first_snapshot"] in known and r["last_snapshot"] in known and r["first_snapshot"] <= r["last_snapshot"]
        assert r["declared_start"] == "" or is_date(r["declared_start"]), r["declared_start"]
        assert r["equivalent_flag"] == "" and r["import_advice"] in ("0", "1") and len(r["advice"]) <= 400
        assert int(r["snapshots"]) >= 1
    for r in read(US, "memberships.csv")[1]:
        assert is_date(r["from"]) and is_date(r["to"]) and r["from"] <= r["to"], r
    for r in read(US, "blackouts.csv")[1]:
        assert r["first_snapshot"] in known and r["last_snapshot"] in known
        assert r["ended_by"] == "" or r["ended_by"] in known
        assert int(r["days"]) == (date.fromisoformat(r["last_snapshot"]) - date.fromisoformat(r["first_snapshot"])).days + 1


def test_references_resolve():
    packs = {r["aic"] for r in read(US, "packs.csv")[1]}
    groups = {r["group"] for r in read(US, "groups.csv")[1]}
    assert {r["aic"] for r in read(US, "shortages.csv")[1]} <= packs
    for r in read(US, "memberships.csv")[1]:
        assert r["aic"] in packs and r["group"] in groups
    assert {r["group"] for r in read(US, "blackouts.csv")[1]} <= groups


def test_blackouts():
    rows = read(US, "blackouts.csv")[1]
    members = {}
    for r in read(US, "memberships.csv")[1]:
        members[r["group"]] = members.get(r["group"], 0) + 1
    for r in rows:
        assert r["composition"] in ("all_temporary", "some_permanent", "all_permanent")
        assert 2 <= int(r["members"]) <= members[r["group"]], "a blackout needs a multi-source group"
        assert 1 <= int(r["holders"]) <= int(r["members"])
    real = [r["reference"] for r in rows if r["composition"] != "all_permanent"]
    assert any(x.startswith("PROPRANOLOL 1 mg/mL INJ SOLUTION") for x in real), "propranolol injection"
    assert any(x.startswith("DOPAMINE 40 mg/mL INJ SOLUTION") for x in real), "dopamine 40 mg/mL"


def test_ingredient_grouping():
    """Review A4: salts and hydrates of one ingredient, and SOLUTION given parenterally, fall in one group."""
    sys.path.insert(0, str(ROOT / "pipeline"))
    saved = sys.argv
    sys.argv = ["x"]  # us_tables reads its flags from sys.argv at import
    try:
        import us_tables as U
    finally:
        sys.argv = saved
    for name, want in [("CLINDAMYCIN PHOSPHATE", "CLINDAMYCIN"), ("EPINEPHRINE BITARTRATE", "EPINEPHRINE"),
                       ("DEXTROSE, UNSPECIFIED FORM", "DEXTROSE"), ("HEPARIN SODIUM", "HEPARIN"),
                       ("SODIUM CHLORIDE", "SODIUM CHLORIDE"), ("POTASSIUM CHLORIDE", "POTASSIUM CHLORIDE"),
                       ("TESTOSTERONE CYPIONATE", "TESTOSTERONE CYPIONATE")]:
        assert U.strip_salt(name) == want, (name, U.strip_salt(name))
    assert U.ingredient_key("DEXTROSE MONOHYDRATE", None) == "DEXTROSE"
    refs = [r["reference"] for r in read(US, "groups.csv")[1]]
    assert not any(r.startswith(("DEXTROSE MONOHYDRATE ", "CLINDAMYCIN PHOSPHATE ")) for r in refs), "salt names left in groups"
    assert not any(r.endswith("/mL SOLUTION PARENTERAL") for r in refs), "parenteral SOLUTION not folded into INJ SOLUTION"


def test_no_episode_spans_an_archive_gap():
    """Review A6: consecutive snapshots more than MAX_GAP days apart never join one episode."""
    snaps = [r["snapshot"] for r in read(US, "snapshots.csv")[1]]
    for name in ("blackouts.csv", "blackouts_strict.csv", "shortages.csv"):
        for r in read(US, name)[1]:
            run = [s for s in snaps if r["first_snapshot"] <= s <= r["last_snapshot"]]
            gaps = [(date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in zip(run, run[1:])]
            assert max(gaps, default=0) <= MAX_GAP, (name, r)


def test_strict_tier_inside_listed_tier():
    """Every strict-tier day is a listed-tier day."""
    listed = {}
    for r in read(US, "blackouts.csv")[1]:
        listed.setdefault(r["group"], []).append((r["first_snapshot"], r["last_snapshot"]))
    for r in read(US, "blackouts_strict.csv")[1]:
        assert any(a <= r["first_snapshot"] and r["last_snapshot"] <= z for a, z in listed.get(r["group"], [])), r


def test_blackouts_follow_from_shortages():
    """Recompute from shortages.csv and memberships.csv: on the first day of a blackout every unit marketed in the
    group is inside one of its shortage episodes."""
    short = {}
    for r in read(US, "shortages.csv")[1]:
        short.setdefault(r["aic"], []).append((r["first_snapshot"], r["last_snapshot"]))
    by_group = {}
    for r in read(US, "memberships.csv")[1]:
        by_group.setdefault(r["group"], []).append(r)
    last = read(US, "snapshots.csv")[1][-1]["snapshot"]
    for b in read(US, "blackouts.csv")[1]:
        day = b["first_snapshot"]
        marketed = [m["aic"] for m in by_group[b["group"]] if m["from"] <= day and (m["to"] >= day or m["to"] == last)]
        assert len(marketed) >= 2, b
        for aic in marketed:
            assert any(a <= day <= z for a, z in short.get(aic, [])), (b["reference"], day, aic)


def test_size():
    assert sum(p.stat().st_size for p in US.glob("*.csv")) < 15_000_000, "data/us must stay under 15 MB"


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print(f"{len(tests)} tests passed on {US}")
