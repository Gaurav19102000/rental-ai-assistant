"""
database.py
-----------
Everything related to the SQLite database:
  * creating tables
  * loading properties from data/properties.csv (or generating sample ones)
  * saving rental requests and selected properties (leads)
  * searching + ranking properties against the user's preferences
"""

import csv
import json
import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "rentals.db"
CSV_PATH = BASE_DIR / "data" / "properties.csv"

# Cities and localities used for sample data and for understanding speech.
CITIES = {
    "Bangalore": ["Koramangala", "Indiranagar", "HSR Layout", "Whitefield",
                  "Electronic City", "Marathahalli", "Jayanagar", "BTM Layout"],
    "Mumbai": ["Andheri", "Bandra", "Powai", "Thane", "Malad", "Goregaon",
               "Navi Mumbai", "Chembur"],
    "Pune": ["Hinjewadi", "Kothrud", "Baner", "Viman Nagar", "Wakad",
             "Kharadi", "Hadapsar", "Aundh"],
    "Delhi": ["Dwarka", "Rohini", "Saket", "Lajpat Nagar", "Vasant Kunj",
              "Karol Bagh", "Mayur Vihar", "Janakpuri"],
    "Hyderabad": ["Gachibowli", "Madhapur", "Kondapur", "Banjara Hills",
                  "Hitech City", "Kukatpally", "Miyapur", "Jubilee Hills"],
}

PROPERTY_TYPES = ["apartment", "house", "villa", "studio", "pg"]
FURNISHING = ["furnished", "semi-furnished", "unfurnished"]

FIELDS = ["id", "title", "city", "area", "address", "property_type", "bedrooms",
          "bathrooms", "rent", "deposit", "furnishing", "size_sqft",
          "pets_allowed", "parking", "amenities", "available_from",
          "description", "owner_name", "owner_phone", "owner_email"]


# ---------------------------------------------------------------- connection
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create tables and load properties the first time the app starts."""
    with get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS properties (
            id INTEGER PRIMARY KEY,
            title TEXT, city TEXT, area TEXT, address TEXT,
            property_type TEXT, bedrooms INTEGER, bathrooms INTEGER,
            rent INTEGER, deposit INTEGER, furnishing TEXT, size_sqft INTEGER,
            pets_allowed INTEGER, parking INTEGER, amenities TEXT,
            available_from TEXT, description TEXT,
            owner_name TEXT, owner_phone TEXT, owner_email TEXT
        );
        CREATE TABLE IF NOT EXISTS rental_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, email TEXT, phone TEXT, city TEXT,
            move_in TEXT, notes TEXT, preferences TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id INTEGER, property_id INTEGER, created_at TEXT
        );
        """)
        count = conn.execute("SELECT COUNT(*) FROM properties").fetchone()[0]
        if count == 0:
            rows = load_csv() if CSV_PATH.exists() else generate_sample_properties()
            conn.executemany(
                f"INSERT INTO properties ({','.join(FIELDS)}) "
                f"VALUES ({','.join('?' * len(FIELDS))})",
                [[r[f] for f in FIELDS] for r in rows],
            )


# ---------------------------------------------------------------- sample data
def load_csv():
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("id", "bedrooms", "bathrooms", "rent", "deposit",
                  "size_sqft", "pets_allowed", "parking"):
            r[k] = int(float(r[k]))
    return rows


def generate_sample_properties(per_city=25, seed=42):
    """Create realistic-looking fake listings (all names/numbers are fake)."""
    rng = random.Random(seed)
    city_factor = {"Mumbai": 1.6, "Bangalore": 1.2, "Delhi": 1.2,
                   "Pune": 0.9, "Hyderabad": 1.0}
    first = ["Rahul", "Priya", "Amit", "Sneha", "Vikram", "Anjali", "Suresh",
             "Kavita", "Arjun", "Meera", "Rohan", "Pooja", "Karan", "Neha",
             "Sanjay", "Divya", "Manoj", "Lakshmi", "Imran", "Fatima"]
    last = ["Sharma", "Reddy", "Patel", "Iyer", "Nair", "Gupta", "Khan",
            "Mehta", "Rao", "Singh", "Joshi", "Desai", "Kulkarni", "Verma"]
    amenity_pool = ["Lift", "Power backup", "24x7 security", "Gym",
                    "Swimming pool", "Club house", "Children's play area",
                    "Gated society", "Water supply 24x7", "Wi-Fi",
                    "Housekeeping", "Meals included", "Garden", "CCTV"]
    society = ["Green Meadows", "Sunshine Residency", "Lake View Towers",
               "Palm Grove", "Silver Oak Apartments", "Royal Enclave",
               "Maple Heights", "Orchid Residency", "Skyline Homes",
               "Lotus Court"]

    rows, pid = [], 1
    for city, areas in CITIES.items():
        for _ in range(per_city):
            ptype = rng.choices(PROPERTY_TYPES, weights=[50, 15, 7, 13, 15])[0]
            if ptype in ("studio", "pg"):
                bhk = 1
            elif ptype == "villa":
                bhk = rng.choice([3, 4, 5])
            else:
                bhk = rng.choice([1, 2, 2, 3, 3, 4])
            base = {"apartment": 10000 + 9000 * bhk,
                    "house": 12000 + 10000 * bhk,
                    "villa": 30000 + 15000 * bhk,
                    "studio": 12000, "pg": 8000}[ptype]
            rent = int(round(base * city_factor[city] * rng.uniform(0.8, 1.25) / 500) * 500)
            area = rng.choice(areas)
            furn = "furnished" if ptype == "pg" else rng.choice(FURNISHING)
            owner = f"{rng.choice(first)} {rng.choice(last)}"
            label = {"apartment": f"{bhk} BHK Apartment", "house": f"{bhk} BHK Independent House",
                     "villa": f"{bhk} BHK Villa", "studio": "Studio Apartment",
                     "pg": "PG Accommodation"}[ptype]
            name = rng.choice(society)
            rows.append({
                "id": pid,
                "title": f"{label} in {area}",
                "city": city, "area": area,
                "address": f"{rng.randint(1, 450)}, {name}, {area}, {city}",
                "property_type": ptype, "bedrooms": bhk,
                "bathrooms": max(1, bhk - rng.choice([0, 0, 1])),
                "rent": rent,
                "deposit": rent * (2 if ptype == "pg" else rng.choice([2, 3, 6, 10])),
                "furnishing": furn,
                "size_sqft": {"pg": 150, "studio": 400}.get(ptype, 450 + bhk * rng.randint(320, 480)),
                "pets_allowed": int(rng.random() < 0.4),
                "parking": int(ptype != "pg" and rng.random() < 0.75),
                "amenities": ", ".join(rng.sample(amenity_pool, rng.randint(3, 6))),
                "available_from": (date.today() + timedelta(days=rng.randint(0, 45))).isoformat(),
                "description": f"Well-maintained {label.lower()} in {name}, close to "
                               f"markets, schools and public transport in {area}.",
                "owner_name": owner,
                "owner_phone": f"+91 9{rng.randint(100000000, 999999999)}",
                "owner_email": f"{owner.split()[0].lower()}.{owner.split()[1].lower()}{rng.randint(1, 99)}@example.com",
            })
            pid += 1
    return rows


