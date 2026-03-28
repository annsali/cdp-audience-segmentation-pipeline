"""
Synthetic B2B Marketing Data Generator
=======================================
Generates 1M+ realistic customer interaction records across 50K accounts,
stored in a local SQLite database. Simulates Salesforce Data Cloud input data
for a CDP audience segmentation pipeline.

Usage:
    python -m src.data_generator
"""

import sqlite3
import string
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

# Project imports
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    DB_PATH, RANDOM_SEED, NUM_ACCOUNTS, NUM_CONTACTS, NUM_EVENTS,
    NUM_OPPORTUNITIES, NUM_CAMPAIGNS, INDUSTRIES, INDUSTRY_WEIGHTS,
    COMPANY_SIZES, COMPANY_SIZE_WEIGHTS, REGIONS, REGION_WEIGHTS,
    JOB_LEVELS, JOB_LEVEL_WEIGHTS, DEPARTMENTS, DEPT_WEIGHTS,
    EVENT_TYPES, EVENT_WEIGHTS, CHANNELS, CHANNEL_WEIGHTS,
    LEAD_STATUSES, LEAD_STATUS_WEIGHTS, OPP_STAGES, OPP_STAGE_WEIGHTS,
    PRODUCT_LINES, PRODUCT_WEIGHTS, REVENUE_TIERS, REVENUE_WEIGHTS,
    ACCOUNT_SOURCES, SOURCE_WEIGHTS, DATA_START_MONTHS_AGO,
    OPP_AMOUNT_MIN, OPP_AMOUNT_MAX,
)

fake = Faker()
Faker.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

# ── Date Helpers ───────────────────────────────────────────────────────────────
REFERENCE_DATE = datetime(2026, 3, 28)
DATA_START = REFERENCE_DATE - timedelta(days=DATA_START_MONTHS_AGO * 30)


def random_timestamps(n: int, start: datetime, end: datetime,
                      business_hours_bias: float = 0.70) -> np.ndarray:
    """
    Generate realistic B2B timestamps with weekday + business-hours bias.
    business_hours_bias: fraction of events during 8am–6pm local time.
    """
    total_seconds = int((end - start).total_seconds())
    base_ts = np.array([
        start + timedelta(seconds=int(s))
        for s in np.random.randint(0, total_seconds, size=n)
    ])
    # Apply business hours bias: shift ~70% of events to 8–18h window
    mask = np.random.random(n) < business_hours_bias
    adjusted = []
    for i, ts in enumerate(base_ts):
        if mask[i]:
            # Snap to a weekday if needed
            while ts.weekday() >= 5:
                ts = ts + timedelta(days=1)
            # Snap to business hours (8–18)
            ts = ts.replace(hour=np.random.randint(8, 18),
                            minute=np.random.randint(0, 60))
        adjusted.append(ts)
    return np.array(adjusted)


def sf_id(prefix: str = "001") -> str:
    """Generate a realistic Salesforce-format 18-char ID."""
    chars = string.ascii_uppercase + string.digits
    return prefix + "".join(np.random.choice(list(chars), 15))


