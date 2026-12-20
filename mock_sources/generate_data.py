"""Generate realistic, deliberately imperfect HCP/HCO sample data.

Usage (from the repo root):
    python mock_sources/generate_data.py                 # defaults: 1000 HCPs, 150 HCOs, seed 42
    python mock_sources/generate_data.py --hcps 5000 --seed 7

Writes:
    mock_sources/data/hcp_crm.json       nested HCP profiles from a fictional CRM
    mock_sources/data/hco_orgs.csv       healthcare organisations file
    mock_sources/data/_answer_key.json   which records carry which planted defect (don't peek before the hunt!)

The same seed always produces exactly the same data, so results are reproducible.
"""
import argparse
import csv
import json
import random
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent / "data"

# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
COUNTRIES = {
    # iso: (country name, cities, postal code pattern, phone prefix, license prefix, first names, last names)
    "IT": ("Italy", ["Milano", "Roma", "Torino", "Napoli", "Bologna"], "#####", "+39",
           "OMCeO", ["Maria", "Luca", "Giulia", "Marco", "Francesca", "Alessandro", "Chiara", "Matteo"],
           ["Rossi", "Russo", "Ferrari", "Esposito", "Bianchi", "Romano", "Colombo", "Ricci"]),
    "DE": ("Germany", ["Berlin", "München", "Köln", "Hamburg", "Frankfurt"], "#####", "+49",
           "LANR", ["Jonas", "Anna", "Lukas", "Lea", "Felix", "Sophie", "Maximilian", "Hannah"],
           ["Müller", "Schmidt", "Schneider", "Fischer", "Weber", "Meyer", "Wagner", "Becker"]),
    "FR": ("France", ["Paris", "Lyon", "Marseille", "Toulouse", "Lille"], "#####", "+33",
           "RPPS", ["Pierre", "Camille", "Louis", "Léa", "Hugo", "Chloé", "Jules", "Manon"],
           ["Martin", "Bernard", "Dubois", "Thomas", "Robert", "Petit", "Durand", "Lefèvre"]),
    "ES": ("Spain", ["Madrid", "Barcelona", "Valencia", "Sevilla", "Bilbao"], "#####", "+34",
           "CMP", ["Carlos", "Lucía", "Javier", "María", "Pablo", "Sofía", "Diego", "Elena"],
           ["García", "Fernández", "López", "Martínez", "Sánchez", "Pérez", "Gómez", "Ruiz"]),
    "GR": ("Greece", ["Athens", "Thessaloniki", "Patras", "Heraklion", "Larissa"], "### ##", "+30",
           "IS", ["Eleni", "Nikos", "Maria", "Giorgos", "Katerina", "Dimitris", "Sofia", "Kostas"],
           ["Papadopoulos", "Georgiou", "Nikolaou", "Ioannou", "Papadakis", "Vlachos", "Karagiannis", "Oikonomou"]),
    "GB": ("United Kingdom", ["London", "Manchester", "Birmingham", "Leeds", "Glasgow"], "@@# #@@", "+44",
           "GMC", ["James", "Olivia", "Oliver", "Amelia", "Harry", "Isla", "George", "Emily"],
           ["Smith", "Jones", "Taylor", "Brown", "Williams", "Wilson", "Johnson", "Davies"]),
}

SPECIALTIES = [
    ("CARD", "Cardiology"), ("ONCO", "Oncology"), ("NEUR", "Neurology"), ("ENDO", "Endocrinology"),
    ("DERM", "Dermatology"), ("PEDI", "Pediatrics"), ("GAST", "Gastroenterology"), ("PULM", "Pulmonology"),
    ("RHEU", "Rheumatology"), ("GENP", "General Practice"), ("PSYC", "Psychiatry"), ("NEPH", "Nephrology"),
]
TITLES = ["Dr.", "Prof.", "Dr.", "Dr."]
HCO_TYPES = ["Hospital", "University Hospital", "Private Clinic", "Medical Center", "Pharmacy"]
ROLES = ["Attending Physician", "Head of Department", "Consultant", "Resident", "Researcher"]
CHANNELS = ["web_form", "rep_visit", "event", "email"]
STATUSES = ["ACTIVE"] * 8 + ["INACTIVE", "PENDING"]

