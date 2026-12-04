"""United States: graph tables (CSV) with the same schema as Italy (pipeline/it_tables.py).

Usage:
  python -I pipeline/us_tables.py <raw/us> <data/us> [--live FILE=YYYY-MM-DD] [--no-fetch] [--wide] [--raw-units]

Inputs in <raw/us> (all public, see docs/PLAN.md for licences):
  wayback_csv/*.csv                       Internet Archive captures of FDA's drug-shortage CSV (name = capture timestamp)
  ndctext/product.txt                     FDA NDC Directory (products)
  drug-orangebook-0001-of-0001.json.zip   openFDA Orange Book (application number -> applicant)
  rxnav_cache/                            RxNav answers (created here; delete it to refresh)
  --live FILE=DATE                        optional: a CSV downloaded from FDA directly, used as the snapshot of DATE
  --no-fetch                              never call RxNav: use the cache only (ATC stays empty where the cache has nothing)
  --wide                                  also count Limited Availability as short (the earlier probe's "wide" definition)
  --raw-units                             do not convert ug/g to mg in strengths (the earlier probe's grouping; only
                                          useful to reproduce its numbers: it splits identical strengths in two groups)

How the US maps onto the Italian tables:
  group   equivalence group = (active ingredients, strength per unit, dosage-form family, route family) from the
          NDC Directory. Ingredients are read at the RxNorm ingredient level, so that salts and hydrates of one
          molecule fall together (see ingredient_key: "DEXTROSE MONOHYDRATE", "DEXTROSE, UNSPECIFIED FORM" and
          "DEXTROSE" are one ingredient). A plain SOLUTION, EMULSION or SUSPENSION given by a parenteral route is the
          same family as the INJECTION form. Code = "G" + first 10 hex digits of sha1("ingredients|strength|form|
          route"); the readable text is in groups.reference.
  aic     supply unit = one application inside one group: "<APPLICATION>|<GROUP CODE>", e.g. "ANDA075826|G0123456789".
          APPLICATION is the NDC Directory application number (NDA/ANDA/BLA + digits; an authorised generic shares
          the NDA of its brand; repackagers collapse into their source application). Unapproved drugs have no
          application: "UNAPPROVED:<LABELER>". Package NDCs are only used to read the shortage list.
  holder  applicant from the Orange Book, or the labeler when the application is not there (BLA, unapproved).
  atc     WHO ATC level 5 from RxNav (RxClass byDrugName -> ingredient -> RxNorm property "ATC"); single
          substances only; when an ingredient has several codes the route picks one (see pick_atc).
  class   NDC marketing category (NDA, ANDA, BLA, NDA AUTHORIZED GENERIC, UNAPPROVED ...).

Shortage logic (FDA lists package NDCs with Available / Limited Availability / Unavailable, status Current /
To Be Discontinued / Resolved; the vocabulary is standard only from 2024-05-07, so history starts there):
  pack state  A = Available or Resolved, or anything we cannot read (conservative);
              L = Limited Availability; U = Unavailable; D = To Be Discontinued.
  unit SHORT  on a snapshot = it has listed packs, none is A, and at least one is U or D.
              A unit with no pack on the list is available.
  group BLACKOUT on a snapshot = 2+ units marketed that day (NDC marketing dates) and every one of them is SHORT,
              unless FDA lists, under the same generic name, an Available pack that we could not match to the
              NDC Directory or that we matched to a group with the same strength (guard). "Consecutive" means
              consecutive snapshots we have (captures are irregular), never more than MAX_GAP days apart.
  strict tier blackouts_strict.csv: every listed pack of every unit is Unavailable or To Be Discontinued
              (no Available and no Limited Availability pack): "none even limited".
  composition all_temporary / some_permanent / all_permanent (every unit only To Be Discontinued on every
              snapshot of the episode: a market exit, excluded by the queries), as in Italy.
"""
import csv
import hashlib
import io
import json
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ERA_START = "2024-05-07"  # first capture with the standard availability vocabulary
MIN_STANDARD = 0.95  # share of current rows that must use it, or the snapshot is skipped
APPROVED = ("NDA", "ANDA", "NDA AUTHORIZED GENERIC", "BLA")
IMPORT_RE = re.compile(r"\bimport", re.I)
MASS_UNITS = "--raw-units" not in sys.argv  # --raw-units keeps the units as written (the earlier probe's grouping)
RXNAV = "https://rxnav.nlm.nih.gov/REST/"
RXNAV_GAP = 0.22  # seconds between two requests, over all threads: under 5 per second
RXNAV_THREADS = 4
# Two snapshots further apart than this never count as consecutive (as in Italy, pipeline/it_rules.py).
MAX_GAP = 35


