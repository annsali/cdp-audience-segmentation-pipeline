"""
Signal Identification Engine
=============================
Computes account-level marketing signals from raw engagement data.
These signals simulate Salesforce Data Cloud "Calculated Insights" —
derived metrics that power audience segmentation logic.

Signals are computed via SQL executed against the SQLite CDP database,
then materialized as an `account_signals` table for downstream use.

Usage:
    python -m src.signal_engine
"""

import sqlite3
from pathlib import Path

import pandas as pd
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import DB_PATH, SIGNAL_WINDOW_90D, SIGNAL_WINDOW_30D, EVENT_SCORES


# ── SQL: Account-Level Signal Computation ────────────────────────────────────
SIGNAL_SQL = """
-- ============================================================
-- Account Signal Engine
-- Computes 14 behavioral signals per account for segmentation
-- Reference date: {ref_date}
-- Windows: 30-day and 90-day lookback from reference date
-- ============================================================

WITH

-- ── Base: events in last 90 days with scoring weights ────────────────────────
events_90d AS (
    SELECT
        e.account_id,
        e.contact_id,
        e.event_id,
        e.event_type,
        e.event_timestamp,
        e.channel,
        e.campaign_id,
        e.device_type,
        -- Weighted event scoring
        CASE e.event_type
            WHEN 'email_open'        THEN 1
            WHEN 'email_click'       THEN 3
            WHEN 'webinar_register'  THEN 3
            WHEN 'webinar_attend'    THEN 8
            WHEN 'content_download'  THEN 5
            WHEN 'page_view'         THEN 1
            WHEN 'demo_request'      THEN 15
            WHEN 'trial_signup'      THEN 20
            WHEN 'ad_click'          THEN 2
            WHEN 'form_submit'       THEN 5
            ELSE 0
        END AS event_score,
        -- High-value event flag (for content_depth signal)
        CASE WHEN e.event_type IN ('demo_request', 'trial_signup', 'webinar_attend')
             THEN 1 ELSE 0 END AS is_high_value,
        -- Daypart classification
        CASE
            WHEN CAST(strftime('%H', e.event_timestamp) AS INTEGER) BETWEEN 6  AND 11 THEN 'morning'
            WHEN CAST(strftime('%H', e.event_timestamp) AS INTEGER) BETWEEN 12 AND 17 THEN 'afternoon'
            ELSE 'evening'
        END AS daypart,
        julianday('{ref_date}') - julianday(e.event_timestamp) AS days_ago
    FROM engagement_events e
    WHERE e.event_timestamp >= date('{ref_date}', '-{window_90d} days')
      AND e.event_timestamp <= '{ref_date} 23:59:59'
),

-- ── Events in last 30 days ────────────────────────────────────────────────────
events_30d AS (
    SELECT account_id, contact_id, event_score, is_high_value
    FROM events_90d
    WHERE days_ago <= {window_30d}
),

-- ── Events in prior 30-day window (days 31–60) ────────────────────────────────
events_prior_30d AS (
    SELECT
        e.account_id,
        CASE e.event_type
            WHEN 'email_open'        THEN 1
            WHEN 'email_click'       THEN 3
            WHEN 'webinar_register'  THEN 3
            WHEN 'webinar_attend'    THEN 8
            WHEN 'content_download'  THEN 5
            WHEN 'page_view'         THEN 1
            WHEN 'demo_request'      THEN 15
            WHEN 'trial_signup'      THEN 20
            WHEN 'ad_click'          THEN 2
            WHEN 'form_submit'       THEN 5
            ELSE 0
        END AS event_score
    FROM engagement_events e
    WHERE e.event_timestamp >= date('{ref_date}', '-60 days')
      AND e.event_timestamp <  date('{ref_date}', '-{window_30d} days')
),

-- ── Aggregate 90-day signals ──────────────────────────────────────────────────
agg_90d AS (
    SELECT
        account_id,
        SUM(event_score)                           AS engagement_score_90d,
        COUNT(*)                                   AS frequency_90d,
        COUNT(DISTINCT contact_id)                 AS multi_contact_engagement,
        COUNT(DISTINCT channel)                    AS channel_diversity,
        SUM(is_high_value) * 1.0 / NULLIF(COUNT(*), 0) AS content_depth,
        MIN(days_ago)                              AS recency_days,
        COUNT(DISTINCT campaign_id)                AS campaigns_responded
    FROM events_90d
    GROUP BY account_id
),

-- ── Aggregate 30-day signals ──────────────────────────────────────────────────
agg_30d AS (
    SELECT
        account_id,
        SUM(event_score)  AS engagement_score_30d,
        COUNT(*)          AS frequency_30d
    FROM events_30d
    GROUP BY account_id
),

-- ── Prior 30-day aggregate (for velocity) ─────────────────────────────────────
agg_prior AS (
    SELECT
        account_id,
        SUM(event_score) AS engagement_score_prior_30d,
        COUNT(*)         AS frequency_prior_30d
    FROM events_prior_30d
    GROUP BY account_id
),

-- ── Peak daypart per account ──────────────────────────────────────────────────
daypart_ranked AS (
    SELECT
        account_id,
        daypart,
        COUNT(*) AS daypart_count,
        ROW_NUMBER() OVER (
            PARTITION BY account_id
            ORDER BY COUNT(*) DESC
        ) AS rn
    FROM events_90d
    GROUP BY account_id, daypart
),

peak_daypart AS (
    SELECT account_id, daypart AS peak_engagement_daypart
    FROM daypart_ranked
    WHERE rn = 1
),

-- ── Device preference per account ────────────────────────────────────────────
device_ranked AS (
    SELECT
        account_id,
        device_type,
        COUNT(*) AS device_count,
        ROW_NUMBER() OVER (
            PARTITION BY account_id
            ORDER BY COUNT(*) DESC
        ) AS rn
    FROM events_90d
    GROUP BY account_id, device_type
),

device_pref AS (
    SELECT account_id, device_type AS device_preference
    FROM device_ranked
    WHERE rn = 1
),

-- ── Last campaign per account ──────────────────────────────────────────────────
last_campaign AS (
    SELECT
        account_id,
        FIRST_VALUE(campaign_id) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        ) AS last_campaign_id
    FROM events_90d
    GROUP BY account_id  -- deduplicate; FIRST_VALUE is deterministic given ORDER BY
),

last_campaign_dedup AS (
    SELECT account_id, last_campaign_id
    FROM (
        SELECT account_id, last_campaign_id,
               ROW_NUMBER() OVER (PARTITION BY account_id ORDER BY account_id) AS rn
        FROM last_campaign
    )
    WHERE rn = 1
),

-- ── Campaigns exposed (all time) ──────────────────────────────────────────────
campaigns_exposed AS (
    SELECT
        account_id,
        COUNT(DISTINCT campaign_id) AS total_campaigns_exposed
    FROM engagement_events
    GROUP BY account_id
),

-- ── Latest opportunity per account ────────────────────────────────────────────
latest_opp AS (
    SELECT
        account_id,
        julianday('{ref_date}') - julianday(MAX(created_date)) AS days_since_opportunity,
        MAX(CASE WHEN stage IN ('Closed_Won') THEN 1 ELSE 0 END) AS has_won_opp,
        MAX(CASE WHEN stage NOT IN ('Closed_Won','Closed_Lost') THEN 1 ELSE 0 END) AS has_open_opp
    FROM opportunities
    GROUP BY account_id
),

-- ── Account metadata ──────────────────────────────────────────────────────────
acct_meta AS (
    SELECT
        account_id,
        company_size,
        industry,
        annual_revenue_tier,
        region,
        julianday('{ref_date}') - julianday(account_created_date) AS account_age_days
    FROM accounts
)

-- ── Final Signal Assembly ─────────────────────────────────────────────────────
SELECT
    am.account_id,
    am.company_size,
    am.industry,
    am.annual_revenue_tier,
    am.region,
    am.account_age_days,

    -- Engagement volume signals
    COALESCE(a90.engagement_score_90d, 0)      AS engagement_score,
    COALESCE(a30.engagement_score_30d, 0)      AS engagement_score_30d,
    COALESCE(apr.engagement_score_prior_30d, 0) AS engagement_score_prior_30d,
    COALESCE(a30.frequency_30d, 0)             AS frequency_30d,
    COALESCE(a90.frequency_90d, 0)             AS frequency_90d,

    -- Engagement velocity: ratio of current vs. prior 30-day score
    -- > 1.0 = accelerating, < 1.0 = decelerating, NULL = no prior data
    CASE
        WHEN COALESCE(apr.engagement_score_prior_30d, 0) = 0
         AND COALESCE(a30.engagement_score_30d, 0) > 0  THEN 2.0  -- new activation
        WHEN COALESCE(apr.engagement_score_prior_30d, 0) = 0 THEN NULL
        ELSE ROUND(
            COALESCE(a30.engagement_score_30d, 0) * 1.0
            / apr.engagement_score_prior_30d, 4
        )
    END AS engagement_velocity,

    -- Recency: days since last event (NULL if never engaged)
    ROUND(a90.recency_days, 1)                 AS recency_days,

    -- Depth: fraction of events that are high-value (demo, trial, webinar)
    ROUND(COALESCE(a90.content_depth, 0), 4)   AS content_depth,

    -- Breadth: distinct channels in 90d
    COALESCE(a90.channel_diversity, 0)         AS channel_diversity,

    -- Buying committee signal: distinct contacts engaging in 90d
    COALESCE(a90.multi_contact_engagement, 0)  AS multi_contact_engagement,

    -- Campaign responsiveness
    COALESCE(a90.campaigns_responded, 0)       AS campaigns_responded_90d,
    COALESCE(ce.total_campaigns_exposed, 0)    AS total_campaigns_exposed,
    CASE
        WHEN COALESCE(ce.total_campaigns_exposed, 0) = 0 THEN 0
        ELSE ROUND(
            COALESCE(a90.campaigns_responded, 0) * 1.0
            / ce.total_campaigns_exposed, 4
        )
    END AS campaign_response_rate,

    -- Behavioral preference signals
    COALESCE(pd.peak_engagement_daypart, 'unknown') AS peak_engagement_daypart,
    COALESCE(dp.device_preference, 'unknown')       AS device_preference,
    lc.last_campaign_id,

    -- Opportunity context
    lo.days_since_opportunity,
    COALESCE(lo.has_won_opp, 0)  AS has_won_opportunity,
    COALESCE(lo.has_open_opp, 0) AS has_open_opportunity

FROM acct_meta am
LEFT JOIN agg_90d   a90 ON am.account_id = a90.account_id
LEFT JOIN agg_30d   a30 ON am.account_id = a30.account_id
LEFT JOIN agg_prior apr ON am.account_id = apr.account_id
LEFT JOIN peak_daypart pd ON am.account_id = pd.account_id
LEFT JOIN device_pref  dp ON am.account_id = dp.account_id
LEFT JOIN last_campaign_dedup lc ON am.account_id = lc.account_id
LEFT JOIN campaigns_exposed   ce ON am.account_id = ce.account_id
LEFT JOIN latest_opp          lo ON am.account_id = lo.account_id
"""


