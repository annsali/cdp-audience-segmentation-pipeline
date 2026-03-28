"""
Calculated Insights — SQL Execution Layer
==========================================
Executes expert-level SQL queries against the CDP SQLite database,
returning pandas DataFrames. Each insight corresponds to a standalone
SQL file and a business use case.

This module is the SQL showcase for the Meta DS V interview.
All queries use CTEs, window functions, and expert SQL patterns.

Usage:
    python -m src.calculated_insights
"""

import sqlite3
from pathlib import Path

import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import DB_PATH, SQL_DIR


REF_DATE = "2026-03-28"


def _load_sql(filename: str) -> str:
    """Load a SQL file from the sql/ directory."""
    path = SQL_DIR / filename
    if path.exists():
        return path.read_text()
    return ""


def _exec(sql: str, db_path: Path = DB_PATH) -> pd.DataFrame:
    """Execute a SQL string and return a DataFrame."""
    conn = sqlite3.connect(db_path)
    try:
        df = pd.read_sql_query(sql, conn)
    finally:
        conn.close()
    return df


# ── Insight 1: Account Engagement Score with MoM Velocity ─────────────────────

INSIGHT_1_SQL = """
-- Account Engagement Score with Weighted Events + MoM Velocity
-- Business: Scores accounts on quality-weighted recent engagement.
--           LAG() calculates month-over-month velocity.
-- Demonstrates: CTE chaining, window functions (ROW_NUMBER, LAG),
--               CASE scoring, date arithmetic, NULL handling.
-- Uses monthly_account_events materialized table for performance.

WITH weighted_events AS (
    -- monthly_account_events pre-computes event_score and is_high_value
    -- (standard CDP materialization pattern for large event tables)
    SELECT
        m.account_id,
        m.year_month,
        m.event_score,
        m.is_high_value
    FROM monthly_account_events m
    WHERE m.event_timestamp >= date('{ref_date}', '-12 months')
),

monthly_scores AS (
    SELECT
        account_id,
        year_month,
        SUM(event_score)                              AS monthly_score,
        COUNT(*)                                      AS event_count,
        ROUND(SUM(is_high_value) * 1.0 / COUNT(*), 4) AS content_depth_ratio
    FROM weighted_events
    GROUP BY account_id, year_month
),

with_velocity AS (
    SELECT
        account_id,
        year_month,
        monthly_score,
        event_count,
        content_depth_ratio,
        LAG(monthly_score, 1) OVER (
            PARTITION BY account_id ORDER BY year_month
        )                                             AS prev_month_score,
        CASE
            WHEN LAG(monthly_score, 1) OVER (
                     PARTITION BY account_id ORDER BY year_month
                 ) IS NULL
              OR LAG(monthly_score, 1) OVER (
                     PARTITION BY account_id ORDER BY year_month
                 ) = 0 THEN NULL
            ELSE ROUND(
                monthly_score * 1.0 /
                LAG(monthly_score, 1) OVER (
                    PARTITION BY account_id ORDER BY year_month
                ), 4
            )
        END                                           AS mom_velocity,
        ROW_NUMBER() OVER (
            PARTITION BY account_id ORDER BY year_month DESC
        )                                             AS recency_rank
    FROM monthly_scores
)

SELECT
    v.account_id,
    a.company_name,
    a.industry,
    a.company_size,
    v.year_month                                      AS latest_active_month,
    v.monthly_score                                   AS current_engagement_score,
    v.prev_month_score,
    v.mom_velocity,
    v.event_count                                     AS monthly_event_count,
    ROUND(v.content_depth_ratio, 4)                   AS content_depth,
    CASE
        WHEN v.mom_velocity > 1.5  THEN 'Accelerating'
        WHEN v.mom_velocity > 1.0  THEN 'Growing'
        WHEN v.mom_velocity > 0.5  THEN 'Stable'
        WHEN v.mom_velocity IS NULL THEN 'No Prior Data'
        ELSE 'Decelerating'
    END                                               AS engagement_trend
FROM with_velocity v
JOIN accounts a ON v.account_id = a.account_id
WHERE v.recency_rank = 1
ORDER BY v.monthly_score DESC
""".strip()


# ── Insight 2: Multi-Touch Engagement Funnel ──────────────────────────────────

