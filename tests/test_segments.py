"""
Unit Tests — Segment Logic
Tests that segment definitions return expected accounts given
known signal values. Uses a controlled fixture database.
"""

import sqlite3
import tempfile
from pathlib import Path

import pandas as pd
import pytest

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from src.segment_builder import build_segments, get_segment_df, SEGMENT_QUERIES


# ── Fixture DB ─────────────────────────────────────────────────────────────────

FIXTURE_DDL = """
CREATE TABLE accounts (
    account_id TEXT PRIMARY KEY,
    company_name TEXT,
    industry TEXT,
    company_size TEXT,
    region TEXT,
    country TEXT,
    annual_revenue_tier TEXT,
    account_created_date TEXT,
    account_source TEXT,
    salesforce_id TEXT
);
CREATE TABLE contacts (
    contact_id TEXT PRIMARY KEY,
    account_id TEXT,
    email TEXT,
    first_name TEXT,
    last_name TEXT,
    job_title TEXT,
    job_level TEXT,
    department TEXT,
    contact_created_date TEXT,
    lead_source TEXT,
    lead_status TEXT,
    last_activity_date TEXT,
    email_opt_in INTEGER DEFAULT 1
);
CREATE TABLE account_signals (
    account_id TEXT PRIMARY KEY,
    company_size TEXT,
    industry TEXT,
    annual_revenue_tier TEXT,
    region TEXT,
    account_age_days REAL,
    engagement_score REAL,
    engagement_score_30d REAL,
    engagement_score_prior_30d REAL,
    frequency_30d INTEGER,
    frequency_90d INTEGER,
    engagement_velocity REAL,
    recency_days REAL,
    content_depth REAL,
    channel_diversity INTEGER,
    multi_contact_engagement INTEGER,
    campaigns_responded_90d INTEGER,
    total_campaigns_exposed INTEGER,
    campaign_response_rate REAL,
    peak_engagement_daypart TEXT,
    device_preference TEXT,
    last_campaign_id TEXT,
    days_since_opportunity REAL,
    has_won_opportunity INTEGER,
    has_open_opportunity INTEGER
);
CREATE TABLE segment_members (
    account_id TEXT,
    contact_id TEXT,
    segment_name TEXT,
    segment_priority INTEGER,
    qualification_date TEXT,
    expiration_date TEXT
);
"""