# ---------- names and keys ----------
def norm_co(s):
    """Company key: the same firm is spelled in many ways across the Orange Book and the NDC Directory."""
    s = re.sub(r"[^A-Z0-9 ]", " ", s.upper())
    s = re.sub(r"\b(INC|LLC|LTD|LIMITED|CORP|CORPORATION|CO|COMPANY|USA|US|PHARMACEUTICALS?|PHARMA|LABORATORIES|LABS|"
               r"HOLDINGS?|PRIVATE|PVT|INTERNATIONAL|GMBH|SA|AG|THE)\b", " ", s)
    return " ".join(s.split())[:18]


def form_family(f):
    f = f.upper()
    if f.startswith("INJECTION"):
        if "EXTENDED" in f or "LIPOSOM" in f or "LIPID" in f:
            return f
        if "EMULSION" in f:
            return "INJ EMULSION"
        if "SUSPENSION" in f:
            return "INJ SUSPENSION"
        if "POWDER" in f:
            return "INJ POWDER"
        return "INJ SOLUTION"
    if f in ("TABLET", "TABLET, FILM COATED", "TABLET, COATED", "TABLET, SUGAR COATED"):
        return "TABLET"
    if f in ("CAPSULE", "CAPSULE, GELATIN COATED", "CAPSULE, LIQUID FILLED"):
        return "CAPSULE"
    return f


PARENTERAL = {"INTRAVENOUS", "INTRAMUSCULAR", "SUBCUTANEOUS", "PARENTERAL", "EPIDURAL", "INFILTRATION", "PERINEURAL",
              "SOFT TISSUE", "RETROBULBAR"}


def route_family(r):
    parts = [x.strip() for x in r.upper().split(";") if x.strip()]
    if parts and all(p in PARENTERAL or p.startswith("INTRA") for p in parts):
        return "PARENTERAL"
    return "; ".join(sorted(parts))


TO_MG = {"kg": 1e6, "g": 1e3, "mg": 1.0, "ug": 1e-3, "mcg": 1e-3, "ng": 1e-6}


def strengths(nums, units):
    """'2.5', 'mg/.5mL' -> ['5 mg/mL']: strength per unit, so that vial sizes fall in the same group.
    Masses are turned into mg, so that '5 ug/mL' and '.005 mg/mL' are the same strength."""
    out = []
    ns, us = nums.split(";"), units.split(";")
    for i, n in enumerate(ns):
        u = us[i].strip() if i < len(us) else ""
        try:
            v = float(n)
        except ValueError:
            out.append((n.strip() + " " + u).strip())
            continue
        m = re.match(r"^(.+?)/([\d.]*)\s*(.+)$", u)
        if m:
            den = float(m.group(2)) if m.group(2) not in ("", ".") else 1.0
            v, u = v / den, m.group(1) + "/" + m.group(3)
        head, sep, tail = u.partition("/")
        if MASS_UNITS and head in TO_MG:
            v, u = v * TO_MG[head], "mg" + sep + tail
        out.append(("%.5g" % v) + " " + u)
    return out


# Salt and hydrate words that RxNorm drops at the ingredient (IN) level. Esters (propionate, decanoate,
# cypionate...) are not here: they are different products.
SALT_WORDS = {"HYDROCHLORIDE", "DIHYDROCHLORIDE", "HCL", "HYDROBROMIDE", "SULFATE", "BISULFATE", "PHOSPHATE",
              "SODIUM", "DISODIUM", "POTASSIUM", "CALCIUM", "MAGNESIUM", "ACETATE", "CITRATE", "TARTRATE", "BITARTRATE",
              "MALEATE", "FUMARATE", "SUCCINATE", "MESYLATE", "BESYLATE", "TOSYLATE", "HYCLATE", "LACTATE",
              "GLUCONATE", "BROMIDE", "CHLORIDE", "NITRATE", "MONOHYDRATE", "DIHYDRATE", "TRIHYDRATE", "HEMIHYDRATE",
              "SESQUIHYDRATE", "PENTAHYDRATE", "HEPTAHYDRATE", "ANHYDROUS"}
# RxNorm names this ingredient "glucose"; FDA and the NDC Directory say "dextrose", and RxClass does not resolve
# "dextrose" by name. One spelling for both.
SYNONYMS = {"GLUCOSE": "DEXTROSE"}


def strip_salt(name):
    """'CLINDAMYCIN PHOSPHATE' -> 'CLINDAMYCIN'; 'DEXTROSE, UNSPECIFIED FORM' -> 'DEXTROSE'. Trailing salt words go only
    when the name does not start with one: 'SODIUM CHLORIDE' and 'POTASSIUM CHLORIDE' stay as they are."""
    n = re.sub(r",?\s*UNSPECIFIED(\s+FORM)?\s*$", "", name.upper()).strip()
    words = n.split()
    if words and words[0] not in SALT_WORDS:
        while len(words) > 1 and words[-1] in SALT_WORDS:
            words.pop()
    return " ".join(words)