INSIGHT_2_SQL = """
-- Multi-Touch Engagement Funnel with Conversion Rates
-- Business: Full journey from first touch to opportunity
--           with stage-to-stage conversion rates.
-- Demonstrates: Multiple CTEs, FIRST_VALUE, LAG for conversion math,
--               COUNT(DISTINCT), NTILE quartile sizing, NULL safety.

WITH contact_first_touch AS (
    SELECT
        e.contact_id,
        e.account_id,
        FIRST_VALUE(e.channel) OVER (
            PARTITION BY e.contact_id
            ORDER BY e.event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                             AS first_touch_channel,
        FIRST_VALUE(e.event_timestamp) OVER (
            PARTITION BY e.contact_id
            ORDER BY e.event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                             AS first_touch_date,
        ROW_NUMBER() OVER (
            PARTITION BY e.contact_id ORDER BY e.event_timestamp ASC
        )                                             AS rn
    FROM monthly_account_events e
),

first_touch_dedup AS (
    SELECT contact_id, account_id, first_touch_channel, first_touch_date
    FROM contact_first_touch WHERE rn = 1
),

funnel_with_status AS (
    SELECT
        c.contact_id,
        c.account_id,
        c.lead_status,
        c.job_level,
        ft.first_touch_channel,
        CASE c.lead_status
            WHEN 'New'         THEN 1
            WHEN 'MQL'         THEN 2
            WHEN 'SQL'         THEN 3
            WHEN 'SAL'         THEN 4
            WHEN 'Opportunity' THEN 5
            WHEN 'Customer'    THEN 6
            WHEN 'Churned'     THEN 7
        END                                           AS funnel_stage_num
    FROM contacts c
    JOIN first_touch_dedup ft ON c.contact_id = ft.contact_id
),

stage_agg AS (
    SELECT
        lead_status,
        funnel_stage_num,
        COUNT(DISTINCT contact_id)                    AS contacts_at_stage,
        COUNT(DISTINCT account_id)                    AS accounts_at_stage,
        COUNT(DISTINCT CASE WHEN job_level IN ('C-Suite','VP','Director')
                            THEN contact_id END)      AS senior_contacts
    FROM funnel_with_status
    GROUP BY lead_status, funnel_stage_num
)

SELECT
    lead_status,
    funnel_stage_num,
    contacts_at_stage,
    accounts_at_stage,
    senior_contacts,
    ROUND(senior_contacts * 100.0 / NULLIF(contacts_at_stage, 0), 2) AS senior_pct,
    LAG(contacts_at_stage) OVER (ORDER BY funnel_stage_num)           AS prev_stage_contacts,
    ROUND(
        contacts_at_stage * 100.0 /
        NULLIF(LAG(contacts_at_stage) OVER (ORDER BY funnel_stage_num), 0),
        2
    )                                                 AS stage_conversion_pct,
    NTILE(4) OVER (ORDER BY contacts_at_stage)        AS size_quartile
FROM stage_agg
ORDER BY funnel_stage_num
""".strip()


# ── Insight 3: RFD Engagement Tiering ────────────────────────────────────────