def make_fixture_db() -> Path:
    """
    Create a controlled fixture database with known accounts and signals
    that should (and should not) qualify for each segment.
    """
    tmp = tempfile.mktemp(suffix=".db")
    conn = sqlite3.connect(tmp)
    conn.executescript(FIXTURE_DDL)

    # Accounts
    accounts = [
        # (account_id, company_name, industry, company_size, region, country,
        #  revenue_tier, created_date, source, sf_id)
        ("HIGH",  "HighIntent Co",   "Technology","Enterprise","NA","US","100M_Plus","2022-01-01","Inbound","001HI"),
        ("ACC",   "Accelerate Inc",  "Finance",   "SMB",       "NA","US","1M_10M",  "2022-06-01","Outbound","001AC"),
        ("MULTI", "Multi Corp",      "Healthcare","Mid-Market","EMEA","UK","10M_100M","2022-03-01","Partner","001MU"),
        ("REENG", "ReEngage Ltd",    "Retail",    "SMB",       "APAC","JP","1M_10M",  "2022-09-01","Event","001RE"),
        ("NEWP",  "NewProspect LLC", "Media",     "SMB",       "LATAM","BR","Under_1M","2026-01-10","Organic","001NP"),
        ("ENT",   "Enterprise Co",   "Finance",   "Enterprise","NA","US","100M_Plus","2021-01-01","Inbound","001EN"),
        ("RISK",  "AtRisk Corp",     "Manufacturing","Mid-Market","EMEA","DE","10M_100M","2022-05-01","Outbound","001AR"),
        ("NONR",  "NonResponder Co", "Education", "SMB",       "NA","US","Under_1M","2022-07-01","Inbound","001NR"),
    ]
    conn.executemany("INSERT INTO accounts VALUES (?,?,?,?,?,?,?,?,?,?)", accounts)

    # Contacts (one per account, opted in, valid email)
    contacts = [
        ("C_HIGH",  "HIGH",  "hi@high.com",  "Hi","High","VP","VP","Engineering","2022-02-01","Inbound","MQL","2026-03-20",1),
        ("C_ACC",   "ACC",   "ac@acc.com",   "Ac","Acc","Dir","Director","Marketing","2022-07-01","Outbound","SQL","2026-03-25",1),
        ("C_MULTI", "MULTI", "mu@mu.com",    "Mu","Mul","Mgr","Manager","Sales","2022-04-01","Partner","SAL","2026-03-10",1),
        ("C_REENG", "REENG", "re@reeng.com", "Re","ReEng","IC","Individual Contributor","IT","2022-10-01","Event","Customer","2026-01-15",1),
        ("C_NEWP",  "NEWP",  "np@newp.com",  "New","Prosp","Mgr","Manager","Product","2026-01-15","Organic","New","2026-03-01",1),
        ("C_ENT",   "ENT",   "ent@ent.com",  "En","Terp","VP","VP","Finance","2021-02-01","Inbound","Customer","2026-02-01",1),
        ("C_RISK",  "RISK",  "risk@risk.com","At","Risk","Dir","Director","Operations","2022-06-01","Outbound","MQL","2026-01-01",1),
        ("C_NONR",  "NONR",  "nr@nr.com",    "Non","Resp","Mgr","Manager","Engineering","2022-08-01","Inbound","New","2026-01-20",1),
    ]
    conn.executemany("INSERT INTO contacts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", contacts)

    # Account signals — crafted to match/miss segment criteria
    # engagement_score p80 over these 8 accounts: sorted=[5,8,15,20,25,35,50,200] → p80 ≈ 50
    signals = [
        # (account_id, company_size, industry, annual_revenue_tier, region,
        #  account_age_days, eng_score, eng_30d, eng_prior_30d,
        #  freq_30d, freq_90d, velocity, recency_days, content_depth,
        #  channel_div, multi_contact, camp_resp_90d, total_camp_exp,
        #  camp_resp_rate, daypart, device, last_camp,
        #  days_since_opp, has_won_opp, has_open_opp)
        ("HIGH",  "Enterprise","Technology","100M_Plus","NA",
         1500, 200, 80, 40,  30, 90, 2.0, 5.0, 0.45, 5, 4, 8, 12, 0.67,
         "morning","desktop","CMP0001", 30.0,1,1),
        ("ACC",   "SMB","Finance","1M_10M","NA",
         1300, 35,  25, 10,  25, 50, 2.5, 20.0, 0.20, 3, 2, 5, 10, 0.50,
         "afternoon","mobile","CMP0002", None,0,0),
        ("MULTI", "Mid-Market","Healthcare","10M_100M","EMEA",
         1200, 50,  18, 15,  18, 55, 1.2, 10.0, 0.25, 4, 5, 6, 15, 0.40,
         "morning","desktop","CMP0003", 60.0,0,1),
        ("REENG", "SMB","Retail","1M_10M","APAC",
         1100, 25,  5, 8,    5, 25, 0.6, 45.0, 0.15, 2, 1, 3, 10, 0.30,
         "evening","mobile","CMP0004", None,0,0),
        ("NEWP",  "SMB","Media","Under_1M","LATAM",
         78,   15,  10, 5,   10, 20, 2.0, 8.0, 0.10, 2, 1, 2, 8,  0.25,
         "morning","mobile","CMP0005", None,0,0),
        ("ENT",   "Enterprise","Finance","100M_Plus","NA",
         1900, 20,  8, 6,    8, 20, 1.3, 25.0, 0.20, 3, 2, 4, 10, 0.40,
         "afternoon","desktop","CMP0006", 15.0,1,1),
        ("RISK",  "Mid-Market","Manufacturing","10M_100M","EMEA",
         1400, 8,   2, 10,   2, 15, -0.8, 75.0, 0.10, 1, 1, 1, 8,  0.13,
         "morning","desktop","CMP0007", None,0,0),
        ("NONR",  "SMB","Education","Under_1M","NA",
         1200, 5,   1, 2,    1, 8,  0.5, 30.0, 0.05, 1, 1, 1, 20, 0.05,
         "afternoon","mobile","CMP0008", None,0,0),
    ]
    conn.executemany("""
        INSERT INTO account_signals VALUES
        (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, signals)

    conn.commit()
    conn.close()
    return Path(tmp)


@pytest.fixture
def fixture_db():
    path = make_fixture_db()
    yield path
    path.unlink(missing_ok=True)


# ── Segment Logic Tests ────────────────────────────────────────────────────────

class TestSegmentDefinitions:
    def test_all_segments_defined(self):
        assert len(SEGMENT_QUERIES) == 8

    def test_segment_names(self):
        expected = {
            "High-Intent Accounts",
            "Accelerating Accounts",
            "Multi-Stakeholder Ready",
            "Re-Engagement Targets",
            "New Prospect Nurture",
            "Enterprise Expansion",
            "At-Risk Accounts",
            "Campaign Non-Responders",
        }
        assert set(SEGMENT_QUERIES.keys()) == expected

    def test_priorities_are_valid(self):
        for name, (priority, _) in SEGMENT_QUERIES.items():
            assert 1 <= priority <= 5, f"{name} has invalid priority {priority}"


class TestBuildSegments:
    def test_build_returns_dataframe(self, fixture_db):
        result = build_segments(db_path=fixture_db)
        assert isinstance(result, pd.DataFrame)
        assert "segment_name" in result.columns
        assert "unique_accounts" in result.columns

    def test_build_creates_segment_members(self, fixture_db):
        build_segments(db_path=fixture_db)
        import sqlite3
        conn = sqlite3.connect(fixture_db)
        count = conn.execute("SELECT COUNT(*) FROM segment_members").fetchone()[0]
        conn.close()
        assert count > 0

    def test_all_opt_in_contacts_only(self, fixture_db):
        """Segments should only contain opted-in contacts."""
        build_segments(db_path=fixture_db)
        import sqlite3
        conn = sqlite3.connect(fixture_db)
        df = pd.read_sql_query("""
            SELECT sm.contact_id, c.email_opt_in
            FROM segment_members sm
            JOIN contacts c ON sm.contact_id = c.contact_id
        """, conn)
        conn.close()
        assert (df["email_opt_in"] == 1).all(), "Opted-out contacts found in segments"

    def test_no_null_emails_in_segments(self, fixture_db):
        """No segment member should have a NULL email."""
        build_segments(db_path=fixture_db)
        import sqlite3
        conn = sqlite3.connect(fixture_db)
        df = pd.read_sql_query("""
            SELECT sm.contact_id, c.email
            FROM segment_members sm
            JOIN contacts c ON sm.contact_id = c.contact_id
        """, conn)
        conn.close()
        assert df["email"].notna().all(), "NULL emails found in segments"

    def test_high_intent_requires_content_depth(self, fixture_db):
        """High-Intent segment requires content_depth > 0.30."""
        build_segments(db_path=fixture_db)
        df = get_segment_df("High-Intent Accounts", db_path=fixture_db)
        # All accounts in High-Intent must have content_depth > 0.30 in signals
        import sqlite3
        conn = sqlite3.connect(fixture_db)
        signals = pd.read_sql_query(
            "SELECT account_id, content_depth FROM account_signals", conn
        )
        conn.close()
        seg_accounts = set(df["account_id"].unique()) if len(df) > 0 else set()
        if seg_accounts:
            for acc in seg_accounts:
                depth = signals[signals["account_id"] == acc]["content_depth"].iloc[0]
                assert depth > 0.30, f"Account {acc} has content_depth {depth} ≤ 0.30"

    def test_at_risk_requires_low_or_null_velocity(self, fixture_db):
        """At-Risk segment requires engagement_velocity IS NULL OR < 0.5."""
        build_segments(db_path=fixture_db)
        df = get_segment_df("At-Risk Accounts", db_path=fixture_db)
        import sqlite3
        conn = sqlite3.connect(fixture_db)
        signals = pd.read_sql_query(
            "SELECT account_id, engagement_velocity FROM account_signals", conn
        )
        conn.close()
        seg_accounts = set(df["account_id"].unique()) if len(df) > 0 else set()
        for acc in seg_accounts:
            row = signals[signals["account_id"] == acc]
            if len(row) == 0:
                continue
            vel = row["engagement_velocity"].iloc[0]
            assert pd.isna(vel) or vel < 0.5, \
                f"Account {acc} has velocity {vel}, expected IS NULL or < 0.5"

    def test_enterprise_expansion_only_enterprise(self, fixture_db):
        """Enterprise Expansion segment should only contain Enterprise-size accounts."""
        build_segments(db_path=fixture_db)
        df = get_segment_df("Enterprise Expansion", db_path=fixture_db)
        if len(df) > 0:
            assert (df["company_size"] == "Enterprise").all(), \
                "Non-Enterprise accounts found in Enterprise Expansion segment"

    def test_new_prospect_age_under_90(self, fixture_db):
        """New Prospect Nurture must only include accounts < 90 days old."""
        build_segments(db_path=fixture_db)
        import sqlite3
        conn = sqlite3.connect(fixture_db)
        signals = pd.read_sql_query(
            "SELECT account_id, account_age_days FROM account_signals", conn
        )
        conn.close()
        df = get_segment_df("New Prospect Nurture", db_path=fixture_db)
        if len(df) > 0:
            for acc in df["account_id"].unique():
                age = signals[signals["account_id"] == acc]["account_age_days"].iloc[0]
                assert age < 90, f"Account {acc} has age {age} days, expected < 90"

    def test_get_segment_df_columns(self, fixture_db):
        """get_segment_df returns expected columns."""
        build_segments(db_path=fixture_db)
        df = get_segment_df("High-Intent Accounts", db_path=fixture_db)
        required_cols = {"account_id", "contact_id", "segment_name",
                         "segment_priority", "company_name", "industry"}
        assert required_cols.issubset(set(df.columns))
