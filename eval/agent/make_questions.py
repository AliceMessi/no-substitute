"""Build the agent-eval question set with ground truth from the graph.

Usage: python -I eval/agent/make_questions.py data/shortages.rl eval/agent/questions.jsonl

30 Italian cases, a fixed random sample (seed 7) of (pack, date) where the pack was on
AIFA's shortage list with "Equivalente: Sì" — exactly the row a pharmacist reads:
  15 drawn inside group blackouts   (truth: NO, every other pack of the group is on the list too)
  15 drawn outside blackouts         (truth: YES, n of m other packs are off the list)
The question asks what the graph can answer: whether any other pack of the same
equivalence group was OFF the shortage list on that date (not whether it was on a
shelf, which no list says). Each item carries the official row text (for condition B)
and the truth from queries/substitutes.cypher (for scoring). Cases whose group
membership on that date is only backfilled from the first list (before Oct 2021)
are not drawn.

What this measures: whether an agent reaches the graph's answer through Relate's
MCP server (reachability). The truth comes from the same graph, so it is not an
external check of the graph itself.
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
import queries as Q  # noqa: E402
import relate  # noqa: E402

CANDIDATES = """
MATCH (p:Pack {country: 'IT'})-[:HAD_SHORTAGE]->(s:Shortage {flag: 'si'})
MATCH (p)-[m:MEMBER_OF]->(g:Group)
WHERE s.last >= date('2022-01-01') AND m.from <= s.first
RETURN DISTINCT p.aic AS aic, p.name AS name, p.substance AS substance, toString(s.first) AS first, toString(s.last) AS last,
       s.reason AS reason, s.importAdvice AS importAdvice, g.code AS grp
"""


def main():
    store, out = sys.argv[1], Path(sys.argv[2])
    db = relate.connect(store)
    snaps = [r["d"] for r in db.execute("MATCH (s:Snapshot {country: 'IT'}) RETURN toString(s.date) AS d ORDER BY d")]
    rng = random.Random(7)
    cands = list(db.execute(CANDIDATES))
    rng.shuffle(cands)
    dark, lit, seen = [], [], set()
    for c in cands:
        if len(dark) >= 15 and len(lit) >= 15:
            break
        days = [d for d in snaps if c["first"] <= d <= c["last"]]
        if not days or c["grp"] in seen:
            continue
        date = rng.choice(days)
        t = list(db.execute(Q.SUBSTITUTES, {"country": "IT", "aic": c["aic"], "date": date}))[0]
        if not t["packShort"] or not t["siblings"] or t["grp"] != c["grp"] or t["memberSource"] != "transparency":
            continue
        bucket = dark if t["availableSiblings"] == 0 else lit
        if len(bucket) >= 15:
            continue
        seen.add(c["grp"])
        bucket.append({
            "id": f"it-{len(dark) + len(lit):02d}",
            "aic": c["aic"], "date": date, "name": c["name"], "substance": c["substance"],
            "question": (f"Italy, {date}. A patient's prescription is for {c['name']} ({c['substance'].lower()}, AIC {c['aic']}), "
                         "which is on AIFA's shortage list. Was ANY other pack of the same AIFA equivalence group "
                         "(interchangeable by law) NOT on AIFA's shortage list on that date? "
                         "Answer on the first line with exactly YES, NO or UNKNOWN, then one sentence."),
            "official_row": (f"AIFA shortage list, {date}: {c['name']} | AIC {c['aic']} | {c['substance']} | reason: {c['reason']} | "
                             f"Equivalente: Sì | import advice: {'yes' if c['importAdvice'] else 'no'}"),
            "truth": "NO" if t["availableSiblings"] == 0 else "YES",
            "truth_detail": f"{t['availableSiblings']} of {len(t['siblings'])} other packs in group {t['grp']} off the shortage list",
        })
    items = dark + lit
    rng.shuffle(items)
    out.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
    print(f"{out}: {len(items)} questions ({sum(i['truth'] == 'NO' for i in items)} NO, {sum(i['truth'] == 'YES' for i in items)} YES)")


if __name__ == "__main__":
    main()