def export_csv(path=CSV_PATH):
    """Write the sample properties to a CSV you can open in Excel."""
    rows = generate_sample_properties()
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return path


# ---------------------------------------------------------------- requests
def create_request(name, email, phone, city, move_in, notes):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO rental_requests (name,email,phone,city,move_in,notes,preferences,created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (name, email, phone, city, str(move_in), notes, "{}",
             datetime.now().isoformat(timespec="seconds")))
        return cur.lastrowid


def update_request_preferences(request_id, prefs):
    with get_conn() as conn:
        conn.execute("UPDATE rental_requests SET preferences=? WHERE id=?",
                     (json.dumps(prefs), request_id))


def save_lead(request_id, property_id):
    with get_conn() as conn:
        conn.execute("INSERT INTO leads (request_id, property_id, created_at) VALUES (?,?,?)",
                     (request_id, property_id, datetime.now().isoformat(timespec="seconds")))


def get_property(property_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM properties WHERE id=?", (property_id,)).fetchone()
        return dict(row) if row else None


def all_requests():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM rental_requests ORDER BY id DESC")]


def all_leads():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("""
            SELECT l.id, l.created_at, r.name AS tenant, r.phone AS tenant_phone,
                   p.title, p.city, p.rent, p.owner_name, p.owner_phone
            FROM leads l
            LEFT JOIN rental_requests r ON r.id = l.request_id
            LEFT JOIN properties p ON p.id = l.property_id
            ORDER BY l.id DESC""")]


def property_count():
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM properties").fetchone()[0]


# ---------------------------------------------------------------- search
def search_properties(prefs, limit=6):
    """
    Filter by city (must match) and budget (up to 10% over),
    then give every property a match score out of 100 and return the best.
    """
    city = prefs.get("city")
    budget = prefs.get("budget")
    if not city:
        return []
    sql = "SELECT * FROM properties WHERE LOWER(city)=LOWER(?)"
    args = [city]
    if budget:
        sql += " AND rent <= ?"
        args.append(int(budget * 1.10))
    with get_conn() as conn:
        rows = [dict(r) for r in conn.execute(sql, args)]

    ptype = prefs.get("property_type")
    beds = prefs.get("bedrooms")
    area = (prefs.get("area") or "").lower()
    furn = prefs.get("furnishing")

    results = []
    for p in rows:
        score = 0.0
        max_score = 0.0

        max_score += 30
        if not ptype or p["property_type"] == ptype:
            score += 30
        elif {ptype, p["property_type"]} <= {"apartment", "studio"}:
            score += 12

        max_score += 25
        if not beds or p["bedrooms"] == beds:
            score += 25
        elif abs(p["bedrooms"] - beds) == 1:
            score += 10

        max_score += 15
        if budget:
            if p["rent"] <= budget:
                score += 15             # within budget
            else:
                score += 3   # slightly over budget
        else:
            score += 15

        if area and area not in ("any", "anywhere"):
            max_score += 15
            if area in p["area"].lower():
                score += 15

        if furn and furn != "any":
            max_score += 8
            if p["furnishing"] == furn:
                score += 8
            elif "semi" in (furn + p["furnishing"]):
                score += 4

        if prefs.get("pets"):
            max_score += 4
            score += 4 * p["pets_allowed"]
        if prefs.get("parking"):
            max_score += 4
            score += 4 * p["parking"]

        p["match"] = int(round(min(score, max_score) / max_score * 100))
        results.append(p)

    results.sort(key=lambda r: (-r["match"], r["rent"]))
    return results[:limit]


if __name__ == "__main__":
    # `python database.py` regenerates data/properties.csv
    print("Wrote", export_csv())
