"""Pack the graph tables into one compact JSON per country for the browser.

Usage: python -I web/build_seed.py data/it IT web/public/seed-it.json
Columns are kept as arrays (header + rows) to keep the file small; the browser
turns them into the same UNWIND batches the Python loader uses.
"""
import csv
import json
import sys
from pathlib import Path

FILES = ["packs", "groups", "memberships", "shortages", "blackouts", "blackouts_strict", "snapshots"]
DROP = {"shortages": {"advice"}}  # long free text: kept in the CLI store, trimmed for the browser


def main():
    src, country, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    seed = {"country": country, "tables": {}}
    for name in FILES:
        rows = list(csv.reader(open(src / f"{name}.csv", encoding="utf-8")))
        head, body = rows[0], rows[1:]
        keep = [i for i, h in enumerate(head) if h not in DROP.get(name, set())]
        seed["tables"][name] = {"columns": [head[i] for i in keep], "rows": [[r[i] for i in keep] for r in body]}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(seed, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{out}: {out.stat().st_size / 1e6:.1f} MB, " + ", ".join(f"{k} {len(v['rows'])}" for k, v in seed["tables"].items()))


if __name__ == "__main__":
    main()