NICKNAMES = {"Alessandro": "Alex", "Maximilian": "Max", "Katerina": "Katia", "Dimitris": "Jim",
             "Giorgos": "George", "Francesca": "Franci", "Javier": "Javi", "Konstantinos": "Kostas"}


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def fake_pattern(rng: random.Random, pattern: str) -> str:
    """'#' -> digit, '@' -> uppercase letter."""
    return "".join(str(rng.randint(0, 9)) if c == "#" else chr(rng.randint(65, 90)) if c == "@" else c
                   for c in pattern)


def iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# HCOs
# ---------------------------------------------------------------------------
def make_hcos(rng: random.Random, n: int) -> list[dict]:
    hcos = []
    for i in range(1, n + 1):
        iso_code = rng.choice(list(COUNTRIES))
        name_en, cities, postal, phone_prefix, *_ = COUNTRIES[iso_code]
        city = rng.choice(cities)
        hco_type = rng.choice(HCO_TYPES)
        hcos.append({
            "hco_id": f"HCO-{i:04d}",
            "name": f"{city} {hco_type} {rng.choice(['San Marco', 'St. Mary', 'Central', 'North', 'Saint Luke', 'Riverside', 'Hope', 'Union'])}",
            "hco_type": hco_type,
            "parent_hco_id": "",
            "address_line1": f"{rng.randint(1, 250)} {rng.choice(['Main', 'Hospital', 'Park', 'Station', 'University'])} Street",
            "city": city,
            "postal_code": fake_pattern(rng, postal),
            "country": iso_code,
            "phone": f"{phone_prefix} {rng.randint(10, 99)} {rng.randint(1000000, 9999999)}",
            "bed_count": rng.randint(20, 1200) if "Hospital" in hco_type else "",
            "status": "ACTIVE" if rng.random() > 0.05 else "CLOSED",
            "updated_at": iso(datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=rng.randint(0, 330))),
        })
    # a few clinics belong to a parent hospital
    hospitals = [h["hco_id"] for h in hcos if "Hospital" in h["hco_type"]]
    for h in hcos:
        if h["hco_type"] == "Private Clinic" and rng.random() < 0.3:
            h["parent_hco_id"] = rng.choice(hospitals)
    return hcos


# ---------------------------------------------------------------------------
# HCPs (clean first, defects planted afterwards)
# ---------------------------------------------------------------------------
def make_hcp(rng: random.Random, i: int, hcos: list[dict]) -> dict:
    iso_code = rng.choice(list(COUNTRIES))
    _, cities, postal, phone_prefix, lic_prefix, firsts, lasts = COUNTRIES[iso_code]
    first, last = rng.choice(firsts), rng.choice(lasts)
    created = datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(days=rng.randint(0, 700), minutes=rng.randint(0, 1440))
    updated = created + timedelta(days=rng.randint(0, 300))
    primary = rng.choice(SPECIALTIES)
    specialties = [{"code": primary[0], "description": primary[1], "is_primary": True}]
    if rng.random() < 0.25:
        extra = rng.choice([s for s in SPECIALTIES if s != primary])
        specialties.append({"code": extra[0], "description": extra[1], "is_primary": False})
    local_hcos = [h for h in hcos if h["country"] == iso_code] or hcos
    affs = []
    for j, hco in enumerate(rng.sample(local_hcos, k=min(len(local_hcos), rng.choice([1, 1, 1, 2, 2, 3])))):
        start = created - timedelta(days=rng.randint(30, 3000))
        affs.append({"hco_id": hco["hco_id"], "role": rng.choice(ROLES), "is_primary": j == 0,
                     "start_date": start.date().isoformat(),
                     "end_date": None if rng.random() > 0.15 else (start + timedelta(days=rng.randint(100, 1500))).date().isoformat()})
    email_domain = f"{strip_accents(rng.choice(cities)).lower()}-health.{iso_code.lower() if iso_code != 'GB' else 'co.uk'}"
    opt_in = rng.random() < 0.6
    return {
        "hcp_id": f"HCP-{i:05d}",
        "source_record_id": f"CRM{rng.randint(10**7, 10**8 - 1)}",
        "name": {"title": rng.choice(TITLES), "first": first, "last": last},
        "gender": rng.choice(["F", "M"]),
        "specialties": specialties,
        "license": {"number": f"{lic_prefix}-{rng.randint(100000, 999999)}", "country": iso_code},
        "contact": {
            "emails": [{"type": "work", "value": f"{strip_accents(first).lower()}.{strip_accents(last).lower()}@{email_domain}"}],
            "phones": [{"type": "work", "value": f"{phone_prefix} {rng.randint(10, 99)} {rng.randint(1000000, 9999999)}"}],
        },
        "address": {"line1": f"{rng.randint(1, 300)} {rng.choice(['Via Roma', 'Hauptstraße', 'Rue de la Paix', 'Calle Mayor', 'Odos Ermou', 'High Street'])}",
                    "city": rng.choice(cities), "postal_code": fake_pattern(rng, postal), "country": iso_code},
        "affiliations": affs,
        "consent": {"email_opt_in": opt_in,
                    "consent_date": (created + timedelta(days=rng.randint(0, 60))).date().isoformat() if opt_in else None,
                    "channel": rng.choice(CHANNELS) if opt_in else None},
        "status": rng.choice(STATUSES),
        "created_at": iso(created),
        "updated_at": iso(updated),
    }


