"""Load the graph tables into a Relate store (embedded Python API).

Usage: python -I pipeline/load_relate.py <tables_dir> <store.rl> <COUNTRY> [<tables_dir> <COUNTRY> ...]
  e.g. python -I pipeline/load_relate.py data/it/ data/shortages.rl IT data/us/ US

Graph (every Pack, Group, Shortage owner and Snapshot carries country = "IT" or "US"):
  (:Pack {aic, name, form, class, country})-[:HELD_BY]->(:Holder {name})
  (:Pack)-[:IN_ATC]->(:ATC {code, level})-[:PARENT]->(:ATC)
  (:Pack)-[:MEMBER_OF {from, to, source}]->(:Group {code, reference, country})
      one relationship per interval in which the pack is in the group (valid on D when from <= D <= to);
      source "transparency_backfill" = before the first list we have, read from that first list
  (:Group)-[:OF_SUBSTANCE]->(:Substance {name}), (:Group)-[:IN_ATC]->(:ATC)
  (:Pack)-[:HAD_SHORTAGE]->(:Shortage {first, last, snapshots, declaredStart, reason, flag, importAdvice, advice})
  (:Group)-[:HAD_BLACKOUT]->(:Blackout {first, last, endedBy, days, snapshots, composition, flagSi, flagNo})
      every interchangeable pack on the shortage list (listed tier)
  (:Group)-[:HAD_STRICT_BLACKOUT]->(:StrictBlackout {same properties})
      strict tier: and none of them only rationed / limited (blackouts_strict.csv)
  (:Snapshot {date, country})  -- publication dates, to read "consecutive"
"""
import csv
import json
import sys
import time
from pathlib import Path

import relate

BATCH = 2000
ROUTES = json.loads((Path(__file__).resolve().parent.parent / "queries" / "routes.json").read_text(encoding="utf-8"))["routes"]


def route_of(*texts):
    """Route of administration from free text (same rule as web/src/load.js)."""
    t = " " + " ".join(x or "" for x in texts).upper() + " "
    for route, keys in ROUTES:
        if any(k in t for k in keys):
            return route
    return None


def atc_levels(code):
    """N03AF01 -> [N, N03, N03A, N03AF, N03AF01] (WHO ATC levels 1-5)."""
    code = (code or "").strip().upper()
    cuts = [1, 3, 4, 5, 7]
    return [code[:c] for c in cuts if len(code) >= c]


def batches(rows, n=BATCH):
    for i in range(0, len(rows), n):
        yield rows[i:i + n]


def run(db, query, rows, label, country):
    t = time.time()
    for b in batches(rows):
        db.execute(query, {"rows": b, "c": country})
    print(f"  {label}: {len(rows)} rows in {time.time() - t:.1f}s", flush=True)