INSIGHT_3_SQL = """
-- Account Engagement Tiering via RFD (Recency-Frequency-Depth)
-- Business: Classify all accounts into Highly Engaged / Active /
--           Passive / Dormant tiers for differentiated treatment.
-- Demonstrates: Composite scoring with NTILE quartiles, CASE-based
--               tier assignment, nested CTE aggregation, NULL handling.

WITH signals_90d AS (
    -- Use pre-scored monthly_account_events for performance
    SELECT
        m.account_id,
        MIN(julianday('{ref_date}') - julianday(m.event_timestamp)) AS recency_days,
        COUNT(*)                                      AS event_frequency,
        SUM(m.event_score)                            AS engagement_score,
        ROUND(SUM(m.is_high_value) * 1.0 / COUNT(*), 4) AS content_depth,
        COUNT(DISTINCT m.channel)                     AS channel_diversity
    FROM monthly_account_events m
    WHERE m.event_timestamp >= date('{ref_date}', '-90 days')
    GROUP BY m.account_id
),

rfm_quartiles AS (
    SELECT
        account_id,
        recency_days,
        event_frequency,
        engagement_score,
        content_depth,
        channel_diversity,
        5 - NTILE(4) OVER (ORDER BY recency_days ASC)    AS recency_score,
        NTILE(4) OVER (ORDER BY event_frequency ASC)      AS frequency_score,
        NTILE(4) OVER (ORDER BY engagement_score ASC)     AS depth_score,
        NTILE(4) OVER (ORDER BY content_depth ASC)        AS content_score,
        NTILE(4) OVER (ORDER BY channel_diversity ASC)    AS diversity_score
    FROM signals_90d
),

composite AS (
    SELECT
        account_id, recency_days, event_frequency,
        engagement_score, content_depth, channel_diversity,
        ROUND(
            (recency_score   * 0.30) +
            (frequency_score * 0.25) +
            (depth_score     * 0.25) +
            (content_score   * 0.10) +
            (diversity_score * 0.10),
            4
        )                                             AS composite_rfm_score,
        NTILE(4) OVER (
            ORDER BY
                (recency_score * 0.30) + (frequency_score * 0.25) +
                (depth_score * 0.25)   + (content_score * 0.10)   +
                (diversity_score * 0.10) ASC
        )                                             AS overall_quartile
    FROM rfm_quartiles
)

SELECT
    c.account_id,
    a.company_name,
    a.industry,
    a.company_size,
    ROUND(c.recency_days, 1)                          AS recency_days,
    c.event_frequency,
    c.engagement_score,
    ROUND(c.content_depth, 4)                         AS content_depth,
    c.channel_diversity,
    ROUND(c.composite_rfm_score, 4)                   AS composite_rfm_score,
    c.overall_quartile,
    CASE c.overall_quartile
        WHEN 4 THEN 'Highly Engaged'
        WHEN 3 THEN 'Active'
        WHEN 2 THEN 'Passive'
        WHEN 1 THEN 'Dormant'
        ELSE        'No Engagement'
    END                                               AS engagement_tier
FROM composite c
JOIN accounts a ON c.account_id = a.account_id
ORDER BY c.composite_rfm_score DESC
""".strip()


# ── Insight 4: Campaign Attribution ──────────────────────────────────────────

INSIGHT_4_SQL = """
-- First-Touch and Last-Touch Campaign Attribution
-- Business: Maps first and last campaign per account to measure
--           time-to-pipeline and campaign influence on deals.
-- Demonstrates: FIRST_VALUE over ordered windows, ROW_NUMBER dedup,
--               date arithmetic for pipeline timing, LEFT JOIN pattern.

WITH touches AS (
    SELECT
        account_id,
        FIRST_VALUE(campaign_id) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                             AS first_touch_campaign,
        FIRST_VALUE(channel) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                             AS first_touch_channel,
        FIRST_VALUE(event_timestamp) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                             AS first_touch_date,
        FIRST_VALUE(campaign_id) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                             AS last_touch_campaign,
        FIRST_VALUE(channel) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                             AS last_touch_channel,
        FIRST_VALUE(event_timestamp) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                             AS last_touch_date,
        COUNT(*) OVER (PARTITION BY account_id)       AS total_touches,
        ROW_NUMBER() OVER (
            PARTITION BY account_id ORDER BY event_timestamp ASC
        )                                             AS rn
    FROM monthly_account_events
),

account_attribution AS (
    SELECT account_id, first_touch_campaign, first_touch_channel,
           first_touch_date, last_touch_campaign, last_touch_channel,
           last_touch_date, total_touches,
           ROUND(julianday(last_touch_date) - julianday(first_touch_date), 0)
               AS days_between_touches
    FROM touches WHERE rn = 1
),

first_opp AS (
    SELECT account_id, MIN(created_date) AS first_opp_date,
           COUNT(*) AS total_opps,
           MAX(CASE WHEN stage = 'Closed_Won' THEN amount ELSE 0 END) AS max_won
    FROM opportunities GROUP BY account_id
)

SELECT
    aa.account_id,
    a.company_name,
    a.industry,
    a.company_size,
    aa.first_touch_campaign,
    aa.first_touch_channel,
    aa.first_touch_date,
    aa.last_touch_campaign,
    aa.last_touch_channel,
    aa.last_touch_date,
    aa.days_between_touches,
    aa.total_touches,
    fo.first_opp_date,
    CASE WHEN fo.first_opp_date IS NOT NULL
         THEN ROUND(julianday(fo.first_opp_date) - julianday(aa.first_touch_date), 0)
         ELSE NULL END                                AS days_first_touch_to_pipeline,
    COALESCE(fo.total_opps, 0)                        AS total_opportunities,
    ROUND(COALESCE(fo.max_won, 0), 2)                 AS max_closed_won_amount
FROM account_attribution aa
JOIN accounts a ON aa.account_id = a.account_id
LEFT JOIN first_opp fo ON aa.account_id = fo.account_id
ORDER BY aa.total_touches DESC
""".strip()