def plant_defects(rng: random.Random, hcps: list[dict], hcos: list[dict]) -> tuple[list[dict], dict]:
    """Damage a share of records the way real CRMs do. Returns (records, answer_key)."""
    key: dict[str, list[str]] = {}

    def mark(defect: str, rec: dict) -> None:
        key.setdefault(defect, []).append(rec.get("hcp_id") or f"<null id> {rec['source_record_id']}")

    def pick(rate: float) -> list[dict]:
        return [h for h in hcps if rng.random() < rate]

    # --- completeness ---
    for h in pick(0.05):
        h["specialties"] = []; mark("completeness: no specialty", h)
    for h in pick(0.04):
        h["contact"]["emails"] = []; mark("completeness: no email", h)
    for h in pick(0.03):
        h["license"]["number"] = None; mark("completeness: no license number", h)
    for h in pick(0.02):
        h["address"]["city"] = ""; mark("completeness: empty city", h)
    # --- validity ---
    for h in pick(0.03):
        if h["contact"]["emails"]:
            e = h["contact"]["emails"][0]["value"]
            h["contact"]["emails"][0]["value"] = rng.choice([e.replace("@", "(at)"), e.split(".")[0] + "@", e.replace("@", "@@"), e.rsplit(".", 1)[0]])
            mark("validity: malformed email", h)
    for h in pick(0.02):
        h["license"]["number"] = rng.choice(["12345", "TBD", "N/A", "0000000000"]); mark("validity: bad license format", h)
    for h in pick(0.02):
        h["contact"]["phones"][0]["value"] = rng.choice(["n/a", "123", "+00 0000", "call office"]); mark("validity: bad phone", h)
    for h in pick(0.01):
        created = datetime.strptime(h["created_at"], "%Y-%m-%dT%H:%M:%SZ")
        h["updated_at"] = iso(created - timedelta(days=rng.randint(1, 90))); mark("validity: updated_at before created_at", h)
    for h in pick(0.02):
        h["consent"] = {"email_opt_in": True, "consent_date": None, "channel": None}; mark("validity: opt-in without consent date", h)
    # --- consistency ---
    for h in pick(0.04):
        h["address"]["country"] = rng.choice([COUNTRIES[h["address"]["country"]][0], h["address"]["country"].lower()])
        mark("consistency: country not ISO code", h)
    for h in pick(0.05):
        if h["specialties"]:
            d = h["specialties"][0]["description"]
            h["specialties"][0]["description"] = rng.choice([d.upper(), d.lower(), f" {d} ", d[:4] + "."])
            mark("consistency: specialty text variant", h)
    for h in pick(0.02):
        h["status"] = rng.choice(["Active", "A", "active ", "1"]); mark("consistency: non-standard status", h)
    for h in pick(0.03):
        h["name"]["first"] = h["name"]["first"].upper() if rng.random() < 0.5 else f"  {h['name']['first'].lower()} "
        mark("consistency: name casing/whitespace", h)
    # --- referential integrity ---
    for h in pick(0.02):
        h["affiliations"][0]["hco_id"] = f"HCO-{rng.randint(9000, 9999)}"; mark("referential: affiliation to unknown HCO", h)
    # --- identity ---
    for h in pick(0.005):
        h["hcp_id"] = None; mark("completeness: null hcp_id", h)

    extra: list[dict] = []
    # --- uniqueness: newer versions of the same HCP (legitimate history: keep latest) ---
    for h in pick(0.05):
        if not h["hcp_id"]:
            continue
        v2 = json.loads(json.dumps(h))
        v2["updated_at"] = iso(datetime.strptime(h["updated_at"], "%Y-%m-%dT%H:%M:%SZ") + timedelta(days=rng.randint(5, 60)))
        v2["status"] = rng.choice(["ACTIVE", "INACTIVE"])
        extra.append(v2); mark("uniqueness: multiple versions (keep latest)", v2)
    # --- uniqueness: exact duplicates (same record exported twice) ---
    for h in pick(0.01):
        extra.append(json.loads(json.dumps(h))); mark("uniqueness: exact duplicate record", h)
    # --- uniqueness: near-duplicates (same person, different hcp_id) -> needs fuzzy matching ---
    next_id = len(hcps) + 1
    for h in pick(0.03):
        if not h["hcp_id"]:
            continue
        dup = json.loads(json.dumps(h))
        dup["hcp_id"] = f"HCP-{next_id:05d}"; next_id += 1
        dup["source_record_id"] = f"CRM{rng.randint(10**7, 10**8 - 1)}"
        first, last = dup["name"]["first"].strip(), dup["name"]["last"]
        variant = rng.choice(["accents", "typo", "nickname", "swapped", "email"])
        if variant == "accents":
            dup["name"]["first"], dup["name"]["last"] = strip_accents(first), strip_accents(last)
        elif variant == "typo" and len(last) > 3:
            k = rng.randint(1, len(last) - 2)
            dup["name"]["last"] = last[:k] + last[k + 1] + last[k] + last[k + 2:]
        elif variant == "nickname":
            dup["name"]["first"] = NICKNAMES.get(first, first[:3])
        elif variant == "swapped":
            dup["name"]["first"], dup["name"]["last"] = last, first
        if dup["contact"]["emails"]:
            dup["contact"]["emails"][0]["value"] = dup["contact"]["emails"][0]["value"].replace(".", "", 1)
        dup["created_at"] = dup["updated_at"]
        extra.append(dup)
        key.setdefault("uniqueness: near-duplicate person (fuzzy match)", []).append(f"{h['hcp_id']} ~ {dup['hcp_id']} ({variant})")

    records = hcps + extra
    rng.shuffle(records)
    return records, key


