"""Compute every number the README quotes, from the Relate store and eval files.

Usage: python -I tools/readme_numbers.py data/shortages.rl docs/numbers.json
tests/test_numbers.py recomputes them and checks they match this file and the README.
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import queries as Q  # noqa: E402
import relate  # noqa: E402

SPANS = {"IT": (2022, 2025), "US": (2024, 2026)}


def compute(store):
    db = relate.connect(str(store))
    out = {}
    for c, (y0, y1) in SPANS.items():
        h = list(db.execute(Q.HEADLINE, {"country": c}))[0]
        grad = {r["bucket"]: {"groupYears": r["groupYears"], "withBlackout": r["withBlackout"],
                              "pct": round(100 * r["withBlackout"] / r["groupYears"], 2)}
                for r in db.execute(Q.HOLDER_GRADIENT, {"country": c, "from": y0, "to": y1})}
        top = list(db.execute(Q.BLACKOUTS, {"country": c}))[:3]
        counts = {r["label"]: r["n"] for r in db.execute(
            "MATCH (n) WHERE n.country = $c OR n:Blackout OR n:Shortage RETURN labels(n)[0] AS label, count(*) AS n", {"c": c})}
        out[c] = {
            "headline": dict(h, flagSiPct=round(100 * h["flagSi"] / (h["flagSi"] + h["flagNo"]), 1) if h["flagSi"] + h["flagNo"] else None),
            "holderGradient": {"years": [y0, y1], **grad},
            "longest": [{"substance": r["substance"], "days": r["days"], "first": r["first"]} for r in top],
        }
    out["nodes"] = {r["label"]: r["n"] for r in db.execute("MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label")}
    db.close()
    ho = json.loads((ROOT / "eval" / "holdout_it.json").read_text(encoding="utf-8"))["years"]
    out["holdout"] = {y: {k: ho[y][k] for k in ("split", "groups", "positives")} | {m: ho[y][m] for m in ("size", "holders", "graph")}
                      for y in ho}
    fc = ROOT / "eval" / "forecast-2026-11-28.json"
    out["forecastSha256"] = hashlib.sha256(fc.read_bytes()).hexdigest()
    return out


if __name__ == "__main__":
    data = compute(sys.argv[1])
    Path(sys.argv[2]).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({c: data[c]["headline"] for c in SPANS}, indent=1))