def ingredient_key(name, rx):
    """Substance name as listed -> RxNorm ingredient name (upper case). The ingredient comes from RxNav (RxClass,
    cached; with --no-fetch only the cache is read) for the name as listed, then for the name without its salt;
    when RxNav has neither, the name without its salt is the key."""
    stripped = strip_salt(name)
    for cand in (name, stripped):
        found = rx.ingredient_name(cand) if rx else None
        if found:
            return SYNONYMS.get(found.upper(), found.upper())
    return SYNONYMS.get(stripped, stripped)


def group_code(key):
    return "G" + hashlib.sha1("|".join(key).encode("utf-8")).hexdigest()[:10]


def iso(s):
    """'20240328' or '03/28/2024' -> '2024-03-28'; '' when it is not a date."""
    s = (s or "").strip()
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s)
    if m:
        y, mo, d = m.groups()
    else:
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
        if not m:
            return ""
        mo, d, y = m.groups()
    try:
        return date(int(y), int(mo), int(d)).isoformat()
    except ValueError:
        return ""


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


# ---------- inputs ----------
def read_orange_book(path):
    """digits of the application number -> applicant full name."""
    out = {}
    z = zipfile.ZipFile(path)
    for rec in json.loads(z.read(z.namelist()[0]))["results"]:
        for p in rec.get("products", []):
            n = (p.get("application_number") or "").lstrip("0")
            name = clean(p.get("application_full_name") or p.get("application_name") or "").upper()
            if n and name:
                out[n] = name
    return out