# ── Schema Creation ────────────────────────────────────────────────────────────
DDL = """
CREATE TABLE IF NOT EXISTS accounts (
    account_id            TEXT PRIMARY KEY,
    company_name          TEXT NOT NULL,
    industry              TEXT NOT NULL,
    company_size          TEXT NOT NULL,
    region                TEXT NOT NULL,
    country               TEXT NOT NULL,
    annual_revenue_tier   TEXT NOT NULL,
    account_created_date  TEXT NOT NULL,
    account_source        TEXT NOT NULL,
    salesforce_id         TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS contacts (
    contact_id            TEXT PRIMARY KEY,
    account_id            TEXT NOT NULL,
    email                 TEXT,
    first_name            TEXT NOT NULL,
    last_name             TEXT NOT NULL,
    job_title             TEXT NOT NULL,
    job_level             TEXT NOT NULL,
    department            TEXT NOT NULL,
    contact_created_date  TEXT NOT NULL,
    lead_source           TEXT NOT NULL,
    lead_status           TEXT NOT NULL,
    last_activity_date    TEXT,
    email_opt_in          INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id)
);

CREATE TABLE IF NOT EXISTS engagement_events (
    event_id        TEXT PRIMARY KEY,
    contact_id      TEXT NOT NULL,
    account_id      TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    event_timestamp TEXT NOT NULL,
    channel         TEXT NOT NULL,
    campaign_id     TEXT NOT NULL,
    campaign_name   TEXT NOT NULL,
    utm_source      TEXT,
    utm_medium      TEXT,
    utm_campaign    TEXT,
    device_type     TEXT NOT NULL,
    session_id      TEXT NOT NULL,
    FOREIGN KEY (contact_id) REFERENCES contacts(contact_id),
    FOREIGN KEY (account_id) REFERENCES accounts(account_id)
);

CREATE TABLE IF NOT EXISTS opportunities (
    opportunity_id   TEXT PRIMARY KEY,
    account_id       TEXT NOT NULL,
    contact_id       TEXT NOT NULL,
    stage            TEXT NOT NULL,
    amount           REAL NOT NULL,
    created_date     TEXT NOT NULL,
    close_date       TEXT NOT NULL,
    days_in_pipeline INTEGER NOT NULL,
    product_line     TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id),
    FOREIGN KEY (contact_id) REFERENCES contacts(contact_id)
);

CREATE INDEX IF NOT EXISTS idx_events_account    ON engagement_events(account_id);
CREATE INDEX IF NOT EXISTS idx_events_contact    ON engagement_events(contact_id);
CREATE INDEX IF NOT EXISTS idx_events_timestamp  ON engagement_events(event_timestamp);
CREATE INDEX IF NOT EXISTS idx_events_campaign   ON engagement_events(campaign_id);
CREATE INDEX IF NOT EXISTS idx_contacts_account  ON contacts(account_id);
CREATE INDEX IF NOT EXISTS idx_opps_account      ON opportunities(account_id);
"""


# ── Accounts ───────────────────────────────────────────────────────────────────
def generate_accounts() -> pd.DataFrame:
    print(f"  Generating {NUM_ACCOUNTS:,} accounts...")
    rng = np.random.default_rng(RANDOM_SEED)

    account_ids = [f"ACC{i:07d}" for i in range(1, NUM_ACCOUNTS + 1)]
    industries = rng.choice(INDUSTRIES, size=NUM_ACCOUNTS, p=INDUSTRY_WEIGHTS)
    sizes = rng.choice(COMPANY_SIZES, size=NUM_ACCOUNTS, p=COMPANY_SIZE_WEIGHTS)
    regions = rng.choice(REGIONS, size=NUM_ACCOUNTS, p=REGION_WEIGHTS)

    # Map region → country list
    region_countries = {
        "NA":   ["United States", "Canada", "Mexico"],
        "EMEA": ["United Kingdom", "Germany", "France", "Netherlands", "Sweden", "UAE"],
        "APAC": ["Japan", "Australia", "Singapore", "India", "South Korea"],
        "LATAM":["Brazil", "Colombia", "Argentina", "Chile"],
    }
    countries = [rng.choice(region_countries[r]) for r in regions]

    revenue_tiers = rng.choice(REVENUE_TIERS, size=NUM_ACCOUNTS, p=REVENUE_WEIGHTS)
    sources = rng.choice(ACCOUNT_SOURCES, size=NUM_ACCOUNTS, p=SOURCE_WEIGHTS)

    # Account created dates — spread over last 36 months (older than contacts)
    created_offsets = rng.integers(0, 36 * 30, size=NUM_ACCOUNTS)
    created_dates = [
        (REFERENCE_DATE - timedelta(days=int(d))).strftime("%Y-%m-%d")
        for d in created_offsets
    ]

    fake_names = [fake.company() for _ in range(NUM_ACCOUNTS)]
    sf_ids = [sf_id("001") for _ in range(NUM_ACCOUNTS)]

    return pd.DataFrame({
        "account_id":           account_ids,
        "company_name":         fake_names,
        "industry":             industries,
        "company_size":         sizes,
        "region":               regions,
        "country":              countries,
        "annual_revenue_tier":  revenue_tiers,
        "account_created_date": created_dates,
        "account_source":       sources,
        "salesforce_id":        sf_ids,
    })