# ── Insight 5: Buying Committee Analysis ──────────────────────────────────────

INSIGHT_5_SQL = """
-- Buying Committee Analysis (Multi-Stakeholder Engagement)
-- Business: Identifies accounts where multiple decision-makers
--           are actively engaging — ABM readiness signal.
-- Demonstrates: COUNT DISTINCT with CASE filtering, DENSE_RANK,
--               HAVING clause, multi-factor scoring, CASE classification.

WITH recent_active AS (
    SELECT DISTINCT
        e.contact_id,
        e.account_id,
        c.job_level,
        c.department,
        c.lead_status,
        CASE c.job_level
            WHEN 'C-Suite'  THEN 3
            WHEN 'VP'       THEN 2
            WHEN 'Director' THEN 2
            ELSE 1
        END                                           AS seniority_weight,
        COUNT(*) OVER (PARTITION BY e.contact_id) AS contact_events
    FROM monthly_account_events e
    JOIN contacts c ON e.contact_id = c.contact_id
    WHERE e.event_timestamp >= date('{ref_date}', '-90 days')
),

committee AS (
    SELECT
        account_id,
        COUNT(DISTINCT contact_id)                    AS engaged_contacts,
        COUNT(DISTINCT job_level)                     AS job_level_diversity,
        COUNT(DISTINCT department)                    AS dept_coverage,
        SUM(seniority_weight)                         AS total_seniority,
        COUNT(DISTINCT CASE WHEN job_level IN ('C-Suite','VP','Director')
                            THEN contact_id END)      AS senior_dms,
        COUNT(DISTINCT CASE WHEN job_level IN ('Manager','Individual Contributor')
                            THEN contact_id END)      AS champions,
        SUM(contact_events)                           AS total_events,
        CASE WHEN COUNT(DISTINCT department) >= 3 THEN 1 ELSE 0 END AS cross_dept
    FROM recent_active
    GROUP BY account_id
    HAVING COUNT(DISTINCT contact_id) >= 2
),

scored AS (
    SELECT *,
        (senior_dms * 3) + (champions * 1) +
        (dept_coverage * 2) + (cross_dept * 5)        AS committee_score,
        DENSE_RANK() OVER (
            ORDER BY (senior_dms*3)+(champions*1)+(dept_coverage*2)+(cross_dept*5) DESC
        )                                             AS committee_rank
    FROM committee
)

SELECT
    s.account_id,
    a.company_name,
    a.industry,
    a.company_size,
    s.engaged_contacts,
    s.senior_dms,
    s.champions,
    s.job_level_diversity,
    s.dept_coverage,
    s.cross_dept                                      AS cross_department_engaged,
    s.total_events                                    AS committee_total_events,
    s.committee_score,
    s.committee_rank,
    CASE
        WHEN s.senior_dms >= 2 AND s.cross_dept = 1
         AND s.committee_score >= 15               THEN 'ABM Ready — Full Committee'
        WHEN s.senior_dms >= 1 AND s.dept_coverage >= 2
                                                   THEN 'ABM Ready — Partial Committee'
        WHEN s.engaged_contacts >= 3               THEN 'Multi-Contact Engaged'
        ELSE                                            'Single Contact'
    END                                               AS buying_committee_status
FROM scored s
JOIN accounts a ON s.account_id = a.account_id
ORDER BY s.committee_score DESC
""".strip()


# ── Insight 6: Engagement Velocity & Trend ───────────────────────────────────

