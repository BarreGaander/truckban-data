"""Validate public TruckBan data structure only, not legal or live traffic accuracy."""
import json
from pathlib import Path
from datetime import date, datetime
from urllib.parse import urlparse
import re
from collections import Counter

ROOT = Path(__file__).resolve().parent
COUNTRIES = {"AT", "CH", "DE", "FR", "IT"}
# Keep the public placeholder contract in sync with the approved Android corridor catalog.
CORRIDORS = {
    "mont_blanc": {"FR", "IT"}, "frejus": {"FR", "IT"},
    "simplon": {"CH", "IT"}, "gotthard": {"CH"},
    "san_bernardino": {"CH"}, "grand_saint_bernard": {"CH", "IT"},
    "brenner": {"AT", "IT"},
}
SWISS_TMC_IDS = {"simplon", "gotthard", "san_bernardino", "grand_saint_bernard"}
def require(ok, message):
    if not ok:
        raise ValueError(message)
def read(name):
    with (ROOT / name).open(encoding="utf-8") as f:
        return json.load(f)
def stamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(dt.tzinfo is not None, "Timestamp without timezone")
    return dt
def minutes(value, end=False):
    require(isinstance(value, str) and (re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value) or (end and value == "24:00")), "Invalid restriction time")
    h, m = map(int, value.split(":"))
    return h * 60 + m

db = read("rijverboden.json")
require(db["schemaVersion"] == 1, "Unsupported database schema")
require(type(db["revision"]) is int and db["revision"] > 0, "Invalid revision")
require(isinstance(db["version"], str) and db["version"].strip(), "Missing version")
stamp(db["publishedAt"])
require(isinstance(db["days"], list) and isinstance(db["holidayYears"], list), "Invalid collections")
seen = set()
coverage = Counter()
for day in db["days"]:
    country, raw_date = day["country"], day["date"]
    require(country in COUNTRIES, "Unexpected country")
    require(date.fromisoformat(raw_date).isoformat() == raw_date, "Invalid date")
    key = country, raw_date
    require(key not in seen, "Duplicate country/day")
    seen.add(key)
    coverage[country, raw_date[:4]] += 1
    require(type(day["replaceDay"]) is bool, "Invalid replacement flag")
    require(isinstance(day["coverage"], str) and day["coverage"].strip(), "Missing coverage statement")
    source = urlparse(day["source"])
    require(source.scheme == "https" and source.hostname, "Missing HTTPS source")
    require(isinstance(day["restrictions"], list), "Invalid restrictions list")
    for rule in day["restrictions"]:
        require(minutes(rule["start"]) < minutes(rule["end"], True), "Invalid restriction interval")
        require(isinstance(rule["reason"], str) and rule["reason"].strip(), "Missing reason")
        require(isinstance(rule["details"], str), "Invalid details")
years = set()
for item in db["holidayYears"]:
    key = item["country"], item["year"]
    require(key[0] in COUNTRIES and type(key[1]) is int and key not in years, "Invalid or duplicate holiday year")
    years.add(key)
    require(isinstance(item["holidays"], list), "Invalid holiday collection")
print("Driving-restriction records:", dict(sorted(coverage.items())))
for year in sorted({year for _, year in coverage}):
    print("Countries without day records in", year, ":", sorted(c for c in COUNTRIES if not coverage[c, year]))
print("Holiday year records:", len(years))
print("Coverage omissions are not permission to drive.")

traffic = read("verkeersstatus.json")
require(traffic["schemaVersion"] == 1, "Unexpected traffic schema")
require(set(traffic) == {"schemaVersion", "updatedAt", "locations"}, "Unexpected public traffic fields")
require(isinstance(traffic["locations"], list), "Invalid traffic collection")
ids = set()
for loc in traffic["locations"]:
    require(isinstance(loc["id"], str) and loc["id"] not in ids, "Invalid or duplicate traffic location")
    ids.add(loc["id"])
    require(set(loc) == {"id", "name", "countries", "status"}, "Unexpected public traffic location fields")
    require(loc["id"] in CORRIDORS and set(loc["countries"]) == CORRIDORS[loc["id"]] and len(loc["countries"]) == len(CORRIDORS[loc["id"]]), "Invalid corridor or country mapping")
    require(isinstance(loc["name"], str) and loc["name"].strip(), "Missing location name")
    require(loc["status"] == "UNKNOWN", "Public traffic status is not approved for live publication")
require(ids == set(CORRIDORS), "Missing or unexpected public corridor")
require(traffic["updatedAt"] is None, "Public traffic feed remains placeholder-only until separately approved")
tmc = read("tmc_locaties.json")
require(tmc["schemaVersion"] == 1 and tmc["country"] == "CH", "Invalid Swiss TMC schema")
tmc_ids = set()
for loc in tmc["locations"]:
    require(loc["id"] in ids and loc["id"] not in tmc_ids, "TMC location missing or duplicated")
    tmc_ids.add(loc["id"])
    require(type(loc["tmcCode"]) is int and loc["tmcCode"] > 0, "Invalid TMC code")
require(tmc_ids == SWISS_TMC_IDS, "Missing or unexpected Swiss TMC location")
probe = read("verkeersstatus-test.json")
require(probe["schemaVersion"] == 1 and probe["test"] is True, "Publication probe is not explicitly test-only")
stamp(probe["updatedAt"])
print("Public database structure validated; live status and legal coverage not certified.")
