"""Italy, step 2: equivalence groups over time from AIFA transparency lists.

Usage: python -I pipeline/it_groups.py <lists_dir> <out.csv>

Input: AIFA "Liste di trasparenza" (CC BY 4.0). AIFA's site only serves the
current list; earlier monthly lists come from Internet Archive captures of the
same official URL (files named lista_YYYYMMDD.csv by capture date; some are
gzip-compressed). Every list names, for each interchangeable pack (AIC), its
equivalence group code, active substance, ATC, holder ("Ditta") and the
reference pack description.

Output: one row per (list_date, group, aic).
"""
import csv
import gzip
import io
import re
import sys
from pathlib import Path

COLS = ["list_date", "group", "aic", "product", "pack", "holder", "atc", "substance", "reference"]


def read_list(path):
    raw = path.read_bytes()
    try:
        raw = gzip.decompress(raw)
    except OSError:
        pass
    text = raw.decode("cp1252", errors="replace")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    head = [h.strip().lower() for h in rows[0]]

    def col(prefix):
        for i, h in enumerate(head):
            if h.startswith(prefix):
                return i
        raise KeyError(f"{path.name}: no column starting with {prefix!r}: {head}")

    ix = {k: col(p) for k, p in [("substance", "principio attivo"), ("reference", "confezione di riferimento"),
                                ("atc", "atc"), ("aic", "aic"), ("product", "farmaco"), ("pack", "confezione"),
                                ("holder", "ditta"), ("group", "codice gruppo")]}
    # "confezione" also prefixes "confezione di riferimento": take the exact one
    ix["pack"] = head.index("confezione")
    for r in rows[1:]:
        if len(r) <= max(ix.values()) or not r[ix["group"]].strip():
            continue
        yield {k: r[i].strip() for k, i in ix.items()}


def main():
    src, out = Path(sys.argv[1]), sys.argv[2]
    n = 0
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for p in sorted(src.glob("lista_*.csv")):
            m = re.search(r"(\d{4})(\d{2})(\d{2})", p.name)
            date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
            k = 0
            for r in read_list(p):
                aic = re.sub(r"\D", "", r["aic"]).zfill(9)[-9:]
                w.writerow([date, r["group"], aic, r["product"], r["pack"], r["holder"].upper(), r["atc"],
                            r["substance"], r["reference"]])
                k += 1
            n += k
            print(f"{p.name}: {k} packs", flush=True)
    print(f"done: {n} rows")


if __name__ == "__main__":
    main()
