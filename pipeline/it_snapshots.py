"""Italy, step 1: flatten every AIFA shortage-list snapshot into one CSV.

Usage: python -I pipeline/it_snapshots.py <archive_dir> <out.csv> [live_dir]

live_dir holds dated copies of AIFA's current list (elenco_YYYYMMDD.csv): the
ones we save ourselves plus Internet Archive captures of the same URL. They
extend the archive (which ends on 30/12/2025) to today.

Input: AIFA "Elenco dei farmaci carenti" yearly archives 2018-2025
(https://www.aifa.gov.it/en/farmaci-carenti, CC BY 4.0). Each archive holds
the list as published (twice a week), one Excel file per publication, plus
derived sub-lists (imported medicines, vaccines, "with equivalents"...) that
we skip: the main list already contains those packs.

Output: one row per (snapshot date, AIC pack), columns in COLS.
"""
import csv
import datetime as dt
import io
import re
import sys
import zipfile
from pathlib import Path

import openpyxl

COLS = ["snapshot", "aic", "name", "substance", "form", "holder", "start", "end",
        "equivalent", "reason", "advice", "note", "class", "atc"]

# Header spellings seen across 2018-2025, normalised (lower case, letters only).
HEAD = {
    "nomemedicinale": "name", "nomecommerciale": "name",
    "codiceaic": "aic", "aic": "aic",
    "principioattivo": "substance",
    "formafarmaceuticaedosaggio": "form", "formafarmaceutica": "form", "formafarmaceuticadosaggio": "form",
    "titolareaic": "holder",
    "datainizio": "start",
    "finepresunta": "end", "datadifinepresunta": "end", "datafinepresunta": "end",
    "equivalente": "equivalent", "equivalenti": "equivalent",
    "motivazioni": "reason", "motivazione": "reason",
    "suggerimentiindicazioniaifa": "advice", "suggerimenti": "advice",
    "notaaifa": "note", "note": "note",
    "classedirimborsabilita": "class",
    "codiceatc": "atc", "atc": "atc",
}
# Sub-lists and AIFA's own test files ("prova") that sit next to the full list.
SKIP = ("importa", "vaccin", "equivalent", "alternativ", "trattamento", "prova", "autorizzat", "blocco", "ridott")


def norm(s):
    s = str(s or "").lower()
    s = s.replace("à", "a").replace("è", "e").replace("é", "e").replace("ì", "i").replace("ò", "o").replace("ù", "u")
    return re.sub(r"[^a-z]", "", s)


def head_key(cell):
    n = norm(cell)
    if n in HEAD:
        return HEAD[n]
    for k, v in HEAD.items():  # e.g. "datadifinepresuntadellacarenza"
        if len(k) >= 8 and n.startswith(k):
            return v
    return None


def as_date(v):
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, str):
        m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", v)
        if m:
            try:
                return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
            except ValueError:
                return ""
    return ""


def snapshot_date(path):
    # use the file name's date; folder names carry the same date
    m = re.findall(r"(\d{2})[._](\d{2})[._](\d{4})", path)
    if not m:
        return ""
    d, mo, y = m[-1]
    try:
        return dt.date(int(y), int(mo), int(d)).isoformat()
    except ValueError:
        return ""


def is_main_list(path):
    n = path.lower()
    base = n.rsplit("/", 1)[-1]
    return base.endswith(".xlsx") and ("carent" in base or "assent" in base) and not any(k in base for k in SKIP)


def rows_of(data):
    ws = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0]
    ws.reset_dimensions()  # some files declare a 1-column sheet; read the real cells
    colmap = None
    for r in ws.iter_rows(values_only=True):
        if colmap is None:
            keys = {i: head_key(c) for i, c in enumerate(r)}
            if "aic" in keys.values() and "name" in keys.values():
                colmap = {i: k for i, k in keys.items() if k}
            continue
        rec = {}
        for i, k in colmap.items():
            if i < len(r) and k not in rec:
                rec[k] = r[i]
        if rec.get("aic"):
            yield rec


def main():
    arch, out = Path(sys.argv[1]), sys.argv[2]
    # Several candidate files can exist for one publication date (old and new
    # formats from Nov 2023, partial lists). The full list is a superset of the
    # others, so for each date we keep the candidate with the most rows.
    best = {}  # snapshot -> (rows, source)
    for zp in sorted(arch.glob("archivio_carenze_*.zip")):
        z = zipfile.ZipFile(zp)
        for name in sorted(z.namelist()):
            if not is_main_list(name):
                continue
            snap = snapshot_date(name)
            if not snap:
                continue
            year = re.search(r"(\d{4})", zp.name).group(1)
            if snap[:4] != year:
                # AIFA typo seen in the 2024 archive: folder "08_26.01.2023" is
                # 26/01/2024. The archive year wins; logged for the record.
                print(f"year fixed {snap} -> {year}{snap[4:]}: {zp.name}:{name}", file=sys.stderr)
                snap = year + snap[4:]
            try:
                recs = list(rows_of(z.read(name)))
            except Exception as e:
                print(f"skip {zp.name}:{name}: {e}", file=sys.stderr)
                continue
            if recs and (snap not in best or len(recs) > len(best[snap][0])):
                best[snap] = (recs, f"{zp.name}:{name}")
        print(f"{zp.name}: {len(best)} snapshots so far", flush=True)
    if len(sys.argv) > 3:
        for lp in sorted(Path(sys.argv[3]).glob("elenco_*.csv")):
            m = re.search(r"elenco_(\d{4})(\d{2})(\d{2})", lp.name)
            snap = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
            text = lp.read_bytes().decode("cp1252", errors="replace")
            rows = list(csv.reader(io.StringIO(text), delimiter=";"))
            hi = next(i for i, r in enumerate(rows) if any(head_key(c) == "aic" for c in r))
            colmap = {i: head_key(c) for i, c in enumerate(rows[hi]) if head_key(c)}
            recs = []
            for r in rows[hi + 1:]:
                rec = {}
                for i, k in colmap.items():
                    if i < len(r) and k not in rec:
                        rec[k] = r[i]
                if rec.get("aic"):
                    recs.append(rec)
            if snap not in best or len(recs) > len(best[snap][0]):
                best[snap] = (recs, f"live:{lp.name}")
        print(f"live lists: {len(best)} snapshots so far", flush=True)
    n_rows = 0
    with open(out, "w", newline="", encoding="utf-8") as f, open(out + ".sources.csv", "w", newline="", encoding="utf-8") as fs:
        w = csv.writer(f)
        w.writerow(COLS)
        ws = csv.writer(fs)
        ws.writerow(["snapshot", "rows", "source"])
        for snap in sorted(best):
            recs, src = best[snap]
            ws.writerow([snap, len(recs), src])
            for r in recs:
                aic = re.sub(r"\D", "", str(r.get("aic", ""))).zfill(9)[-9:]
                w.writerow([snap, aic, r.get("name") or "", r.get("substance") or "", r.get("form") or "",
                            r.get("holder") or "", as_date(r.get("start")), as_date(r.get("end")),
                            str(r.get("equivalent") or "").strip(), r.get("reason") or "", r.get("advice") or "",
                            r.get("note") or "", r.get("class") or "", r.get("atc") or ""])
                n_rows += 1
    print(f"done: {len(best)} snapshots, {n_rows} rows")


if __name__ == "__main__":
    main()
