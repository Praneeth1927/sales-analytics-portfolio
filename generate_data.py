"""
Generate a fake Salesforce-style sales dataset and load it into DuckDB.
(No pandas needed: uses only Faker, DuckDB and Python's built-in csv module.)

Creates 5 tables:
  reps           - sales reps, their region and manager
  accounts       - customer accounts (hospitals, clinics, etc.)
  products       - product catalog with list prices
  opportunities  - deals, with stage, amount and close date
  quotas         - quarterly quota per rep

Output:
  data/raw/*.csv     - one CSV per table
  sales.duckdb       - a DuckDB database with all 5 tables

Run:  python generate_data.py
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

import duckdb
from faker import Faker

# Same seed = same data every time you run it
SEED = 42
random.seed(SEED)
fake = Faker("en_US")
Faker.seed(SEED)

NUM_REPS = 25
NUM_ACCOUNTS = 500
NUM_OPPORTUNITIES = 5000
START_DATE = date(2024, 1, 1)
END_DATE = date(2026, 12, 31)

RAW_DIR = Path("data/raw")
DB_PATH = "sales.duckdb"

REGIONS = ["North", "South", "East", "West", "Central"]
INDUSTRIES = ["Hospital", "Clinic", "Ambulatory Surgery Center", "Physician Group", "Research Lab"]
SEGMENTS = ["Enterprise", "Mid-Market", "SMB"]
OPEN_STAGES = ["Prospecting", "Qualification", "Proposal", "Negotiation"]
LEAD_SOURCES = ["Web", "Referral", "Trade Show", "Cold Call", "Partner"]
PROBABILITY = {"Prospecting": 10, "Qualification": 25, "Proposal": 50,
               "Negotiation": 75, "Closed Won": 100, "Closed Lost": 0}


def make_reps():
    managers = [fake.name() for _ in REGIONS]
    reps = []
    for i in range(1, NUM_REPS + 1):
        r = (i - 1) % len(REGIONS)
        reps.append({
            "rep_id": f"REP{i:03d}",
            "rep_name": fake.name(),
            "email": fake.unique.company_email(),
            "region": REGIONS[r],
            "manager_name": managers[r],
            "hire_date": fake.date_between(date(2018, 1, 1), date(2024, 6, 30)),
        })
    return reps


def make_accounts(reps):
    accounts = []
    for i in range(1, NUM_ACCOUNTS + 1):
        rep = random.choice(reps)
        industry = random.choice(INDUSTRIES)
        accounts.append({
            "account_id": f"ACC{i:04d}",
            "account_name": f"{fake.last_name()} {industry}",
            "industry": industry,
            "segment": random.choices(SEGMENTS, weights=[2, 3, 5])[0],
            "city": fake.city(),
            "state": fake.state_abbr(),
            "region": rep["region"],
            "owner_rep_id": rep["rep_id"],
            "created_date": fake.date_between(date(2020, 1, 1), START_DATE),
        })
    return accounts


def make_products():
    items = [
        ("Cardiac Monitor", "Cardiology", 18000), ("Stent System", "Cardiology", 4500),
        ("Ablation Catheter", "Cardiology", 7200), ("Pacemaker", "Rhythm Management", 12500),
        ("Defibrillator", "Rhythm Management", 28000), ("Endoscope", "Endoscopy", 22000),
        ("Biopsy Forceps", "Endoscopy", 650), ("Urology Laser", "Urology", 65000),
        ("Neuro Stimulator", "Neuromodulation", 31000), ("Guide Wire Kit", "Peripheral", 300),
        ("Imaging Software", "Software", 15000), ("Service Contract", "Services", 9000),
    ]
    return [
        {"product_id": f"PRD{i:02d}", "product_name": n, "product_family": f, "list_price": p}
        for i, (n, f, p) in enumerate(items, start=1)
    ]


def make_opportunities(accounts, products):
    opps = []
    for i in range(1, NUM_OPPORTUNITIES + 1):
        acct = random.choice(accounts)
        prod = random.choice(products)
        created = fake.date_between(START_DATE, END_DATE - timedelta(days=30))
        close = created + timedelta(days=random.randint(14, 180))

        if close <= END_DATE:
            stage = random.choices(["Closed Won", "Closed Lost"], weights=[45, 55])[0]
        else:
            stage = random.choice(OPEN_STAGES)

        quantity = random.randint(1, 20)
        discount = random.choice([0, 0, 0.05, 0.1, 0.15, 0.2])
        amount = round(prod["list_price"] * quantity * (1 - discount), 2)

        opps.append({
            "opportunity_id": f"OPP{i:05d}",
            "opportunity_name": f"{acct['account_name']} - {prod['product_name']}",
            "account_id": acct["account_id"],
            "owner_rep_id": acct["owner_rep_id"],
            "product_id": prod["product_id"],
            "stage": stage,
            "lead_source": random.choice(LEAD_SOURCES),
            "quantity": quantity,
            "discount_pct": discount,
            "amount": amount,
            "probability_pct": PROBABILITY[stage],
            "created_date": created,
            "close_date": close,
            "is_closed": stage.startswith("Closed"),
            "is_won": stage == "Closed Won",
        })

    # Add a few realistic data problems to practice cleaning later
    opps += [dict(o) for o in random.sample(opps, 15)]   # 15 duplicate rows
    for o in random.sample(opps, 20):                     # 20 missing lead sources
        o["lead_source"] = None
    return opps


def make_quotas(reps):
    quotas = []
    for rep in reps:
        base = random.choice([600_000, 750_000, 900_000, 1_100_000])
        for year in (2024, 2025, 2026):
            for q in (1, 2, 3, 4):
                quotas.append({
                    "rep_id": rep["rep_id"],
                    "year": year,
                    "quarter": q,
                    "quota_amount": round(base * (1 + 0.08 * (year - 2024)) * random.uniform(0.9, 1.1), -3),
                })
    return quotas


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    reps = make_reps()
    accounts = make_accounts(reps)
    products = make_products()
    opportunities = make_opportunities(accounts, products)
    quotas = make_quotas(reps)

    tables = {
        "reps": reps,
        "accounts": accounts,
        "products": products,
        "opportunities": opportunities,
        "quotas": quotas,
    }

    con = duckdb.connect(DB_PATH)
    for name, rows in tables.items():
        csv_path = RAW_DIR / f"{name}.csv"
        write_csv(csv_path, rows)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM read_csv_auto('{csv_path.as_posix()}')")
        count = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        print(f"{name:<15} {count:>6,} rows")
    con.close()

    print(f"\nDone. CSVs in {RAW_DIR.as_posix()}/ and database in {DB_PATH}")


if __name__ == "__main__":
    main()