def plant_hco_defects(rng: random.Random, hcos: list[dict], key: dict) -> list[dict]:
    for h in hcos:
        r = rng.random()
        if r < 0.03:
            h["city"] = ""; key.setdefault("HCO completeness: empty city", []).append(h["hco_id"])
        elif r < 0.05:
            h["bed_count"] = -abs(int(h["bed_count"] or 10)); key.setdefault("HCO validity: negative bed_count", []).append(h["hco_id"])
        elif r < 0.08:
            h["country"] = COUNTRIES[h["country"]][0]; key.setdefault("HCO consistency: country not ISO code", []).append(h["hco_id"])
    # same organisation registered twice under a new id
    dupes = []
    for h in rng.sample(hcos, k=max(1, len(hcos) // 50)):
        d = dict(h, hco_id=f"HCO-{len(hcos) + len(dupes) + 1:04d}", name=h["name"].upper())
        dupes.append(d); key.setdefault("HCO uniqueness: same organisation, two ids", []).append(f"{h['hco_id']} ~ {d['hco_id']}")
    # parent pointing to a missing HCO
    for h in rng.sample(hcos, k=2):
        h["parent_hco_id"] = "HCO-9999"; key.setdefault("HCO referential: parent not found", []).append(h["hco_id"])
    return hcos + dupes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hcps", type=int, default=1000)
    parser.add_argument("--hcos", type=int, default=150)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    hcos = make_hcos(rng, args.hcos)
    hcps = [make_hcp(rng, i, hcos) for i in range(1, args.hcps + 1)]
    records, key = plant_defects(rng, hcps, hcos)
    hco_rows = plant_hco_defects(rng, hcos, key)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "hcp_crm.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    with (OUT_DIR / "hco_orgs.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(hco_rows[0].keys()))
        writer.writeheader()
        writer.writerows(hco_rows)
    (OUT_DIR / "_answer_key.json").write_text(
        json.dumps({k: {"count": len(v), "records": v} for k, v in sorted(key.items())}, ensure_ascii=False, indent=1),
        encoding="utf-8")

    print(f"HCP records: {len(records)} (from {args.hcps} people)  |  HCO rows: {len(hco_rows)}  |  seed {args.seed}")
    print(f"Planted defect types: {len(key)}  ->  {OUT_DIR / '_answer_key.json'} (no peeking before the hunt)")


if __name__ == "__main__":
    main()