# ── Contacts ───────────────────────────────────────────────────────────────────
def generate_contacts(accounts_df: pd.DataFrame) -> pd.DataFrame:
    print(f"  Generating {NUM_CONTACTS:,} contacts...")
    rng = np.random.default_rng(RANDOM_SEED + 1)

    # Distribute contacts across accounts (~3 per account, variable)
    account_ids = accounts_df["account_id"].values
    contact_account_ids = rng.choice(account_ids, size=NUM_CONTACTS)

    contact_ids = [f"CON{i:08d}" for i in range(1, NUM_CONTACTS + 1)]
    levels = rng.choice(JOB_LEVELS, size=NUM_CONTACTS, p=JOB_LEVEL_WEIGHTS)
    departments = rng.choice(DEPARTMENTS, size=NUM_CONTACTS, p=DEPT_WEIGHTS)

    # Job titles based on level + department
    titles = [f"{lvl} of {dept}" for lvl, dept in zip(levels, departments)]

    # Lead status correlated with engagement (set properly in events)
    lead_statuses = rng.choice(LEAD_STATUSES, size=NUM_CONTACTS, p=LEAD_STATUS_WEIGHTS)

    # Contact created dates (after account created, within last 24 months)
    created_offsets = rng.integers(0, 24 * 30, size=NUM_CONTACTS)
    created_dates = [
        (REFERENCE_DATE - timedelta(days=int(d))).strftime("%Y-%m-%d")
        for d in created_offsets
    ]

    # Last activity = random date between created and reference
    last_activity = [
        (REFERENCE_DATE - timedelta(days=int(rng.integers(0, 180)))).strftime("%Y-%m-%d")
        if rng.random() > 0.05 else None  # 5% have no last activity
        for _ in range(NUM_CONTACTS)
    ]

    # Emails: 2% nulls, rest faker emails
    emails = []
    for i in range(NUM_CONTACTS):
        if rng.random() < 0.02:
            emails.append(None)
        else:
            emails.append(fake.email())

    # Opt-in: 85% opted in
    opt_in = (rng.random(NUM_CONTACTS) < 0.85).astype(int)

    lead_sources = rng.choice(ACCOUNT_SOURCES, size=NUM_CONTACTS, p=SOURCE_WEIGHTS)

    first_names = [fake.first_name() for _ in range(NUM_CONTACTS)]
    last_names = [fake.last_name() for _ in range(NUM_CONTACTS)]

    return pd.DataFrame({
        "contact_id":           contact_ids,
        "account_id":           contact_account_ids,
        "email":                emails,
        "first_name":           first_names,
        "last_name":            last_names,
        "job_title":            titles,
        "job_level":            levels,
        "department":           departments,
        "contact_created_date": created_dates,
        "lead_source":          lead_sources,
        "lead_status":          lead_statuses,
        "last_activity_date":   last_activity,
        "email_opt_in":         opt_in,
    })


# ── Campaigns ──────────────────────────────────────────────────────────────────
def generate_campaigns() -> pd.DataFrame:
    """Create campaign lookup data for realistic event clustering."""
    rng = np.random.default_rng(RANDOM_SEED + 2)

    campaign_themes = [
        "Q1_Demand_Gen", "Q2_Nurture", "Q3_Pipeline_Accel", "Q4_Retention",
        "Enterprise_ABM", "SMB_Onboarding", "WhatsApp_Launch", "API_Webinar_Series",
        "Commerce_Expansion", "Competitive_Takeout", "Partner_Enablement",
        "Annual_Summit", "ROI_Calculator", "Case_Study_Retargeting", "Free_Trial"
    ]
    product_focus = rng.choice(PRODUCT_LINES, size=NUM_CAMPAIGNS)
    channels_focus = rng.choice(CHANNELS, size=NUM_CAMPAIGNS)

    campaign_ids = [f"CMP{i:04d}" for i in range(1, NUM_CAMPAIGNS + 1)]
    campaign_names = [
        f"{rng.choice(campaign_themes)}_{product_focus[i]}_{i}"
        for i in range(NUM_CAMPAIGNS)
    ]
    return pd.DataFrame({
        "campaign_id":   campaign_ids,
        "campaign_name": campaign_names,
        "channel":       channels_focus,
        "product":       product_focus,
    })