INSIGHT_6_SQL = """
-- Weekly Engagement Velocity and Trend Analysis
-- Business: Velocity is a leading intent signal. Accelerating
--           accounts need immediate sales attention; decelerating
--           accounts need retention campaigns.
-- Demonstrates: Weekly bucketing, LAG/LEAD on ordered partitions,
--               rolling AVG window, multi-threshold CASE classification.

WITH weekly AS (
    SELECT
        account_id,
        strftime('%Y-W%W', event_timestamp)           AS iso_week,
        SUM(event_score)                              AS weekly_score,
        COUNT(*)                                      AS weekly_events,
        COUNT(DISTINCT contact_id)                    AS active_contacts
    FROM monthly_account_events
    WHERE event_timestamp >= date('{ref_date}', '-84 days')   -- 12 weeks = 84 days
    GROUP BY account_id, iso_week
),

trended AS (
    SELECT
        account_id, iso_week, weekly_score, weekly_events, active_contacts,
        LAG(weekly_score, 1) OVER (PARTITION BY account_id ORDER BY iso_week)
            AS prev_week_score,
        LAG(weekly_score, 4) OVER (PARTITION BY account_id ORDER BY iso_week)
            AS score_4w_ago,
        LEAD(weekly_score, 1) OVER (PARTITION BY account_id ORDER BY iso_week)
            AS next_week_score,
        AVG(weekly_score) OVER (
            PARTITION BY account_id ORDER BY iso_week
            ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
        )                                             AS rolling_4w_avg,
        ROW_NUMBER() OVER (PARTITION BY account_id ORDER BY iso_week DESC)
            AS week_rank
    FROM weekly
),

velocity AS (
    SELECT *,
        CASE WHEN prev_week_score IS NULL OR prev_week_score = 0 THEN NULL
             ELSE ROUND(weekly_score * 1.0 / prev_week_score, 4)
        END                                           AS wow_velocity,
        CASE WHEN score_4w_ago IS NULL OR score_4w_ago = 0 THEN NULL
             ELSE ROUND(weekly_score * 1.0 / score_4w_ago, 4)
        END                                           AS monthly_velocity
    FROM trended
)

SELECT
    v.account_id,
    a.company_name,
    a.industry,
    v.iso_week,
    v.weekly_score,
    v.weekly_events,
    v.active_contacts,
    ROUND(v.rolling_4w_avg, 2)                        AS rolling_4w_avg,
    v.wow_velocity,
    v.monthly_velocity,
    COALESCE(v.weekly_score - v.prev_week_score, 0)   AS wow_delta,
    CASE
        WHEN v.wow_velocity >= 2.0                    THEN 'Surge'
        WHEN v.wow_velocity BETWEEN 1.25 AND 1.99     THEN 'Accelerating'
        WHEN v.wow_velocity BETWEEN 0.80 AND 1.24     THEN 'Stable'
        WHEN v.wow_velocity BETWEEN 0.50 AND 0.79     THEN 'Declining'
        WHEN v.wow_velocity < 0.50
         AND v.wow_velocity IS NOT NULL                THEN 'Sharp Decline'
        ELSE                                               'Insufficient Data'
    END                                               AS weekly_trend,
    CASE
        WHEN v.wow_velocity >= 1.5 AND v.weekly_score >= 50
             THEN 'Immediate Sales Follow-up'
        WHEN v.wow_velocity >= 1.25    THEN 'Accelerate Nurture'
        WHEN v.wow_velocity IS NULL    THEN 'Initiate Contact'
        WHEN v.wow_velocity < 0.50     THEN 'Retention Campaign'
        ELSE                                'Continue Nurture'
    END                                               AS recommended_action
FROM velocity v
JOIN accounts a ON v.account_id = a.account_id
WHERE v.week_rank = 1
ORDER BY v.wow_velocity DESC NULLS LAST
""".strip()


# ── Insight 7: Channel Mix Optimization ──────────────────────────────────────

