"""The app's question, asked through Relate, agrees with the Blackout nodes (review A7).

Run: .venv/Scripts/python -I tests/test_store.py [data/shortages.rl]

For every Blackout episode in both countries, on its first and last snapshot, every pack
of the group on the list in force is asked queries/substitutes.cypher (the query behind
"Check a medicine" and the agent eval): it must be on the shortage list, see 1+ other
packs, and see none of them off the list. Strict-tier episodes must also report
strictDark. On the snapshot that ended the episode, no pack may still read "every other
pack on the list" unless another episode starts there.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import queries as Q  # noqa: E402
import relate  # noqa: E402

EPISODES = """
MATCH (g:Group {country: $c})-[r]->(b) WHERE type(r) IN ['HAD_BLACKOUT', 'HAD_STRICT_BLACKOUT']
RETURN g.code AS grp, type(r) AS tier, toString(b.first) AS first, toString(b.last) AS last, toString(b.endedBy) AS endedBy
"""
MEMBERS = """
MATCH (g:Group {country: $c, code: $g})<-[m:MEMBER_OF]-(p:Pack) WHERE m.from <= date($d) <= m.to
RETURN DISTINCT p.aic AS aic
"""


def main():
    db = relate.connect(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data" / "shortages.rl"))
    bad, asked = [], 0
    for c in ("IT", "US"):
        eps = list(db.execute(EPISODES, {"c": c}))
        starts = {(e["grp"], e["first"]) for e in eps if e["tier"] == "HAD_BLACKOUT"}
        for e in eps:
            strict = e["tier"] == "HAD_STRICT_BLACKOUT"
            for d in {e["first"], e["last"]}:
                aics = [r["aic"] for r in db.execute(MEMBERS, {"c": c, "g": e["grp"], "d": d})]
                if len(aics) < 2:
                    bad.append((c, e, d, "fewer than 2 members on the list in force"))
                for aic in aics:
                    rows = [r for r in db.execute(Q.SUBSTITUTES, {"country": c, "aic": aic, "date": d}) if r["grp"] == e["grp"]]
                    asked += 1
                    if not rows:
                        bad.append((c, e["grp"], d, aic, "group not found"))
                        continue
                    r = rows[0]
                    if not (r["packShort"] and r["siblings"] and r["availableSiblings"] == 0):
                        bad.append((c, e["grp"], d, aic, r["packShort"], len(r["siblings"]), r["availableSiblings"]))
                    if strict and not r["strictDark"]:
                        bad.append((c, e["grp"], d, aic, "strictDark false"))
            nxt = e["endedBy"]
            if not strict and nxt and (e["grp"], nxt) not in starts:
                aics = [r["aic"] for r in db.execute(MEMBERS, {"c": c, "g": e["grp"], "d": nxt})]
                dark = []
                for aic in aics:
                    rows = [r for r in db.execute(Q.SUBSTITUTES, {"country": c, "aic": aic, "date": nxt}) if r["grp"] == e["grp"]]
                    asked += 1
                    dark.append(bool(rows) and rows[0]["packShort"] and rows[0]["availableSiblings"] == 0 and bool(rows[0]["siblings"]))
                if len(aics) >= 2 and all(dark):
                    bad.append((c, e["grp"], nxt, "still dark on the snapshot that ended the episode"))
        print(f"{c}: {len(eps)} episodes checked")
    db.close()
    for b in bad[:10]:
        print("FAIL", b)
    print(f"{asked} questions asked; {len(bad)} disagreements")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
