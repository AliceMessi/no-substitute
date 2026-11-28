"""The README's numbers are recomputed from the Relate store and must not drift.

Run: .venv/Scripts/python -I tests/test_numbers.py [data/shortages.rl]
Checks:
  1. tools/readme_numbers.py on the store == docs/numbers.json (the committed numbers);
  2. every headline number the README quotes is present in the README text;
  3. sanity of the findings (gradient direction, hold-out beats baselines);
  4. the forecast file still has the SHA-256 published on 28 Nov 2026.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import readme_numbers as N  # noqa: E402

PUBLISHED_FORECAST_SHA = "931c71ea3e94a4e17f4ac1818b31e17107e41a0ffd26667fcef5f9fa1705b7d5"


def main():
    store = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data" / "shortages.rl")
    fresh = N.compute(store)
    committed = json.loads((ROOT / "docs" / "numbers.json").read_text(encoding="utf-8"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    checks = []

    def check(name, cond, detail=""):
        checks.append((name, bool(cond), detail))

    check("store numbers == docs/numbers.json", fresh == committed,
          "" if fresh == committed else "re-run tools/readme_numbers.py and update the README")

    it, us = fresh["IT"], fresh["US"]
    for label, value in [
        ("IT blackout episodes", f"{it['headline']['episodes']} blackouts"),
        ("IT groups", f"{it['headline']['groups']} equivalence groups"),
        ("IT 'Equivalente: Sì' share", f"{it['headline']['flagSiPct']}%"),
        ("IT longest", f"{it['longest'][0]['days']} days"),
        ("US blackout episodes", f"{us['headline']['episodes']} group blackouts"),
        ("US 5+ holders", f"0 of {us['holderGradient']['5+']['groupYears']:,}"),
        ("forecast sha256", PUBLISHED_FORECAST_SHA),
    ]:
        check(f"README quotes {label}", value in readme, value)

    for c in ("IT", "US"):
        g = fresh[c]["holderGradient"]
        check(f"{c}: blackout rate falls with more holders", g["2"]["pct"] > g["3-4"]["pct"] > g["5+"]["pct"],
              f"{g['2']['pct']} > {g['3-4']['pct']} > {g['5+']['pct']}")
    for y in ("2024", "2025"):
        h = fresh["holdout"][y]
        check(f"hold-out {y}: graph rule beats size and holder rules (AUC)",
              h["graph"]["auc"] > max(h["size"]["auc"], h["holders"]["auc"]))
    check("forecast unchanged since publication", fresh["forecastSha256"] == PUBLISHED_FORECAST_SHA)

    width = max(len(n) for n, _, _ in checks)
    for name, ok, detail in checks:
        print(f"{'ok  ' if ok else 'FAIL'} {name:<{width}}  {detail}")
    failed = [n for n, ok, _ in checks if not ok]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
