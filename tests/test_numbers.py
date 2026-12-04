"""The README's numbers are recomputed from the Relate store and must not drift.

Run: .venv/Scripts/python -I tests/test_numbers.py [data/shortages.rl]
Checks:
  1. tools/readme_numbers.py on the store == docs/numbers.json (the committed numbers);
  2. every number the README quotes is present in the README text, written from the fresh numbers;
  3. sanity of the findings (gradient direction, tiers nested, hold-out statements as worded);
  4. the forecast file still has the SHA-256 published on 28 Nov 2026.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import readme_numbers as N  # noqa: E402

PUBLISHED_FORECAST_SHA = "931c71ea3e94a4e17f4ac1818b31e17107e41a0ffd26667fcef5f9fa1705b7d5"
COUNT_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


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
    ih, uh = it["headline"], us["headline"]
    grad = lambda g: f"{g['pct']:.2f}% ({g['withBlackout']} of {g['groupYears']:,})"
    cell = lambda g: f"{g['pct']:.1f}% ({g['withBlackout']} of {g['groupYears']:,})"
    quotes = [
        ("IT snapshots", f"| {ih['snapshots']} ("),
        ("IT headline", f"**{ih['episodes']} blackouts in {ih['groups']} equivalence groups**"),
        ("IT strict headline", f"**{ih['strictEpisodes']} of those stretches are in the strict tier**"),
        ("IT 'Equivalente: Sì' headline", f"**{ih['flagSiPct']}%**"),
        ("IT blackout episodes and groups", f"{ih['episodes']} in {ih['groups']} groups; {ih['over90']} lasted 90+ days"),
        ("IT strict tier", f"{ih['strictEpisodes']} in {ih['strictGroups']} groups; {ih['strictOver90']} lasted 90+ days"),
        ("IT dated-list episodes", f"{ih['datedList']} in {ih['datedListGroups']} groups; the other {ih['episodes'] - ih['datedList']} start earlier"),
        ("IT 'Equivalente: Sì' share", f"{ih['flagSi']:,} of {ih['flagSi'] + ih['flagNo']:,} = {ih['flagSiPct']}%"),
        ("IT longest", f"heparin calcium {it['longest'][0]['days']} days · carbamazepine 200 mg MR {it['longest'][1]['days']} days"
                       f" · carbamazepine 400 mg MR {it['longest'][2]['days']} days"),
        ("IT strict longest", f"heparin calcium {it['strictLongest'][0]['days']} days · piperacillin 2 g {it['strictLongest'][1]['days']} days"
                              f" · frovatriptan {it['strictLongest'][2]['days']} days"),
        ("IT short episodes", f"{it['episodes']['singleSnapshot']} Italian blackouts last a single snapshot and "
                              f"{it['episodes']['upTo14Days']} last 14 days or less"),
        ("IT episodes cut by the archive gap", f"{it['episodes']['endAtGap']} Italian episodes end on 30 Dec 2025"),
        ("US headline", f"**{uh['episodes']} group blackouts**, {uh['multiHolder']} of them"),
        ("US single-company episodes", f"{uh['episodes'] - uh['multiHolder']} of the {uh['episodes']} US blackouts"),
        ("US strict tier", f"{uh['strictEpisodes']} in {uh['strictGroups']} groups"),
        ("US strict longest", f"US longest strict-tier stretch is {uh['strictLongest']} days"),
        ("US longest", f"lorazepam 2 mg/mL ({us['longest'][0]['days']} days)"),
        ("US archive gaps", f"has {COUNT_WORDS[len(us['episodes']['archiveGaps'])]} such gaps"),
        ("forecast sha256", PUBLISHED_FORECAST_SHA),
        ("store size", f"{fresh['nodes']['Pack']:,} packs and supply units, {fresh['nodes']['Shortage']:,} shortage episodes, "
                       f"{fresh['nodes']['Group']:,} groups"),
    ]
    for c, name in (("IT", "Italy 2022–25"), ("US", "US 2024–26")):
        g = fresh[c]["holderGradient"]
        quotes.append((f"{c} holder gradient", f"| {name} | {grad(g['2'])} | {grad(g['3-4'])} | {grad(g['5+'])} |"))
    x = it["packsByHolders"]
    quotes += [
        ("IT packs x holders, 2 packs", f"| 2 packs | {cell(x['2 packs, 1 holders'])} | {cell(x['2 packs, 2 holders'])} |"),
        ("IT packs x holders, 3-4 packs", f"| 3-4 packs | {cell(x['3-4 packs, 1 holders'])} | {cell(x['3-4 packs, 2 holders'])} | "
                                          f"{cell(x['3-4 packs, 3-4 holders'])} |"),
        ("IT packs x holders, 5+ packs", f"| 5+ packs | | | {cell(x['5+ packs, 3-4 holders'])} | {cell(x['5+ packs, 5+ holders'])} |"),
        ("IT two-pack group-years with two holders",
         f"{x['2 packs, 2 holders']['groupYears']} of the {x['2 packs, 1 holders']['groupYears'] + x['2 packs, 2 holders']['groupYears']} "
         "two-pack group-years"),
    ]
    ux = us["packsByHolders"]
    quotes.append(("US packs x holders cells",
                   f"2 packs, 1 holder: {ux['2 packs, 1 holders']['pct']:.1f}%, {ux['2 packs, 1 holders']['withBlackout']} of "
                   f"{ux['2 packs, 1 holders']['groupYears']}; 3-4 packs, 2 holders: {ux['3-4 packs, 2 holders']['pct']:.1f}%, "
                   f"{ux['3-4 packs, 2 holders']['withBlackout']} of {ux['3-4 packs, 2 holders']['groupYears']}"))
    ho = fresh["holdout"]
    for y in ("2024", "2025"):
        h = ho[y]
        quotes.append((f"hold-out {y} header", f"| {y} ({h['new_positives']} new blackouts in {h['groups']} groups) |"))
        for rule, label in (("size", "group size (baseline)"), ("holders", "number of holders")):
            m = h[rule]
            quotes.append((f"hold-out {y} {rule}", f"{label} | {m['auc_new_only']:.3f} | {round(m['precision@25_new_only'] * 25)} |"))
        m = h["graph"]
        quotes.append((f"hold-out {y} graph", f"**graph state** | **{m['auc_new_only']:.3f}** | **{round(m['precision@25_new_only'] * 25)}** |"))
    quotes.append(("hold-out all groups",
                   f"AUC {ho['2024']['graph']['auc']:.3f} and {ho['2025']['graph']['auc']:.3f} against "
                   f"{ho['2024']['size']['auc']:.3f} and {ho['2025']['size']['auc']:.3f}; "
                   f"{round(ho['2024']['graph']['precision@25'] * 25)} and {round(ho['2025']['graph']['precision@25'] * 25)} of the top 25 against "
                   f"{round(ho['2024']['size']['precision@25'] * 25)} and {round(ho['2025']['size']['precision@25'] * 25)}"))
    ag = fresh["agentEval"]
    n = ag["questions"]
    for k, label in (("A_no_data", "A. no data"), ("B_official_row", "B. the official AIFA row only"),
                     ("C_graph_mcp", "**C. Relate MCP server (`read_cypher`)**")):
        a = ag[k]
        bold = "**" if k == "C_graph_mcp" else ""
        quotes.append((f"agent eval {k}", f"| {label} | {bold}{a['correct']}/{n}{bold}"))
        quotes.append((f"agent eval {k} on blackouts", f"{bold}{a['correct_on_blackouts']}/{a['blackout_questions']}{bold} | ${a['cost_usd']:.2f} |"))
    for label, value in quotes:
        check(f"README quotes {label}", value in readme, value)

    check("strict tier is inside the listed tier (IT, US)",
          ih["strictEpisodes"] <= ih["episodes"] and uh["strictEpisodes"] <= uh["episodes"]
          and ih["strictLongest"] <= ih["longest"] and uh["strictLongest"] <= uh["longest"])
    check("README keeps the old overclaims out",
          not any(s in readme for s in ("interchangeable pack by law", "is one actually on the shelf", "no interchangeable pack available")))

    for c in ("IT", "US"):
        g = fresh[c]["holderGradient"]
        check(f"{c}: blackout rate falls with more holders", g["2"]["pct"] > g["3-4"]["pct"] > g["5+"]["pct"],
              f"{g['2']['pct']} > {g['3-4']['pct']} > {g['5+']['pct']}")
    for y in ("2024", "2025"):
        h = ho[y]
        check(f"hold-out {y}: graph rule beats size and holders on all groups (AUC), as the README says",
              h["graph"]["auc"] > max(h["size"]["auc"], h["holders"]["auc"]))
        check(f"hold-out {y}: graph rule has the most new blackouts in its top 25, as the README says",
              h["graph"]["precision@25_new_only"] > max(h["size"]["precision@25_new_only"], h["holders"]["precision@25_new_only"]))
    check("hold-out new-only AUC: graph better in 2024 and below size in 2025, as the README says",
          ho["2024"]["graph"]["auc_new_only"] > ho["2024"]["size"]["auc_new_only"]
          and ho["2025"]["graph"]["auc_new_only"] < ho["2025"]["size"]["auc_new_only"])
    check("forecast unchanged since publication", fresh["forecastSha256"] == PUBLISHED_FORECAST_SHA)

    width = max(len(n) for n, _, _ in checks)
    for name, ok, detail in checks:
        print(f"{'ok  ' if ok else 'FAIL'} {name:<{width}}  {detail}")
    failed = [n for n, ok, _ in checks if not ok]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