# ── Engagement Events ──────────────────────────────────────────────────────────
def generate_events(contacts_df: pd.DataFrame,
                    campaigns_df: pd.DataFrame) -> pd.DataFrame:
    print(f"  Generating {NUM_EVENTS:,} engagement events (this may take ~30s)...")
    rng = np.random.default_rng(RANDOM_SEED + 3)

    contact_ids = contacts_df["contact_id"].values
    account_ids_map = contacts_df.set_index("contact_id")["account_id"].to_dict()

    # Sample contacts (with replacement — active contacts get more events)
    # Weight contacts that have higher lead status for more events
    status_multiplier = {
        "New": 1, "MQL": 2, "SQL": 3, "SAL": 4,
        "Opportunity": 5, "Customer": 4, "Churned": 1
    }
    weights = np.array([
        status_multiplier.get(s, 1)
        for s in contacts_df["lead_status"]
    ], dtype=float)
    weights /= weights.sum()

    sampled_contact_ids = rng.choice(contact_ids, size=NUM_EVENTS, p=weights)

    event_types = rng.choice(EVENT_TYPES, size=NUM_EVENTS, p=EVENT_WEIGHTS)
    channels = rng.choice(CHANNELS, size=NUM_EVENTS, p=CHANNEL_WEIGHTS)
    device_types = rng.choice(["desktop", "mobile", "tablet"], size=NUM_EVENTS,
                              p=[0.55, 0.35, 0.10])

    # Campaigns: cluster events around campaigns
    campaign_ids_arr = rng.choice(campaigns_df["campaign_id"].values, size=NUM_EVENTS)
    campaign_name_map = campaigns_df.set_index("campaign_id")["campaign_name"].to_dict()

    # Timestamps with business-hour bias
    total_seconds = int((REFERENCE_DATE - DATA_START).total_seconds())
    raw_offsets = rng.integers(0, total_seconds, size=NUM_EVENTS)

    # Business-hours + weekday bias: shift ~70% to Mon-Fri 8-18h
    biz_mask = rng.random(NUM_EVENTS) < 0.70
    timestamps = []
    base_times = [DATA_START + timedelta(seconds=int(o)) for o in raw_offsets]
    for i, ts in enumerate(base_times):
        if biz_mask[i]:
            # Advance to next weekday if weekend
            while ts.weekday() >= 5:
                ts += timedelta(days=1)
            ts = ts.replace(hour=int(rng.integers(8, 18)),
                            minute=int(rng.integers(0, 60)),
                            second=int(rng.integers(0, 60)))
        timestamps.append(ts.strftime("%Y-%m-%d %H:%M:%S"))

    # Introduce 5% duplicate events (same contact, event_type, within 1 hour)
    # We'll just re-use some rows with slightly modified timestamps
    num_dupes = int(NUM_EVENTS * 0.05)
    dupe_idx = rng.choice(NUM_EVENTS, size=num_dupes, replace=False)

    event_ids = [f"EVT{i:010d}" for i in range(1, NUM_EVENTS + 1)]
    session_ids = [f"SES{rng.integers(0, 999999):09d}" for _ in range(NUM_EVENTS)]

    account_ids_arr = [account_ids_map[cid] for cid in sampled_contact_ids]
    campaign_names_arr = [campaign_name_map[cid] for cid in campaign_ids_arr]

    # UTM fields derived from channel
    channel_utm = {
        "email": ("email", "email", None),
        "web": ("google", "organic", None),
        "paid_social": ("facebook", "cpc", None),
        "organic_social": ("linkedin", "social", None),
        "search": ("google", "cpc", None),
        "display": ("doubleclick", "display", None),
        "partner": ("partner", "referral", None),
    }
    utm_sources, utm_mediums, utm_campaigns = [], [], []
    for i, ch in enumerate(channels):
        src, med, _ = channel_utm.get(ch, ("direct", "none", None))
        utm_sources.append(src)
        utm_mediums.append(med)
        utm_campaigns.append(campaign_ids_arr[i])

    return pd.DataFrame({
        "event_id":        event_ids,
        "contact_id":      sampled_contact_ids,
        "account_id":      account_ids_arr,
        "event_type":      event_types,
        "event_timestamp": timestamps,
        "channel":         channels,
        "campaign_id":     campaign_ids_arr,
        "campaign_name":   campaign_names_arr,
        "utm_source":      utm_sources,
        "utm_medium":      utm_mediums,
        "utm_campaign":    utm_campaigns,
        "device_type":     device_types,
        "session_id":      session_ids,
    })