def compute_signals(db_path: Path = DB_PATH,
                    ref_date: str = "2026-03-28",
                    materialize: bool = True) -> pd.DataFrame:
    """
    Compute all account-level signals via SQL and return as a DataFrame.

    Parameters
    ----------
    db_path     : Path to the SQLite CDP database
    ref_date    : Reference date for lookback windows (YYYY-MM-DD)
    materialize : If True, write results to `account_signals` table in DB
    """
    sql = SIGNAL_SQL.format(
        ref_date=ref_date,
        window_90d=SIGNAL_WINDOW_90D,
        window_30d=SIGNAL_WINDOW_30D,
    )

    print(f"  Computing account signals (ref_date={ref_date})...")
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query(sql, conn)

    if materialize:
        print(f"  Materializing {len(df):,} rows to account_signals table...")
        df.to_sql("account_signals", conn, if_exists="replace", index=False)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_signals_account
            ON account_signals(account_id)
        """)
        conn.commit()
        print("  account_signals table created.")

    conn.close()
    return df


def get_signal_percentiles(signals_df: pd.DataFrame) -> dict:
    """
    Compute percentile thresholds for key signals used in segment definitions.
    Returns dict of {signal_name: {p30, p50, p80, p90}} for numeric columns.
    """
    numeric_cols = [
        "engagement_score", "content_depth", "recency_days",
        "frequency_30d", "frequency_90d", "engagement_velocity",
        "channel_diversity", "multi_contact_engagement",
    ]
    percentiles = {}
    for col in numeric_cols:
        if col in signals_df.columns:
            vals = signals_df[col].dropna()
            percentiles[col] = {
                "p30": float(np.percentile(vals, 30)),
                "p50": float(np.percentile(vals, 50)),
                "p80": float(np.percentile(vals, 80)),
                "p90": float(np.percentile(vals, 90)),
            }
    return percentiles


if __name__ == "__main__":
    import json
    df = compute_signals(materialize=True)
    print(f"\nSignal DataFrame shape: {df.shape}")
    print("\nSample signals:")
    print(df[["account_id", "engagement_score", "engagement_velocity",
              "recency_days", "content_depth", "channel_diversity"]].head(10).to_string())
    pcts = get_signal_percentiles(df)
    print("\nSignal percentiles:")
    print(json.dumps(pcts, indent=2))