INSIGHT_7_SQL = """
-- Channel Mix Optimization by Company Size Segment
-- Business: Identifies which channels drive high-value conversions
--           per segment for budget allocation decisions.
-- Demonstrates: PERCENT_RANK window, ROW_NUMBER for multi-factor ranking,
--               aggregation with CASE-based pivot, quadrant classification.

WITH ch_activity AS (
    SELECT
        e.account_id,
        a.company_size,
        e.channel,
        COUNT(*)                                      AS total_events,
        SUM(e.is_high_value)                          AS hv_events,
        COUNT(DISTINCT e.contact_id)                  AS unique_contacts
    FROM monthly_account_events e
    JOIN accounts a ON e.account_id = a.account_id
    WHERE e.event_timestamp >= date('{ref_date}', '-90 days')
    GROUP BY e.account_id, a.company_size, e.channel
),

ch_effectiveness AS (
    SELECT
        company_size,
        channel,
        SUM(total_events)                             AS segment_events,
        SUM(hv_events)                                AS segment_hv_events,
        COUNT(DISTINCT account_id)                    AS accounts_reached,
        ROUND(SUM(hv_events) * 1.0 / NULLIF(SUM(total_events), 0), 4)
            AS hv_rate,
        ROUND(SUM(total_events) * 1.0 / NULLIF(COUNT(DISTINCT account_id), 0), 2)
            AS avg_events_per_acct
    FROM ch_activity
    GROUP BY company_size, channel
),

ranked AS (
    SELECT *,
        ROUND(PERCENT_RANK() OVER (
            PARTITION BY company_size ORDER BY hv_rate ASC
        ) * 100, 1)                                   AS effectiveness_pct_rank,
        ROW_NUMBER() OVER (PARTITION BY company_size ORDER BY segment_events DESC)
            AS vol_rank,
        ROW_NUMBER() OVER (PARTITION BY company_size ORDER BY hv_rate DESC)
            AS eff_rank
    FROM ch_effectiveness
)

SELECT
    company_size,
    channel,
    segment_events,
    segment_hv_events,
    accounts_reached,
    ROUND(hv_rate * 100, 2)                           AS hv_conversion_pct,
    avg_events_per_acct,
    effectiveness_pct_rank,
    vol_rank,
    eff_rank,
    CASE
        WHEN vol_rank <= 3 AND eff_rank <= 3 THEN 'Invest — High Volume + High Efficiency'
        WHEN vol_rank <= 3 AND eff_rank > 3  THEN 'Optimize — High Volume, Low Efficiency'
        WHEN vol_rank > 3  AND eff_rank <= 3 THEN 'Scale — Low Volume, High Efficiency'
        ELSE                                      'Deprioritize'
    END                                               AS channel_strategy
FROM ranked
ORDER BY company_size, eff_rank
""".strip()


# ── Public API ────────────────────────────────────────────────────────────────

INSIGHTS: dict[str, str] = {
    "engagement_score_velocity":   INSIGHT_1_SQL,
    "engagement_funnel":           INSIGHT_2_SQL,
    "engagement_tiering":          INSIGHT_3_SQL,
    "campaign_attribution":        INSIGHT_4_SQL,
    "buying_committee":            INSIGHT_5_SQL,
    "engagement_velocity_weekly":  INSIGHT_6_SQL,
    "channel_mix_optimization":    INSIGHT_7_SQL,
}


def run_insight(name: str, db_path: Path = DB_PATH,
                ref_date: str = REF_DATE) -> pd.DataFrame:
    """Execute a named calculated insight and return a DataFrame."""
    sql = INSIGHTS[name].replace("{ref_date}", ref_date)
    print(f"  Running insight: {name}...")
    df = _exec(sql, db_path)
    print(f"    -> {len(df):,} rows")
    return df


def run_all(db_path: Path = DB_PATH,
            ref_date: str = REF_DATE) -> dict[str, pd.DataFrame]:
    """Run all calculated insights and return a dict of DataFrames."""
    results = {}
    for name in INSIGHTS:
        results[name] = run_insight(name, db_path=db_path, ref_date=ref_date)
    return results


if __name__ == "__main__":
    print("=" * 60)
    print("Calculated Insights — Running all 7 queries")
    print("=" * 60)
    results = run_all()
    print("\nSummary:")
    for name, df in results.items():
        print(f"  {name}: {len(df):,} rows × {len(df.columns)} cols")
    print("\nTop 5 accounts by engagement score:")
    df = results["engagement_score_velocity"]
    print(df[["account_id", "company_name", "industry", "current_engagement_score",
              "mom_velocity", "engagement_trend"]].head(5).to_string())