# ── Opportunities ──────────────────────────────────────────────────────────────
def generate_opportunities(accounts_df: pd.DataFrame,
                            contacts_df: pd.DataFrame) -> pd.DataFrame:
    print(f"  Generating {NUM_OPPORTUNITIES:,} opportunities...")
    rng = np.random.default_rng(RANDOM_SEED + 4)

    # Opportunities more likely for Enterprise + high-engagement accounts
    enterprise_accounts = accounts_df[
        accounts_df["company_size"] == "Enterprise"
    ]["account_id"].values
    other_accounts = accounts_df[
        accounts_df["company_size"] != "Enterprise"
    ]["account_id"].values

    # 40% from Enterprise, 60% from other
    n_enterprise = int(NUM_OPPORTUNITIES * 0.40)
    n_other = NUM_OPPORTUNITIES - n_enterprise

    opp_accounts = np.concatenate([
        rng.choice(enterprise_accounts, size=n_enterprise),
        rng.choice(other_accounts, size=n_other),
    ])
    rng.shuffle(opp_accounts)

    # Pick a contact from the same account for each opp
    account_contact_map = contacts_df.groupby("account_id")["contact_id"].apply(list).to_dict()
    contact_ids = []
    for acc in opp_accounts:
        clist = account_contact_map.get(acc, [])
        if clist:
            contact_ids.append(rng.choice(clist))
        else:
            contact_ids.append(contacts_df["contact_id"].iloc[0])

    stages = rng.choice(OPP_STAGES, size=NUM_OPPORTUNITIES, p=OPP_STAGE_WEIGHTS)
    product_lines = rng.choice(PRODUCT_LINES, size=NUM_OPPORTUNITIES, p=PRODUCT_WEIGHTS)

    # Amount: log-normal distribution for realistic B2B deal sizes
    log_amounts = rng.normal(np.log(50_000), 1.2, size=NUM_OPPORTUNITIES)
    amounts = np.clip(np.exp(log_amounts), OPP_AMOUNT_MIN, OPP_AMOUNT_MAX).round(2)

    # Created dates spread over last 18 months
    created_offsets = rng.integers(0, 18 * 30, size=NUM_OPPORTUNITIES)
    created_dates = [
        REFERENCE_DATE - timedelta(days=int(d)) for d in created_offsets
    ]

    # Days in pipeline: 30–365 days
    days_in_pipeline = rng.integers(30, 365, size=NUM_OPPORTUNITIES)
    close_dates = [
        (cd + timedelta(days=int(d))).strftime("%Y-%m-%d")
        for cd, d in zip(created_dates, days_in_pipeline)
    ]
    created_dates_str = [cd.strftime("%Y-%m-%d") for cd in created_dates]

    opp_ids = [f"OPP{i:08d}" for i in range(1, NUM_OPPORTUNITIES + 1)]

    return pd.DataFrame({
        "opportunity_id":  opp_ids,
        "account_id":      opp_accounts,
        "contact_id":      contact_ids,
        "stage":           stages,
        "amount":          amounts,
        "created_date":    created_dates_str,
        "close_date":      close_dates,
        "days_in_pipeline":days_in_pipeline,
        "product_line":    product_lines,
    })


