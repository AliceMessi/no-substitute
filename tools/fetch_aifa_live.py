"""Save today's AIFA shortage list as a dated copy (elenco_YYYYMMDD.csv, date taken
from the list's own "aggiornato al" line). Run it twice a week: AIFA publishes on
Tuesdays and Fridays. Usage: python -I tools/fetch_aifa_live.py <live_dir>
"""
import hashlib
import re
import sys
import urllib.request
from pathlib import Path

URL = "https://www.aifa.gov.it/documents/20142/847339/elenco_medicinali_carenti.csv"


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "open-data-research/0.1"})
    raw = urllib.request.urlopen(req, timeout=120).read()
    m = re.search(r"aggiornato al (\d{2})/(\d{2})/(\d{4})", raw.decode("cp1252", errors="replace"))
    if not m:
        raise SystemExit("could not read the list date; not saving")
    path = out / f"elenco_{m.group(3)}{m.group(2)}{m.group(1)}.csv"
    if path.exists():
        print(f"{path.name} already saved")
        return
    path.write_bytes(raw)
    print(f"saved {path.name} sha256 {hashlib.sha256(raw).hexdigest()}")


if __name__ == "__main__":
    main()