def read_ndc(path, orange, rx=None):
    """-> prod (product NDC -> (group key, application)), units ((key, application) -> dict),
    listed (group key -> single-substance names as the directory spells them)."""
    prod, units, listed = {}, {}, defaultdict(set)
    ing = {}
    with open(path, encoding="cp1252", errors="replace", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if r["PRODUCTTYPENAME"] != "HUMAN PRESCRIPTION DRUG" or r["NDC_EXCLUDE_FLAG"] != "N":
                continue
            raw_subs = [clean(s).upper() for s in (r["SUBSTANCENAME"] or "").split(";") if s.strip()]
            if not raw_subs:
                continue
            for s in raw_subs:
                if s not in ing:
                    ing[s] = ingredient_key(s, rx)
            subs = [ing[s] for s in raw_subs]
            st = strengths(r["ACTIVE_NUMERATOR_STRENGTH"] or "", r["ACTIVE_INGRED_UNIT"] or "")
            pairs = sorted(zip(subs, st + [""] * len(subs)))
            route = route_family(r["ROUTENAME"] or "")
            form = form_family(r["DOSAGEFORMNAME"])
            if route == "PARENTERAL" and form in ("SOLUTION", "EMULSION", "SUSPENSION"):
                form = "INJ " + form  # "SOLUTION; INTRAVENOUS" is the same family as "INJECTION, SOLUTION"
            key = (" + ".join(p[0] for p in pairs), " + ".join(p[1] for p in pairs), form, route)
            if len(raw_subs) == 1:
                listed[key].add(raw_subs[0])
            cat = r["MARKETINGCATEGORYNAME"]
            digits = re.sub(r"\D", "", r["APPLICATIONNUMBER"] or "").lstrip("0")
            labeler = clean(r["LABELERNAME"])
            if cat in APPROVED and digits:
                app = re.sub(r"[^A-Z0-9]", "", r["APPLICATIONNUMBER"].upper())
                # The Orange Book has no biologics: a BLA number can equal the digits of an unrelated NDA.
                holder = (orange.get(digits) if cat != "BLA" else None) or labeler.upper()
            else:
                app = "UNAPPROVED:" + norm_co(labeler)
                holder = labeler.upper()
            prod[r["PRODUCTNDC"]] = (key, app)
            u = units.setdefault((key, app), {"start": "9999-12-31", "end": "", "open": False, "holder": holder,
                                              "cats": Counter(), "names": Counter(), "forms": Counter()})
            u["start"] = min(u["start"], iso(r["STARTMARKETINGDATE"]) or "1900-01-01")
            end = iso(r["ENDMARKETINGDATE"])
            if end:
                u["end"] = max(u["end"], end)
            else:
                u["open"] = True
            u["cats"][cat] += 1
            u["names"][clean(r["PROPRIETARYNAME"]) or clean(r["NONPROPRIETARYNAME"])] += 1
            u["forms"][clean(r["DOSAGEFORMNAME"]) + "; " + clean(r["ROUTENAME"])] += 1
    for u in units.values():
        if u["open"]:
            u["end"] = "9999-12-31"
        u["hkey"] = norm_co(u["holder"])
    # One display name per company key, so that counting holder names equals counting companies.
    names = defaultdict(Counter)
    for u in units.values():
        names[u["hkey"]][u["holder"]] += 1
    for u in units.values():
        u["holder"] = sorted(names[u["hkey"]].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return prod, units, listed


def ndc_variants(ndc):
    """Package NDC as FDA prints it -> possible product NDCs (the directory drops or keeps leading zeros)."""
    a = ndc.split("-")
    v = [a[0] + "-" + a[1]]
    if a[0].startswith("0") and len(a[0]) == 5:
        v.append(a[0].lstrip("0") + "-" + a[1])
    if a[1].startswith("0"):
        v.append(a[0] + "-" + a[1].lstrip("0"))
    if len(a[0]) == 4:
        v.append("0" + a[0] + "-" + a[1])
    if len(a[1]) == 3:
        v.append(a[0] + "-0" + a[1])
    return v


def read_snapshot(path):
    t = Path(path).read_text(encoding="utf-8", errors="replace").lstrip()
    return [{k.strip(): clean(v) for k, v in r.items() if k} for r in csv.DictReader(io.StringIO(t), skipinitialspace=True)]


def pack_state(r):
    status = r.get("Status", "").lower()
    if status.startswith("to be disc"):
        return "D"
    if status == "resolved":
        return "A"
    a = r.get("Availability Information", "").lower()
    if a.startswith(("unavail", "unvail")):
        return "U"
    if a.startswith("limited avail"):
        return "L"
    return "A"  # "Available" and every free text we cannot read


def is_standard(r):
    return r.get("Availability Information", "").lower() in ("available", "unavailable", "unvailable", "limited availability")


def read_snapshots(raw, live):
    files = [(iso(p.name[:8]), p) for p in sorted((raw / "wayback_csv").glob("*.csv"))]
    files += [(d, Path(p)) for p, d in live]
    by_day, skipped = {}, []
    for day, p in sorted(files, key=lambda x: (x[0], x[1].name)):  # the last capture of a day wins
        if not day or day < ERA_START:
            continue
        rows = read_snapshot(p)
        cur = [r for r in rows if r.get("Status", "").lower() == "current"]
        if not cur or sum(map(is_standard, cur)) / len(cur) < MIN_STANDARD:
            skipped.append(day)
            continue
        by_day[day] = rows
    return by_day, skipped


# ---------- RxNav (ATC) ----------
class RxNav:
    def __init__(self, cache, fetch):
        self.cache, self.fetch = cache, fetch
        self.calls = self.failed = 0
        self.lock, self.next_slot = threading.Lock(), 0.0
        cache.mkdir(parents=True, exist_ok=True)

    def wait_for_slot(self):
        with self.lock:
            now = time.time()
            slot = max(self.next_slot, now)
            self.next_slot = slot + RXNAV_GAP
        time.sleep(max(0.0, slot - now))

    def get(self, path):
        f = self.cache / (hashlib.sha1(path.encode()).hexdigest()[:20] + ".json")
        if f.exists():
            try:
                return json.loads(f.read_text(encoding="utf-8"))["body"]
            except (ValueError, KeyError):
                pass  # a broken cache file: fetch it again
        if not self.fetch:
            return None
        for attempt in range(3):
            try:
                self.wait_for_slot()
                req = urllib.request.Request(RXNAV + path, headers={"User-Agent": "us-tables/1.0 (research; stdlib urllib)"})
                body = json.loads(urllib.request.urlopen(req, timeout=40).read().decode("utf-8"))
                self.calls += 1
                tmp = f.with_suffix(f".{threading.get_ident()}.tmp")
                tmp.write_text(json.dumps({"path": path, "body": body}), encoding="utf-8")
                tmp.replace(f)
                return body
            except Exception:  # network or JSON trouble: wait and retry, then give up on this name
                time.sleep(3 * (attempt + 1))
        self.failed += 1
        return None

    def ingredient(self, name):
        """Substance name (often a salt) -> RxNorm ingredient rxcui, through RxClass with ATC as the source."""
        body = self.get("rxclass/class/byDrugName.json?drugName=" + urllib.parse.quote(name.lower(), safe="") + "&relaSource=ATC")
        items = ((body or {}).get("rxclassDrugInfoList") or {}).get("rxclassDrugInfo") or []
        ins = {}
        for it in items:
            c = it.get("minConcept") or {}
            if c.get("tty") == "IN" and re.fullmatch(r"\d+", str(c.get("rxcui", ""))):
                ins[str(c["rxcui"])] = str(c.get("name", "")).lower()
        if not ins:
            return None
        inside = sorted(k for k, v in ins.items() if v and v in name.lower())
        return (inside or sorted(ins))[0]

    def ingredient_name(self, name):
        """Substance name -> RxNorm ingredient name, or None (the same lookup as ingredient())."""
        body = self.get("rxclass/class/byDrugName.json?drugName=" + urllib.parse.quote(name.lower(), safe="") + "&relaSource=ATC")
        items = ((body or {}).get("rxclassDrugInfoList") or {}).get("rxclassDrugInfo") or []
        ins = {}
        for it in items:
            c = it.get("minConcept") or {}
            if c.get("tty") == "IN" and re.fullmatch(r"\d+", str(c.get("rxcui", ""))) and c.get("name"):
                ins[str(c["rxcui"])] = str(c["name"]).lower()
        if not ins:
            return None
        inside = sorted(k for k, v in ins.items() if v in name.lower())
        return ins[(inside or sorted(ins))[0]]

    def atc_codes(self, name):
        rxcui = self.ingredient(name)
        if not rxcui:
            return []
        body = self.get(f"rxcui/{rxcui}/property.json?propName=ATC")
        props = ((body or {}).get("propConceptGroup") or {}).get("propConcept") or []
        return sorted({str(p.get("propValue", "")).upper() for p in props
                       if re.fullmatch(r"[A-Z]\d{2}[A-Z]{2}\d{2}", str(p.get("propValue", "")).upper())})


# Route -> ATC groups meant for that route. Everything else counts as systemic.
LOCAL_ROUTES = [("OPHTHALMIC", ("S01", "S03")), ("AURICULAR", ("S02", "S03")), ("NASAL", ("R01",)),
                ("RESPIRATORY", ("R03", "R")), ("VAGINAL", ("G01", "G02")), ("RECTAL", ("A07", "C05", "A06")),
                ("TOPICAL", ("D", "M02", "C05")), ("CUTANEOUS", ("D",)), ("DENTAL", ("A01",)), ("PERIODONTAL", ("A01",))]
LOCAL_ATC = ("D", "S", "R01", "R02", "A01", "C05", "G01", "M02")


def pick_atc(codes, route):
    """One ATC code for a group. Several codes for one ingredient mean several uses: keep the one for this route,
    otherwise the first systemic code in alphabetical order (a rule of thumb, not a clinical statement)."""
    if not codes:
        return ""
    for word, prefixes in LOCAL_ROUTES:
        if word in route:
            for p in prefixes:
                hit = [c for c in codes if c.startswith(p)]
                if hit:
                    return hit[0]
    systemic = [c for c in codes if not c.startswith(LOCAL_ATC)]
    return (systemic or codes)[0]


# ---------- main ----------
def bucket(n):
    return "1" if n == 1 else "2" if n == 2 else "3-4" if n <= 4 else "5+"


def days_between(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    raw, out = Path(args[0]), Path(args[1])
    live = []
    for i, a in enumerate(sys.argv):
        if a == "--live":
            p, d = sys.argv[i + 1].rsplit("=", 1)
            live.append((p, date.fromisoformat(d).isoformat()))
    fetch = "--no-fetch" not in sys.argv
    wide = "--wide" in sys.argv
    out.mkdir(parents=True, exist_ok=True)

    orange = read_orange_book(raw / "drug-orangebook-0001-of-0001.json.zip")
    rx = RxNav(raw / "rxnav_cache", fetch)
    prod, units, listed_names = read_ndc(raw / "ndctext" / "product.txt", orange, rx)
    by_group = defaultdict(dict)  # key -> application -> unit
    for (key, app), u in units.items():
        by_group[key][app] = u
    codes = {key: group_code(key) for key in by_group}
    assert len(set(codes.values())) == len(codes), "group code collision: lengthen the hash in group_code()"

    snaps_rows, skipped = read_snapshots(raw, live)
    snaps = sorted(snaps_rows)
    idx = {s: i for i, s in enumerate(snaps)}
    first_snap, last_snap = snaps[0], snaps[-1]

    # ----- state of every listed unit on every snapshot -----
    listed = {}  # snapshot -> (key, app) -> {"states": [...], "rows": [...]}
    guard = {}  # snapshot -> group keys with an Available pack elsewhere under the same FDA generic name (docstring)
    match = {}
    for s in snaps:
        per = defaultdict(lambda: {"states": [], "rows": []})
        names_of = defaultdict(set)
        available = defaultdict(set)  # FDA generic name -> strengths of its Available packs (None: not matched)
        hit_rows = 0
        for r in snaps_rows[s]:
            st = pack_state(r)
            hit = False
            for n in re.findall(r"\d{4,5}-\d{3,4}-\d{1,2}", r.get("Presentation", "")):
                p = next((prod[v] for v in ndc_variants(n) if v in prod), None)
                if p:
                    per[p]["states"].append(st)
                    per[p]["rows"].append(r)
                    names_of[p[0]].add(r.get("Generic Name", ""))
                    if st == "A":
                        available[r.get("Generic Name", "")].add(p[0][1])
                    hit = True
            hit_rows += hit
            if not hit and st == "A":
                available[r.get("Generic Name", "")].add(None)
        listed[s] = dict(per)
        guard[s] = {k for k, ns in names_of.items()
                    if any(None in available.get(n, ()) or k[1] in available.get(n, ()) for n in ns)}
        match[s] = (hit_rows, len(snaps_rows[s]))

    def short(states):
        """The definition used in the tables: no Available pack, at least one Unavailable or To Be Discontinued."""
        return bool(states) and "A" not in states and (wide or "U" in states or "D" in states)

    def strict_short(states):
        """Strict tier: every listed pack Unavailable or To Be Discontinued (none Available, none Limited)."""
        return bool(states) and all(x in "UD" for x in states)

    def probe_state(states):
        """The earlier probe's unit states, kept to compare its 'strict' and 'wide' numbers."""
        if not states or "A" in states:
            return "A"
        if all(x == "D" for x in states):
            return "D"
        return "U" if all(x in "UD" for x in states) else "L"

    # ----- shortage episodes per unit -----
    unit_days = defaultdict(dict)  # (key, app) -> snapshot -> rows
    for s in snaps:
        for ua, d in listed[s].items():
            if short(d["states"]):
                unit_days[ua][s] = d
    shortage_rows = []
    for ua, days in unit_days.items():
        ss = sorted(days)
        run = [ss[0]]
        for s in ss[1:] + [None]:
            if s is not None and idx[s] == idx[run[-1]] + 1 and days_between(run[-1], s) <= MAX_GAP:
                run.append(s)
                continue
            rows = [r for x in run for r in days[x]["rows"]]
            reasons = Counter(r.get("Reason for Shortage", "") for r in rows if r.get("Reason for Shortage"))
            if reasons:
                reason = reasons.most_common(1)[0][0]
            else:  # FDA gives no reason for discontinuations: keep its status as the reason
                reason = "To Be Discontinued" if all(x == "D" for d in run for x in days[d]["states"]) else ""
            starts = [iso(r.get("Initial Posting Date", "")) for r in rows]
            advice_all = " ".join(sorted({r.get("Related Information", "") for r in rows}))
            last_advice = Counter(r.get("Related Information", "") for r in days[run[-1]]["rows"] if r.get("Related Information"))
            shortage_rows.append([ua, run[0], run[-1], len(run), min((x for x in starts if x), default=""), reason, "",
                                  int(bool(IMPORT_RE.search(advice_all))),
                                  (last_advice.most_common(1)[0][0] if last_advice else "")[:400]])
            if s is not None:
                run = [s]

    # ----- group states per snapshot (as it_blackouts.py) -----
    exposure = defaultdict(lambda: defaultdict(set))
    hit = defaultdict(lambda: defaultdict(set))
    day_rows, strict_days = [], []
    probe_hit = {"strict": set(), "tables": set(), "wide": set()}  # groups with a blackout, any number of units
    for s in snaps:
        listed_keys = defaultdict(list)
        for (key, app) in listed[s]:
            listed_keys[key].append(app)
        for key, apps in by_group.items():
            members = [a for a, u in apps.items() if u["start"] <= s <= u["end"]]
            if len(members) >= 2:
                exposure[s[:4]][bucket(len({apps[a]["hkey"] for a in members}))].add(key)
            if key not in listed_keys or not members:
                continue
            states = {a: listed[s].get((key, a), {"states": []})["states"] for a in members}
            ok = key not in guard[s]
            ps = [probe_state(v) for v in states.values()]
            if ok and all(x in "UD" for x in ps) and "U" in ps:
                probe_hit["strict"].add(key)
            if ok and all(x in "ULD" for x in ps) and ("U" in ps or "L" in ps):
                probe_hit["wide"].add(key)
            on = [a for a in members if short(states[a])]
            if ok and len(on) == len(members):
                probe_hit["tables"].add(key)
            if len(members) < 2 or not ok or len(on) < len(members):
                continue
            holders = len({apps[a]["hkey"] for a in members})
            hit[s[:4]][bucket(holders)].add(key)
            row = {"snapshot": s, "key": key, "members": len(members), "holders": holders, "on_list": len(on),
                   "permanent": sum(1 for a in on if all(x == "D" for x in states[a]))}
            day_rows.append(row)
            if all(strict_short(states[a]) for a in members):
                strict_days.append(row)

    def runs_of(rows_in):
        by_key = defaultdict(list)
        for r in rows_in:
            by_key[r["key"]].append(r)
        out_runs = []
        for key, rows in by_key.items():
            rows.sort(key=lambda r: r["snapshot"])
            run = [rows[0]]
            for r in rows[1:]:
                if idx[r["snapshot"]] == idx[run[-1]["snapshot"]] + 1 and days_between(run[-1]["snapshot"], r["snapshot"]) <= MAX_GAP:
                    run.append(r)
                else:
                    out_runs.append(run)
                    run = [r]
            out_runs.append(run)
        return out_runs

    # ----- which units and groups go in the tables -----
    # Units marketed at some point of the period, plus any unit that FDA listed as short.
    keep = {ua for ua, u in units.items() if u["start"] <= last_snap and u["end"] >= first_snap} | set(unit_days)
    keep_groups = {ua[0] for ua in keep}

    # ----- ATC from RxNav -----
    # ATC lookups also try the names as listed (a salt often resolves where the bare ingredient does not).
    singles = sorted({n for key in keep_groups if " + " not in key[0] for n in listed_names.get(key, ())} |
                     {key[0] for key in keep_groups if " + " not in key[0]})
    atc_of, t0 = {}, time.time()
    with ThreadPoolExecutor(RXNAV_THREADS) as pool:
        for i, (name, found) in enumerate(zip(singles, pool.map(rx.atc_codes, singles))):
            atc_of[name] = found
            if rx.calls and i % 250 == 0:
                print(f"  RxNav: {i}/{len(singles)} substances, {rx.calls} requests, {time.time() - t0:.0f}s", flush=True)

    def codes_for(key):
        for name in [key[0]] + sorted(listed_names.get(key, ())):
            if atc_of.get(name):
                return atc_of[name]
        return []

    group_atc = {key: pick_atc(codes_for(key), key[3]) for key in keep_groups}

    def reference(key):
        return " ".join(x for x in (key[0], key[1], key[2], key[3]) if x)

    # ----- write -----
    def write(name, header, rows):
        with open(out / name, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)

    def uid(ua):
        return f"{ua[1]}|{codes[ua[0]]}"

    write("snapshots.csv", ["snapshot"], [[s] for s in snaps])

    pack_rows = []
    for ua in keep:
        key, u = ua[0], units[ua]
        names = [n for n, _ in sorted(u["names"].items(), key=lambda kv: (-kv[1], kv[0]))[:3] if n]
        form = (key[1] + " " + sorted(u["forms"].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]).strip()
        cat = sorted(u["cats"].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        pack_rows.append([uid(ua), " / ".join(names), u["holder"], key[0], group_atc[key], form, cat])
    write("packs.csv", ["aic", "name", "holder", "substance", "atc", "form", "class"], sorted(pack_rows))

    shortage_rows = sorted([uid(r[0])] + r[1:] for r in shortage_rows)
    write("shortages.csv", ["aic", "first_snapshot", "last_snapshot", "snapshots", "declared_start", "reason",
                            "equivalent_flag", "import_advice", "advice"], shortage_rows)

    write("groups.csv", ["group", "substance", "atc", "reference"],
          sorted([codes[k], k[0], group_atc[k], reference(k)] for k in keep_groups))

    # from = start of marketing (first snapshot when the directory has no date); to = end of marketing, or the last
    # snapshot while the unit is still marketed (queries.py reads "to = last list" as "still valid").
    write("memberships.csv", ["aic", "group", "from", "to", "source"],
          sorted([uid(ua), codes[ua[0]], first_snap if units[ua]["start"] == "1900-01-01" else units[ua]["start"],
                  last_snap if units[ua]["end"] == "9999-12-31" else units[ua]["end"], "ndc_directory"] for ua in keep))

    def episodes_of(runs):
        eps = []
        for run in runs:
            first, last = run[0], run[-1]
            key = first["key"]
            nxt = snaps[idx[last["snapshot"]] + 1] if idx[last["snapshot"]] + 1 < len(snaps) else ""
            eps.append({
                "group": codes[key], "substance": key[0], "atc": group_atc.get(key, ""), "reference": reference(key),
                "members": max(r["members"] for r in run), "holders": max(r["holders"] for r in run),
                "first_snapshot": first["snapshot"], "last_snapshot": last["snapshot"], "ended_by": nxt,
                "snapshots": len(run), "days": days_between(first["snapshot"], last["snapshot"]) + 1,
                "rows_flag_si": 0, "rows_flag_no": 0, "approx_list": 0,  # FDA has no "equivalent exists" flag
                "composition": ("all_permanent" if all(r["permanent"] == r["on_list"] for r in run)
                                else "some_permanent" if any(r["permanent"] for r in run) else "all_temporary"),
            })
        eps.sort(key=lambda r: (-r["days"], r["group"], r["first_snapshot"]))
        return eps

    episodes = episodes_of(runs_of(day_rows))
    strict_eps = episodes_of(runs_of(strict_days))
    header = ["group", "substance", "atc", "reference", "members", "holders", "first_snapshot", "last_snapshot", "ended_by",
              "snapshots", "days", "rows_flag_si", "rows_flag_no", "approx_list", "composition"]
    write("blackouts.csv", header, [[r[k] for k in header] for r in episodes])
    write("blackouts_strict.csv", header, [[r[k] for k in header] for r in strict_eps])

    # ----- summary -----
    size = sum(p.stat().st_size for p in out.glob("*.csv"))
    print("definition of short: no Available pack" + ("" if wide else " and at least one Unavailable or To Be Discontinued pack"))
    print(f"snapshots {len(snaps)} ({first_snap}..{last_snap}); skipped (non-standard vocabulary) {len(skipped)}: {skipped}")
    rates = [m / t for m, t in match.values()]
    print(f"shortage rows matched to the NDC Directory: min {min(rates):.1%}, last snapshot {match[last_snap][0]}/{match[last_snap][1]}")
    with_atc = sum(1 for r in pack_rows if r[4])
    print(f"units (packs.csv) {len(pack_rows)}, with ATC {with_atc} ({with_atc / len(pack_rows):.1%}); "
          f"groups {len(keep_groups)}; shortage episodes {len(shortage_rows)} in {len(unit_days)} units; "
          f"output {size / 1e6:.1f} MB")
    print(f"RxNav: {len(singles)} substances, {sum(1 for v in atc_of.values() if v)} with an ATC code, "
          f"{rx.calls} requests now, {rx.failed} failed")
    rl = [r for r in strict_eps if r["composition"] != "all_permanent"]
    print(f"strict: blackout episodes {len(strict_eps)} ({len(rl)} excluding market exits) in {len({r['group'] for r in rl})} groups; "
          f"2+ holders {sum(1 for r in rl if r['holders'] >= 2)}; >=90 days {sum(1 for r in rl if r['days'] >= 90)}")
    real = [r for r in episodes if r["composition"] != "all_permanent"]
    print(f"2+ holders: {sum(1 for r in real if r['holders'] >= 2)} episodes in {len({r['group'] for r in real if r['holders'] >= 2})} groups")
    print(f"blackout episodes {len(episodes)} ({len(real)} excluding market exits) in {len({r['group'] for r in real})} groups; "
          f">=30 days: {sum(1 for r in real if r['days'] >= 30)}, >=90 days: {sum(1 for r in real if r['days'] >= 90)}; "
          f"composition {dict(Counter(r['composition'] for r in episodes))}")

    print("blackout rate per group-year by number of applicants (groups with 2+ units marketed; market exits included, as in Italy):")
    tot, totn = Counter(), Counter()
    for y in sorted(exposure):
        cells = []
        for b in ("2", "3-4", "5+"):
            n, h = len(exposure[y][b]), len(hit[y][b])
            tot[b] += h
            totn[b] += n
            cells.append(f"{b}: {h}/{n} = {h / max(n, 1):.2%}")
        print(f"  {y} ({sum(1 for s in snaps if s[:4] == y)} snapshots)  " + "   ".join(cells))
    print("  all years  " + "   ".join(f"{b}: {tot[b]}/{totn[b]} = {tot[b] / max(totn[b], 1):.2%}" for b in ("2", "3-4", "5+")))

    # The earlier probe counted groups over the whole period, by applicants ever in the directory, with one or
    # more units. Its "wide" definition also counts Limited Availability as short.
    print("same denominators as the earlier probe (whole period, applicants ever in the directory, groups with an approved application):")
    base = Counter()
    kb = {}
    for key, apps in by_group.items():
        if any(c in APPROVED for u in apps.values() for c in u["cats"]):
            kb[key] = bucket(len({u["hkey"] for u in apps.values()}))
            base[kb[key]] += 1
    for label in ("strict", "tables", "wide"):
        c = Counter(kb[k] for k in probe_hit[label] if k in kb)
        print(f"  {label:6} " + "   ".join(f"{b}: {c[b]}/{base[b]} = {c[b] / max(base[b], 1):.2%}" for b in ("2", "3-4", "5+")))

    print("top episodes (market exits excluded):")
    for r in real[:15]:
        print(f"  {r['reference'][:62]:62} units={r['members']} applicants={r['holders']} "
              f"{r['first_snapshot']}..{r['last_snapshot']} {r['days']}d ({r['snapshots']} snaps)"
              f"{' ONGOING' if not r['ended_by'] else ''} {r['composition']}")


if __name__ == "__main__":
    main()