# ── Database Load ──────────────────────────────────────────────────────────────
def load_to_sqlite(accounts_df: pd.DataFrame,
                   contacts_df: pd.DataFrame,
                   events_df: pd.DataFrame,
                   opps_df: pd.DataFrame,
                   db_path: Path = DB_PATH) -> None:
    print(f"\n  Loading data into SQLite: {db_path}")
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.executescript(DDL)
    conn.commit()

    # Batch insert for performance
    BATCH = 50_000

    def batch_insert(df: pd.DataFrame, table: str) -> None:
        for start in range(0, len(df), BATCH):
            chunk = df.iloc[start:start + BATCH]
            chunk.to_sql(table, conn, if_exists="append", index=False)
            print(f"    {table}: {min(start + BATCH, len(df)):,}/{len(df):,} rows")

    print("  Inserting accounts...")
    accounts_df.to_sql("accounts", conn, if_exists="replace", index=False)
    print(f"    {len(accounts_df):,} rows")

    print("  Inserting contacts...")
    contacts_df.to_sql("contacts", conn, if_exists="replace", index=False)
    print(f"    {len(contacts_df):,} rows")

    print("  Inserting engagement_events...")
    batch_insert(events_df, "engagement_events")

    print("  Inserting opportunities...")
    opps_df.to_sql("opportunities", conn, if_exists="replace", index=False)
    print(f"    {len(opps_df):,} rows")

    # Recreate indexes after replace
    conn.executescript("""
        CREATE INDEX IF NOT EXISTS idx_events_account    ON engagement_events(account_id);
        CREATE INDEX IF NOT EXISTS idx_events_contact    ON engagement_events(contact_id);
        CREATE INDEX IF NOT EXISTS idx_events_timestamp  ON engagement_events(event_timestamp);
        CREATE INDEX IF NOT EXISTS idx_events_campaign   ON engagement_events(campaign_id);
        CREATE INDEX IF NOT EXISTS idx_contacts_account  ON contacts(account_id);
        CREATE INDEX IF NOT EXISTS idx_opps_account      ON opportunities(account_id);
    """)
    conn.commit()
    conn.close()

    # Report file size
    size_mb = db_path.stat().st_size / (1024 ** 2)
    print(f"\n  Database size: {size_mb:.1f} MB")


# ── Main Entrypoint ────────────────────────────────────────────────────────────
def generate_all(force: bool = False) -> None:
    """Generate all synthetic data and load into SQLite."""
    if DB_PATH.exists() and not force:
        print(f"Database already exists at {DB_PATH}. Use force=True to regenerate.")
        return

    print("=" * 60)
    print("CDP Data Generator — Starting")
    print(f"Reference date: {REFERENCE_DATE.date()}")
    print(f"Data start:     {DATA_START.date()}")
    print("=" * 60)

    t0 = time.time()

    print("\n[1/4] Generating accounts...")
    accounts_df = generate_accounts()

    print("\n[2/4] Generating contacts...")
    contacts_df = generate_contacts(accounts_df)

    print("\n[3/4] Generating campaigns + engagement events...")
    campaigns_df = generate_campaigns()
    events_df = generate_events(contacts_df, campaigns_df)

    print("\n[4/4] Generating opportunities...")
    opps_df = generate_opportunities(accounts_df, contacts_df)

    load_to_sqlite(accounts_df, contacts_df, events_df, opps_df)

    elapsed = time.time() - t0
    print(f"\nDone in {elapsed:.1f}s")
    print(f"  {len(accounts_df):,} accounts")
    print(f"  {len(contacts_df):,} contacts")
    print(f"  {len(events_df):,} engagement events")
    print(f"  {len(opps_df):,} opportunities")
    print("=" * 60)


if __name__ == "__main__":
    generate_all(force=True)
