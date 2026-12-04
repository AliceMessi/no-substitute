"""Compute every number the README quotes, from the Relate store and eval files.

Usage: python -I tools/readme_numbers.py data/shortages.rl docs/numbers.json
tests/test_numbers.py recomputes them and checks they match this file and the README.
"""
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import queries as Q  # noqa: E402
import relate  # noqa: E402

SPANS = {"IT": (2022, 2025), "US": (2024, 2026)}
MAX_GAP = 35  # as in the pipeline: snapshots further apart are not consecutive

STRICT_TOP = """
MATCH (g:Group {country: $country})-[:HAD_STRICT_BLACKOUT]->(b:StrictBlackout)
WHERE b.composition <> 'all_permanent'
RETURN g.code AS grp, g.substance AS substance, g.reference AS reference, toString(b.first) AS first, b.days AS days
ORDER BY days DESC, first, grp LIMIT 3
"""
EPISODES = """
MATCH (g:Group {country: $country})-[:HAD_BLACKOUT]->(b:Blackout)
WHERE b.composition <> 'all_permanent'
RETURN g.code AS grp, g.substance AS substance, g.reference AS reference, toString(b.first) AS first,
       toString(b.last) AS last, b.days AS days, b.snapshots AS snapshots, b.holders AS holders
"""


def episode_stats(db, c):
    """Short and gap-split episodes (README limits), and the groups dark on the newest snapshot."""
    snaps = [r["d"] for r in db.execute("MATCH (s:Snapshot {country: $c}) RETURN toString(s.date) AS d ORDER BY d", {"c": c})]
    eps = list(db.execute(EPISODES, {"country": c}))
    gaps = [(a, b) for a, b in zip(snaps, snaps[1:]) if (date.fromisoformat(b) - date.fromisoformat(a)).days > MAX_GAP]
    # Episodes that end on the last snapshot before a gap: their true end is unknown (right-censored).
    cut = [e for e in eps for a, _ in gaps if e["last"] == a]
    # Groups dark right before a gap and dark again at some point after it: possibly one shortage seen twice.
    both = sorted({(e["grp"], e["substance"]) for e in cut for a, b in gaps if e["last"] == a
                   and any(f["grp"] == e["grp"] and f["first"] >= b for f in eps)})
    last = snaps[-1]
    dark_now = sorted({(e["substance"], e["reference"]) for e in eps if e["last"] == last})
    return {
        "singleSnapshot": sum(1 for e in eps if e["snapshots"] == 1),
        "upTo14Days": sum(1 for e in eps if e["days"] <= 14),
        "singleHolder": sum(1 for e in eps if e["holders"] < 2),
        "archiveGaps": [list(g) for g in gaps],
        "endAtGap": len(cut),
        "darkBothSidesOfGap": [list(x) for x in both],
        "darkOnLast": {"date": last, "groups": [list(x) for x in dark_now]},
    }


def compute(store):
    db = relate.connect(str(store))
    out = {}
    for c, (y0, y1) in SPANS.items():
        h = list(db.execute(Q.HEADLINE, {"country": c}))[0]
        grad = {r["bucket"]: {"groupYears": r["groupYears"], "withBlackout": r["withBlackout"],
                              "pct": round(100 * r["withBlackout"] / r["groupYears"], 2)}
                for r in db.execute(Q.HOLDER_GRADIENT, {"country": c, "from": y0, "to": y1})}
        cross = {f"{r['packBucket']} packs, {r['holderBucket']} holders": {
                     "groupYears": r["groupYears"], "withBlackout": r["withBlackout"],
                     "pct": round(100 * r["withBlackout"] / r["groupYears"], 1)}
                 for r in db.execute(Q.PACKS_HOLDERS, {"country": c, "from": y0, "to": y1})}
        top = list(db.execute(Q.BLACKOUTS, {"country": c}))[:3]
        strict_top = list(db.execute(STRICT_TOP, {"country": c}))
        out[c] = {
            "headline": dict(h, flagSiPct=round(100 * h["flagSi"] / (h["flagSi"] + h["flagNo"]), 1) if h["flagSi"] + h["flagNo"] else None),
            "holderGradient": {"years": [y0, y1], **grad},
            "packsByHolders": cross,
            "longest": [{"substance": r["substance"], "reference": r["reference"], "days": r["days"], "first": r["first"]} for r in top],
            "strictLongest": [{"substance": r["substance"], "reference": r["reference"], "days": r["days"], "first": r["first"]}
                              for r in strict_top],
            "episodes": episode_stats(db, c),
        }
    out["nodes"] = {r["label"]: r["n"] for r in db.execute("MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label")}
    db.close()
    ho = json.loads((ROOT / "eval" / "holdout_it.json").read_text(encoding="utf-8"))["years"]
    out["holdout"] = {y: {k: ho[y][k] for k in ("split", "groups", "positives", "new_positives")} | {m: ho[y][m] for m in ("size", "holders", "graph")}
                      for y in ho}
    ag = json.loads((ROOT / "eval" / "agent" / "results-haiku" / "summary.json").read_text(encoding="utf-8"))
    out["agentEval"] = {"model": ag["model"], "questions": ag["questions"],
                        **{k: {m: v[m] for m in ("correct", "unknown", "correct_on_blackouts", "blackout_questions", "cost_usd")}
                           for k, v in ag["conditions"].items()}}
    fc = ROOT / "eval" / "forecast-2026-11-28.json"
    out["forecastSha256"] = hashlib.sha256(fc.read_bytes()).hexdigest()
    return out


if __name__ == "__main__":
    data = compute(sys.argv[1])
    Path(sys.argv[2]).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({c: data[c]["headline"] for c in SPANS}, indent=1))