def main():
    if len(sys.argv) < 4 or len(sys.argv) % 2:
        raise SystemExit(__doc__)
    store = sys.argv[2]
    if Path(store).exists():
        raise SystemExit(f"{store} exists; delete it first (loads are not incremental)")
    pairs = [(Path(sys.argv[1]), sys.argv[3])] + [(Path(sys.argv[i]), sys.argv[i + 1]) for i in range(4, len(sys.argv), 2)]
    db = relate.connect(store)
    for q in [
        "CREATE CONSTRAINT pack_key IF NOT EXISTS FOR (p:Pack) REQUIRE (p.country, p.aic) IS UNIQUE",
        "CREATE INDEX group_code IF NOT EXISTS FOR (g:Group) ON (g.code)",
        "CREATE INDEX atc_code IF NOT EXISTS FOR (a:ATC) ON (a.code)",
        "CREATE INDEX holder_name IF NOT EXISTS FOR (h:Holder) ON (h.name)",
        "CREATE INDEX substance_name IF NOT EXISTS FOR (s:Substance) ON (s.name)",
    ]:
        try:
            db.execute(q)
        except relate.Error as e:  # older dialect variants: keep going, indexes are an optimisation
            print("  schema:", e)

    for src, country in pairs:
        print(f"{country} from {src}", flush=True)
        read = lambda name: list(csv.DictReader(open(src / name, encoding="utf-8")))
        packs, groups = read("packs.csv"), read("groups.csv")

        atc = {}
        for r in packs + groups:
            lv = atc_levels(r["atc"])
            for i, c in enumerate(lv):
                atc[c] = lv[i - 1] if i else None
        run(db, "UNWIND $rows AS r MERGE (a:ATC {code: r.code}) SET a.level = r.level",
            [{"code": c, "level": len(atc_levels(c))} for c in atc], "atc", country)
        run(db, "UNWIND $rows AS r MATCH (a:ATC {code: r.code}), (p:ATC {code: r.parent}) MERGE (a)-[:PARENT]->(p)",
            [{"code": c, "parent": p} for c, p in atc.items() if p], "atc parents", country)

        run(db, """UNWIND $rows AS r
                   MERGE (p:Pack {country: $c, aic: r.aic})
                   SET p.name = r.name, p.form = r.form, p.class = r.class, p.substance = r.substance, p.route = r.route
                   MERGE (h:Holder {name: r.holder}) MERGE (p)-[:HELD_BY]->(h)""",
            [dict(r, route=route_of(r["form"], r["name"])) for r in packs if r["holder"]], "packs + holders", country)
        run(db, "UNWIND $rows AS r MATCH (p:Pack {country: $c, aic: r.aic}), (a:ATC {code: r.atc}) MERGE (p)-[:IN_ATC]->(a)",
            [{"aic": r["aic"], "atc": r["atc"].strip().upper()} for r in packs if r["atc"].strip()], "pack atc", country)

        run(db, """UNWIND $rows AS r
                   MERGE (g:Group {country: $c, code: r.group}) SET g.reference = r.reference, g.substance = r.substance
                   MERGE (s:Substance {name: r.substance}) MERGE (g)-[:OF_SUBSTANCE]->(s)""", groups, "groups", country)
        run(db, "UNWIND $rows AS r MATCH (g:Group {country: $c, code: r.group}), (a:ATC {code: r.atc}) MERGE (g)-[:IN_ATC]->(a)",
            [{"group": r["group"], "atc": r["atc"].strip().upper()} for r in groups if r["atc"].strip()], "group atc", country)
        run(db, """UNWIND $rows AS r
                   MATCH (p:Pack {country: $c, aic: r.aic}), (g:Group {country: $c, code: r.group})
                   CREATE (p)-[:MEMBER_OF {from: date(r.from), to: date(r.to), source: r.source}]->(g)""",
            read("memberships.csv"), "memberships", country)

        run(db, """UNWIND $rows AS r
                   MATCH (p:Pack {country: $c, aic: r.aic})
                   CREATE (p)-[:HAD_SHORTAGE]->(:Shortage {first: date(r.first_snapshot), last: date(r.last_snapshot),
                     snapshots: toInteger(r.snapshots), declaredStart: CASE r.declared_start WHEN '' THEN null ELSE date(r.declared_start) END,
                     reason: r.reason, flag: r.equivalent_flag, importAdvice: r.import_advice = '1', advice: r.advice})""",
            read("shortages.csv"), "shortages", country)

        for rel, label, name in (("HAD_BLACKOUT", "Blackout", "blackouts.csv"),
                                 ("HAD_STRICT_BLACKOUT", "StrictBlackout", "blackouts_strict.csv")):
            run(db, f"""UNWIND $rows AS r
                   MATCH (g:Group {{country: $c, code: r.group}})
                   CREATE (g)-[:{rel}]->(:{label} {{first: date(r.first_snapshot), last: date(r.last_snapshot),
                     endedBy: CASE r.ended_by WHEN '' THEN null ELSE date(r.ended_by) END, days: toInteger(r.days),
                     snapshots: toInteger(r.snapshots), composition: r.composition, members: toInteger(r.members),
                     holders: toInteger(r.holders), flagSi: toInteger(r.rows_flag_si), flagNo: toInteger(r.rows_flag_no),
                     approxList: r.approx_list = '1'}})""",
                read(name), name[:-4], country)
        run(db, "UNWIND $rows AS r CREATE (:Snapshot {country: $c, date: date(r.snapshot)})", read("snapshots.csv"), "snapshots", country)

    for row in db.execute("MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label"):
        print(f"  {row['label']}: {row['n']}")
    db.close()


if __name__ == "__main__":
    main()
