"""
Audience Segment Builder
=========================
Creates 8 audience segments using account signals computed by
the signal engine. Each segment is defined in SQL and executed
against the CDP SQLite database.

Output is written to the `segment_members` table, which stores
account_id, contact_id, segment_name, priority, and dates.

Usage:
    python -m src.segment_builder
"""

import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import DB_PATH, SEGMENT_EXPIRATION_DAYS

REF_DATE = "2026-03-28"
EXPIRY_DATE = "2026-04-27"   # REF_DATE + 30 days


# ── Segment SQL Definitions ────────────────────────────────────────────────────
# Each segment produces: account_id, contact_id, segment_name,
#                        segment_priority, qualification_date, expiration_date

SEGMENT_QUERIES: dict[str, tuple[int, str]] = {

    "High-Intent Accounts": (1, """
        -- Accounts with top-quintile engagement, recent activity, and high
        -- content depth (demo/trial/webinar events signal purchase intent).
        WITH p80 AS (
            SELECT engagement_score AS threshold
            FROM account_signals
            WHERE engagement_score > 0
            ORDER BY engagement_score ASC
            LIMIT 1
            OFFSET (
                SELECT CAST(COUNT(*) * 0.80 AS INTEGER)
                FROM account_signals WHERE engagement_score > 0
            ) - 1
        )
        SELECT DISTINCT
            s.account_id,
            c.contact_id,
            'High-Intent Accounts'          AS segment_name,
            1                               AS segment_priority,
            '{ref}'                         AS qualification_date,
            '{exp}'                         AS expiration_date
        FROM account_signals s
        CROSS JOIN p80
        JOIN contacts c ON s.account_id = c.account_id
        WHERE s.engagement_score > p80.threshold
          AND s.content_depth > 0.30
          AND s.recency_days < 14
          AND s.recency_days IS NOT NULL
          AND c.email_opt_in = 1
          AND c.email IS NOT NULL
    """),

    "Accelerating Accounts": (2, """
        -- Accounts whose 30-day engagement rate is 50%+ above their
        -- 90-day baseline — engagement is accelerating. Strike now.
        SELECT DISTINCT
            s.account_id,
            c.contact_id,
            'Accelerating Accounts'         AS segment_name,
            2                               AS segment_priority,
            '{ref}'                         AS qualification_date,
            '{exp}'                         AS expiration_date
        FROM account_signals s
        JOIN contacts c ON s.account_id = c.account_id
        WHERE s.engagement_velocity > 1.5
          AND s.engagement_velocity IS NOT NULL
          AND s.frequency_90d > 0
          AND s.frequency_30d > (s.frequency_90d / 3.0) * 1.5
          AND c.email_opt_in = 1
          AND c.email IS NOT NULL
    """),

    "Multi-Stakeholder Ready": (1, """
        -- Accounts with 3+ engaged contacts across 3+ channels — buying
        -- committee formation signal ideal for ABM campaigns.
        SELECT DISTINCT
            s.account_id,
            c.contact_id,
            'Multi-Stakeholder Ready'       AS segment_name,
            1                               AS segment_priority,
            '{ref}'                         AS qualification_date,
            '{exp}'                         AS expiration_date
        FROM account_signals s
        JOIN contacts c ON s.account_id = c.account_id
        WHERE s.multi_contact_engagement >= 3
          AND s.channel_diversity >= 3
          AND c.email_opt_in = 1
          AND c.email IS NOT NULL
    """),

    "Re-Engagement Targets": (3, """
        -- Lapsed accounts (30–90 days inactive) with above-median historical
        -- engagement. High-value win-back candidates.
        WITH p50 AS (
            SELECT engagement_score AS threshold
            FROM account_signals
            WHERE engagement_score > 0
            ORDER BY engagement_score ASC
            LIMIT 1
            OFFSET (
                SELECT CAST(COUNT(*) * 0.50 AS INTEGER)
                FROM account_signals WHERE engagement_score > 0
            ) - 1
        )
        SELECT DISTINCT
            s.account_id,
            c.contact_id,
            'Re-Engagement Targets'         AS segment_name,
            3                               AS segment_priority,
            '{ref}'                         AS qualification_date,
            '{exp}'                         AS expiration_date
        FROM account_signals s
        CROSS JOIN p50
        JOIN contacts c ON s.account_id = c.account_id
        WHERE s.recency_days BETWEEN 30 AND 90
          AND s.engagement_score > p50.threshold
          AND c.email_opt_in = 1
          AND c.email IS NOT NULL
    """),

    "New Prospect Nurture": (4, """
        -- New accounts (<90 days old) showing above-30th-percentile
        -- engagement. Catch them early with educational top-of-funnel content.
        WITH p30 AS (
            SELECT engagement_score AS threshold
            FROM account_signals
            WHERE engagement_score > 0
            ORDER BY engagement_score ASC
            LIMIT 1
            OFFSET (
                SELECT CAST(COUNT(*) * 0.30 AS INTEGER)
                FROM account_signals WHERE engagement_score > 0
            ) - 1
        )
        SELECT DISTINCT
            s.account_id,
            c.contact_id,
            'New Prospect Nurture'          AS segment_name,
            4                               AS segment_priority,
            '{ref}'                         AS qualification_date,
            '{exp}'                         AS expiration_date
        FROM account_signals s
        CROSS JOIN p30
        JOIN contacts c ON s.account_id = c.account_id
        WHERE s.account_age_days < 90
          AND s.engagement_score > p30.threshold
          AND c.email_opt_in = 1
          AND c.email IS NOT NULL
    """),

    "Enterprise Expansion": (2, """
        -- Enterprise accounts with active/won opportunities still engaging —
        -- prime upsell/cross-sell targets.
        SELECT DISTINCT
            s.account_id,
            c.contact_id,
            'Enterprise Expansion'          AS segment_name,
            2                               AS segment_priority,
            '{ref}'                         AS qualification_date,
            '{exp}'                         AS expiration_date
        FROM account_signals s
        JOIN accounts a ON s.account_id = a.account_id
        JOIN contacts c ON s.account_id = c.account_id
        WHERE a.company_size = 'Enterprise'
          AND (s.has_open_opportunity = 1 OR s.has_won_opportunity = 1)
          AND s.engagement_score > 0
          AND (s.engagement_velocity IS NULL OR s.engagement_velocity >= 0)
          AND c.email_opt_in = 1
          AND c.email IS NOT NULL
    """),

    "At-Risk Accounts": (1, """
        -- Accounts showing strong disengagement: either their current-period
        -- engagement has dropped to less than 50% of the prior period
        -- (velocity < 0.5), OR they have gone completely silent (velocity IS NULL
        -- meaning zero activity in both the last 30 and prior 30-day windows)
        -- but had historical 90-day engagement. Retention campaign priority.
        SELECT DISTINCT
            s.account_id,
            c.contact_id,
            'At-Risk Accounts'              AS segment_name,
            1                               AS segment_priority,
            '{ref}'                         AS qualification_date,
            '{exp}'                         AS expiration_date
        FROM account_signals s
        JOIN contacts c ON s.account_id = c.account_id
        WHERE s.recency_days > 60
          AND s.frequency_90d > 0
          AND (s.engagement_velocity IS NULL OR s.engagement_velocity < 0.5)
          AND c.email_opt_in = 1
          AND c.email IS NOT NULL
    """),

    "Campaign Non-Responders": (5, """
        -- Accounts exposed to 3+ campaigns but response rate <10%.
        -- Exclude from broad campaigns or switch channel strategy.
        SELECT DISTINCT
            s.account_id,
            c.contact_id,
            'Campaign Non-Responders'       AS segment_name,
            5                               AS segment_priority,
            '{ref}'                         AS qualification_date,
            '{exp}'                         AS expiration_date
        FROM account_signals s
        JOIN contacts c ON s.account_id = c.account_id
        WHERE s.campaign_response_rate < 0.10
          AND s.total_campaigns_exposed >= 3
          AND c.email_opt_in = 1
          AND c.email IS NOT NULL
    """),
}


# ── Segment Creation DDL ───────────────────────────────────────────────────────
SEGMENT_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS segment_members (
    account_id          TEXT NOT NULL,
    contact_id          TEXT NOT NULL,
    segment_name        TEXT NOT NULL,
    segment_priority    INTEGER NOT NULL,
    qualification_date  TEXT NOT NULL,
    expiration_date     TEXT NOT NULL,
    PRIMARY KEY (account_id, contact_id, segment_name)
);
CREATE INDEX IF NOT EXISTS idx_seg_members_account
    ON segment_members(account_id);
CREATE INDEX IF NOT EXISTS idx_seg_members_segment
    ON segment_members(segment_name);
"""


def build_segments(db_path: Path = DB_PATH,
                   ref_date: str = REF_DATE,
                   expiry_date: str = EXPIRY_DATE) -> pd.DataFrame:
    """
    Build all 8 segments and write to `segment_members` table.

    Returns a summary DataFrame with segment name and row counts.
    """
    conn = sqlite3.connect(db_path)
    conn.executescript(SEGMENT_TABLE_DDL)
    # Clear existing segment data for a clean rebuild
    conn.execute("DELETE FROM segment_members")
    conn.commit()

    rows_inserted = {}
    print("  Building audience segments...")

    for seg_name, (priority, query_template) in SEGMENT_QUERIES.items():
        sql = query_template.format(ref=ref_date, exp=expiry_date).strip()

        try:
            df = pd.read_sql_query(sql, conn)
            if len(df) > 0:
                df.to_sql("segment_members", conn, if_exists="append", index=False)
                conn.commit()
            rows_inserted[seg_name] = len(df)
            print(f"    [{priority}] {seg_name}: {len(df):,} contact records")
        except Exception as e:
            print(f"    ERROR building '{seg_name}': {e}")
            rows_inserted[seg_name] = 0

    conn.close()

    summary = pd.DataFrame([
        {"segment_name": k, "contact_records": v}
        for k, v in rows_inserted.items()
    ])
    summary["account_records"] = None  # populated below
    return _enrich_summary(summary, db_path)


def _enrich_summary(summary: pd.DataFrame, db_path: Path) -> pd.DataFrame:
    """Add account counts and avg engagement scores to the summary."""
    conn = sqlite3.connect(db_path)
    enriched = pd.read_sql_query("""
        SELECT
            sm.segment_name,
            COUNT(DISTINCT sm.account_id)  AS unique_accounts,
            COUNT(DISTINCT sm.contact_id)  AS unique_contacts,
            AVG(s.engagement_score)        AS avg_engagement_score,
            AVG(s.content_depth)           AS avg_content_depth,
            AVG(s.recency_days)            AS avg_recency_days
        FROM segment_members sm
        LEFT JOIN account_signals s ON sm.account_id = s.account_id
        GROUP BY sm.segment_name
        ORDER BY unique_accounts DESC
    """, conn)
    conn.close()
    return enriched


def get_segment_df(segment_name: str, db_path: Path = DB_PATH) -> pd.DataFrame:
    """Retrieve all records for a named segment."""
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT sm.*, c.email, c.first_name, c.last_name,
               c.job_title, c.job_level, c.department,
               a.company_name, a.industry, a.company_size,
               a.salesforce_id, a.annual_revenue_tier
        FROM segment_members sm
        JOIN contacts c ON sm.contact_id = c.contact_id
        JOIN accounts a ON sm.account_id = a.account_id
        WHERE sm.segment_name = ?
    """, conn, params=(segment_name,))
    conn.close()
    return df


def get_all_segments_df(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Retrieve full segment member table with contact + account detail."""
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT sm.*, c.email, c.first_name, c.last_name,
               c.job_title, c.job_level, c.department, c.lead_status,
               a.company_name, a.industry, a.company_size,
               a.salesforce_id, a.annual_revenue_tier, a.region,
               s.engagement_score, s.engagement_velocity,
               s.recency_days, s.content_depth, s.channel_diversity,
               s.device_preference, s.peak_engagement_daypart,
               s.last_campaign_id
        FROM segment_members sm
        JOIN contacts c ON sm.contact_id = c.contact_id
        JOIN accounts a ON sm.account_id = a.account_id
        LEFT JOIN account_signals s ON sm.account_id = s.account_id
    """, conn)
    conn.close()
    return df


if __name__ == "__main__":
    print("=" * 60)
    print("Segment Builder — Building 8 audience segments")
    print("=" * 60)
    summary = build_segments()
    print("\nSegment Summary:")
    print(summary.to_string(index=False))
