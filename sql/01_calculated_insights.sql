-- ============================================================
-- Calculated Insights: Expert SQL Queries
-- CDP Audience Segmentation Pipeline
-- ============================================================
-- These queries simulate Salesforce Data Cloud "Calculated Insights" —
-- SQL-defined derived metrics that power audience segmentation.
-- Database: SQLite (cdp_data.db)
-- Reference date: 2026-03-28
-- ============================================================


-- ============================================================
-- QUERY 1: Account Engagement Score with Weighted Events
-- ============================================================
-- Business Context:
--   Score every account based on the quality (not just quantity)
--   of their recent interactions. High-value actions like demo
--   requests (15pts) and trial signups (20pts) outweigh passive
--   signals like email opens (1pt). A month-over-month velocity
--   calculated with LAG() identifies accounts whose engagement
--   is accelerating — prime targets for sales outreach.
--
-- Technical Approach:
--   CTE 1: weighted_events — applies CASE scoring per event type
--   CTE 2: monthly_scores  — aggregates per account per month
--   CTE 3: with_velocity   — computes MoM delta using LAG()
--   Final:  returns current month score + velocity trend
-- ============================================================

WITH weighted_events AS (
    -- Apply business-defined scoring weights to each event type
    SELECT
        e.account_id,
        e.event_timestamp,
        strftime('%Y-%m', e.event_timestamp)        AS year_month,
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
        END                                         AS event_score,
        CASE
            WHEN e.event_type IN ('demo_request','trial_signup','webinar_attend')
            THEN 1 ELSE 0
        END                                         AS is_high_value
    FROM engagement_events e
    WHERE e.event_timestamp >= date('2026-03-28', '-12 months')
),

monthly_scores AS (
    -- Aggregate weighted scores per account per month
    SELECT
        account_id,
        year_month,
        SUM(event_score)                             AS monthly_score,
        COUNT(*)                                     AS event_count,
        SUM(is_high_value)                           AS high_value_events,
        ROUND(SUM(is_high_value) * 1.0 / COUNT(*), 4) AS content_depth_ratio
    FROM weighted_events
    GROUP BY account_id, year_month
),

with_velocity AS (
    -- Calculate month-over-month velocity using LAG window function
    SELECT
        account_id,
        year_month,
        monthly_score,
        event_count,
        content_depth_ratio,
        LAG(monthly_score, 1) OVER (
            PARTITION BY account_id
            ORDER BY year_month
        )                                            AS prev_month_score,
        -- Velocity: ratio of current to prior month (NULL if no prior)
        CASE
            WHEN LAG(monthly_score, 1) OVER (
                     PARTITION BY account_id ORDER BY year_month
                 ) IS NULL THEN NULL
            WHEN LAG(monthly_score, 1) OVER (
                     PARTITION BY account_id ORDER BY year_month
                 ) = 0 THEN NULL
            ELSE ROUND(
                monthly_score * 1.0 /
                LAG(monthly_score, 1) OVER (
                    PARTITION BY account_id ORDER BY year_month
                ), 4
            )
        END                                          AS mom_velocity,
        -- Row number to select current (most recent) month
        ROW_NUMBER() OVER (
            PARTITION BY account_id
            ORDER BY year_month DESC
        )                                            AS recency_rank
    FROM monthly_scores
)

SELECT
    v.account_id,
    a.company_name,
    a.industry,
    a.company_size,
    v.year_month                                     AS latest_active_month,
    v.monthly_score                                  AS current_engagement_score,
    v.prev_month_score,
    v.mom_velocity,
    v.event_count                                    AS monthly_event_count,
    ROUND(v.content_depth_ratio, 4)                  AS content_depth,
    CASE
        WHEN v.mom_velocity > 1.5  THEN 'Accelerating'
        WHEN v.mom_velocity > 1.0  THEN 'Growing'
        WHEN v.mom_velocity > 0.5  THEN 'Stable'
        WHEN v.mom_velocity IS NULL THEN 'No Prior Data'
        ELSE 'Decelerating'
    END                                              AS engagement_trend
FROM with_velocity v
JOIN accounts a ON v.account_id = a.account_id
WHERE v.recency_rank = 1  -- Most recent month only
ORDER BY v.monthly_score DESC;


-- ============================================================
-- QUERY 2: Multi-Touch Engagement Funnel
-- ============================================================
-- Business Context:
--   Map the full journey from first engagement to opportunity,
--   showing how effectively each channel and event type
--   converts prospects through the funnel. Identifies which
--   touch patterns correlate with faster pipeline progression.
--
-- Technical Approach:
--   CTE 1: first_touch     — FIRST_VALUE() for attribution
--   CTE 2: funnel_stages   — COUNT(DISTINCT) per stage
--   CTE 3: stage_metrics   — NTILE() for quartile sizing
--   CTE 4: conversion_rates — stage-to-stage conversions
-- ============================================================

WITH contact_first_touch AS (
    -- Identify each contact's very first engagement (first-touch attribution)
    SELECT
        e.contact_id,
        e.account_id,
        FIRST_VALUE(e.event_type) OVER (
            PARTITION BY e.contact_id
            ORDER BY e.event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                            AS first_touch_event,
        FIRST_VALUE(e.channel) OVER (
            PARTITION BY e.contact_id
            ORDER BY e.event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                            AS first_touch_channel,
        FIRST_VALUE(e.event_timestamp) OVER (
            PARTITION BY e.contact_id
            ORDER BY e.event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                            AS first_touch_date,
        ROW_NUMBER() OVER (
            PARTITION BY e.contact_id
            ORDER BY e.event_timestamp ASC
        )                                            AS rn
    FROM engagement_events e
),

first_touch_dedup AS (
    SELECT contact_id, account_id, first_touch_event,
           first_touch_channel, first_touch_date
    FROM contact_first_touch
    WHERE rn = 1
),

funnel_with_status AS (
    -- Join contacts with their lead status and first-touch data
    SELECT
        c.contact_id,
        c.account_id,
        c.lead_status,
        c.job_level,
        ft.first_touch_event,
        ft.first_touch_channel,
        ft.first_touch_date,
        -- Map lead status to numeric funnel position
        CASE c.lead_status
            WHEN 'New'         THEN 1
            WHEN 'MQL'         THEN 2
            WHEN 'SQL'         THEN 3
            WHEN 'SAL'         THEN 4
            WHEN 'Opportunity' THEN 5
            WHEN 'Customer'    THEN 6
            WHEN 'Churned'     THEN 7
        END                                          AS funnel_stage_num
    FROM contacts c
    JOIN first_touch_dedup ft ON c.contact_id = ft.contact_id
),

stage_counts AS (
    -- Count distinct contacts at each funnel stage
    SELECT
        lead_status,
        funnel_stage_num,
        COUNT(DISTINCT contact_id)                   AS contacts_at_stage,
        COUNT(DISTINCT account_id)                   AS accounts_at_stage,
        COUNT(DISTINCT CASE WHEN job_level IN ('C-Suite','VP','Director')
                            THEN contact_id END)     AS senior_contacts,
        -- Most common first-touch channel at this stage
        first_touch_channel,
        COUNT(*) AS channel_count
    FROM funnel_with_status
    GROUP BY lead_status, funnel_stage_num, first_touch_channel
),

stage_agg AS (
    SELECT
        lead_status,
        funnel_stage_num,
        SUM(contacts_at_stage) AS contacts_at_stage,
        SUM(accounts_at_stage) AS accounts_at_stage,
        SUM(senior_contacts)   AS senior_contacts
    FROM stage_counts
    GROUP BY lead_status, funnel_stage_num
),

funnel_with_conversion AS (
    -- Calculate stage-to-stage conversion rates using LAG
    SELECT
        lead_status,
        funnel_stage_num,
        contacts_at_stage,
        accounts_at_stage,
        senior_contacts,
        LAG(contacts_at_stage, 1) OVER (ORDER BY funnel_stage_num) AS prev_stage_contacts,
        CASE
            WHEN LAG(contacts_at_stage, 1) OVER (ORDER BY funnel_stage_num) IS NULL THEN NULL
            WHEN LAG(contacts_at_stage, 1) OVER (ORDER BY funnel_stage_num) = 0    THEN NULL
            ELSE ROUND(
                contacts_at_stage * 100.0 /
                LAG(contacts_at_stage, 1) OVER (ORDER BY funnel_stage_num),
                2
            )
        END                                          AS stage_conversion_pct,
        NTILE(4) OVER (ORDER BY contacts_at_stage)   AS size_quartile
    FROM stage_agg
)

SELECT
    lead_status,
    funnel_stage_num,
    contacts_at_stage,
    accounts_at_stage,
    senior_contacts,
    ROUND(senior_contacts * 100.0 / NULLIF(contacts_at_stage, 0), 2) AS senior_contact_pct,
    prev_stage_contacts,
    stage_conversion_pct,
    size_quartile
FROM funnel_with_conversion
ORDER BY funnel_stage_num;


-- ============================================================
-- QUERY 3: Account Engagement Tiering (Clustering via SQL)
-- ============================================================
-- Business Context:
--   Classify all accounts into four engagement tiers
--   (Highly Engaged, Active, Passive, Dormant) based on a
--   composite score across recency, frequency, and depth.
--   This is the RFM (Recency-Frequency-Monetary) framework
--   adapted for B2B engagement marketing.
--
-- Technical Approach:
--   CTE 1: signals      — raw signal aggregation per account
--   CTE 2: percentiles  — NTILE(4) per signal dimension
--   CTE 3: rfm_score    — composite RFD (Recency-Freq-Depth) score
--   Final:  tier assignment via CASE with business thresholds
-- ============================================================

WITH account_signals_raw AS (
    -- Compute RFD signals per account over last 90 days
    SELECT
        e.account_id,
        -- Recency: days since last event (lower = better)
        MIN(julianday('2026-03-28') - julianday(e.event_timestamp)) AS recency_days,
        -- Frequency: total event count
        COUNT(*)                                     AS event_frequency,
        -- Depth: weighted score (proxy for Monetary in B2B)
        SUM(CASE e.event_type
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
            END)                                     AS engagement_score,
        -- Content depth: high-value event ratio
        ROUND(
            SUM(CASE WHEN e.event_type IN ('demo_request','trial_signup','webinar_attend')
                     THEN 1.0 ELSE 0 END) / COUNT(*),
            4
        )                                            AS content_depth,
        COUNT(DISTINCT e.channel)                    AS channel_diversity
    FROM engagement_events e
    WHERE e.event_timestamp >= date('2026-03-28', '-90 days')
    GROUP BY e.account_id
),

-- Score each dimension into quartiles (1=lowest, 4=highest engagement)
rfm_quartiles AS (
    SELECT
        account_id,
        recency_days,
        event_frequency,
        engagement_score,
        content_depth,
        channel_diversity,
        -- Recency score: INVERTED — lower recency_days = better
        5 - NTILE(4) OVER (ORDER BY recency_days ASC)   AS recency_score,
        NTILE(4) OVER (ORDER BY event_frequency ASC)     AS frequency_score,
        NTILE(4) OVER (ORDER BY engagement_score ASC)    AS depth_score,
        NTILE(4) OVER (ORDER BY content_depth ASC)       AS content_score,
        NTILE(4) OVER (ORDER BY channel_diversity ASC)   AS diversity_score
    FROM account_signals_raw
),

composite_scores AS (
    -- Weighted composite: recency 30%, frequency 25%, depth 25%, content 10%, diversity 10%
    SELECT
        account_id,
        recency_days,
        event_frequency,
        engagement_score,
        content_depth,
        channel_diversity,
        recency_score,
        frequency_score,
        depth_score,
        ROUND(
            (recency_score   * 0.30) +
            (frequency_score * 0.25) +
            (depth_score     * 0.25) +
            (content_score   * 0.10) +
            (diversity_score * 0.10),
            4
        )                                            AS composite_rfm_score,
        NTILE(4) OVER (
            ORDER BY
                (recency_score * 0.30) +
                (frequency_score * 0.25) +
                (depth_score * 0.25) +
                (content_score * 0.10) +
                (diversity_score * 0.10)
            ASC
        )                                            AS overall_quartile
    FROM rfm_quartiles
)

SELECT
    cs.account_id,
    a.company_name,
    a.industry,
    a.company_size,
    ROUND(cs.recency_days, 1)                        AS recency_days,
    cs.event_frequency,
    cs.engagement_score,
    ROUND(cs.content_depth, 4)                       AS content_depth,
    cs.channel_diversity,
    ROUND(cs.composite_rfm_score, 4)                 AS composite_rfm_score,
    cs.overall_quartile,
    -- Business tier label
    CASE cs.overall_quartile
        WHEN 4 THEN 'Highly Engaged'
        WHEN 3 THEN 'Active'
        WHEN 2 THEN 'Passive'
        WHEN 1 THEN 'Dormant'
        ELSE        'No Engagement'
    END                                              AS engagement_tier
FROM composite_scores cs
JOIN accounts a ON cs.account_id = a.account_id
ORDER BY cs.composite_rfm_score DESC;


-- ============================================================
-- QUERY 4: Campaign Attribution by Account
-- ============================================================
-- Business Context:
--   Map first-touch and last-touch campaign for every account
--   to measure time-to-conversion and identify which campaigns
--   initiate vs. close pipeline. Supports budget allocation
--   decisions across the marketing mix.
--
-- Technical Approach:
--   CTE 1: all_touches   — FIRST_VALUE + LAST_VALUE per account
--   CTE 2: opp_context   — earliest opportunity per account
--   CTE 3: attribution   — join touches to opportunity timing
--   Final:  days-to-pipeline and campaign influence metrics
-- ============================================================

WITH account_event_window AS (
    SELECT
        account_id,
        campaign_id,
        campaign_name,
        channel,
        event_timestamp,
        event_type,
        -- First-touch: earliest campaign the account ever engaged with
        FIRST_VALUE(campaign_id) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                            AS first_touch_campaign_id,
        FIRST_VALUE(channel) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                            AS first_touch_channel,
        FIRST_VALUE(event_timestamp) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                            AS first_touch_date,
        -- Last-touch: most recent campaign before reference date
        FIRST_VALUE(campaign_id) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                            AS last_touch_campaign_id,
        FIRST_VALUE(channel) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                            AS last_touch_channel,
        FIRST_VALUE(event_timestamp) OVER (
            PARTITION BY account_id
            ORDER BY event_timestamp DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        )                                            AS last_touch_date,
        ROW_NUMBER() OVER (
            PARTITION BY account_id ORDER BY event_timestamp ASC
        )                                            AS rn
    FROM engagement_events
),

account_attribution AS (
    -- Deduplicate to one row per account
    SELECT
        account_id,
        first_touch_campaign_id,
        first_touch_channel,
        first_touch_date,
        last_touch_campaign_id,
        last_touch_channel,
        last_touch_date,
        ROUND(julianday(last_touch_date) - julianday(first_touch_date), 0)
            AS days_between_touches,
        COUNT(*) OVER (PARTITION BY account_id)      AS total_touches
    FROM account_event_window
    WHERE rn = 1
),

first_opportunity AS (
    -- First opportunity created per account
    SELECT
        account_id,
        MIN(created_date)                            AS first_opp_date,
        MAX(CASE WHEN stage = 'Closed_Won' THEN amount ELSE 0 END) AS max_won_amount,
        COUNT(*)                                     AS total_opportunities
    FROM opportunities
    GROUP BY account_id
)

SELECT
    aa.account_id,
    a.company_name,
    a.industry,
    a.company_size,
    aa.first_touch_campaign_id,
    aa.first_touch_channel,
    aa.first_touch_date,
    aa.last_touch_campaign_id,
    aa.last_touch_channel,
    aa.last_touch_date,
    aa.days_between_touches,
    aa.total_touches,
    fo.first_opp_date,
    -- Days from first touch to first opportunity (time-to-pipeline)
    CASE
        WHEN fo.first_opp_date IS NOT NULL
        THEN ROUND(julianday(fo.first_opp_date) - julianday(aa.first_touch_date), 0)
        ELSE NULL
    END                                              AS days_first_touch_to_pipeline,
    COALESCE(fo.total_opportunities, 0)              AS total_opportunities,
    ROUND(COALESCE(fo.max_won_amount, 0), 2)         AS max_closed_won_amount,
    CASE
        WHEN fo.first_opp_date IS NOT NULL THEN 'Has Opportunity'
        ELSE 'No Opportunity'
    END                                              AS pipeline_status
FROM account_attribution aa
JOIN accounts a ON aa.account_id = a.account_id
LEFT JOIN first_opportunity fo ON aa.account_id = fo.account_id
ORDER BY aa.total_touches DESC;


-- ============================================================
-- QUERY 5: Buying Committee Analysis
-- ============================================================
-- Business Context:
--   B2B deals require multi-stakeholder buy-in. Accounts where
--   multiple decision-makers (VP+, Director+) are actively
--   engaging signal advanced buying committee formation —
--   a leading indicator for deal progression. This query
--   identifies accounts with the strongest committee signals.
--
-- Technical Approach:
--   CTE 1: recent_engagers  — contacts active in last 90 days
--   CTE 2: committee_signals — aggregate seniority + dept coverage
--   CTE 3: ranked           — DENSE_RANK by committee strength
--   Final:  buying committee score with business classification
-- ============================================================

WITH recent_contact_activity AS (
    -- Contacts with recent engagement (last 90 days)
    SELECT DISTINCT
        e.contact_id,
        e.account_id,
        c.job_level,
        c.department,
        c.lead_status,
        -- Classify seniority tier
        CASE c.job_level
            WHEN 'C-Suite'  THEN 3
            WHEN 'VP'       THEN 2
            WHEN 'Director' THEN 2
            WHEN 'Manager'  THEN 1
            ELSE                 0
        END                                          AS seniority_weight,
        COUNT(e.event_id) OVER (
            PARTITION BY e.contact_id
        )                                            AS contact_event_count
    FROM engagement_events e
    JOIN contacts c ON e.contact_id = c.contact_id
    WHERE e.event_timestamp >= date('2026-03-28', '-90 days')
),

account_committee AS (
    -- Aggregate buying committee signals per account
    SELECT
        account_id,
        COUNT(DISTINCT contact_id)                   AS engaged_contacts,
        COUNT(DISTINCT job_level)                    AS job_level_diversity,
        COUNT(DISTINCT department)                   AS department_coverage,
        SUM(seniority_weight)                        AS total_seniority_weight,
        MAX(seniority_weight)                        AS max_seniority_level,
        -- Count of senior decision-makers (Director and above)
        COUNT(DISTINCT CASE
            WHEN job_level IN ('C-Suite', 'VP', 'Director')
            THEN contact_id END)                     AS senior_decision_makers,
        -- Count of champions (Manager/IC — ground-level advocates)
        COUNT(DISTINCT CASE
            WHEN job_level IN ('Manager', 'Individual Contributor')
            THEN contact_id END)                     AS champion_contacts,
        SUM(contact_event_count)                     AS total_committee_events,
        -- Multi-department signal (true buying committee spans departments)
        CASE WHEN COUNT(DISTINCT department) >= 3 THEN 1 ELSE 0 END
            AS cross_department_flag
    FROM recent_contact_activity
    GROUP BY account_id
    HAVING COUNT(DISTINCT contact_id) >= 2  -- At least 2 engaged contacts
),

committee_scored AS (
    -- Composite buying committee strength score
    SELECT
        account_id,
        engaged_contacts,
        job_level_diversity,
        department_coverage,
        total_seniority_weight,
        senior_decision_makers,
        champion_contacts,
        total_committee_events,
        cross_department_flag,
        -- Committee strength: weighted formula
        (senior_decision_makers * 3) +
        (champion_contacts * 1) +
        (department_coverage * 2) +
        (cross_department_flag * 5)                  AS committee_strength_score,
        DENSE_RANK() OVER (
            ORDER BY
                (senior_decision_makers * 3) +
                (champion_contacts * 1) +
                (department_coverage * 2) +
                (cross_department_flag * 5) DESC
        )                                            AS committee_strength_rank
    FROM account_committee
)

SELECT
    cs.account_id,
    a.company_name,
    a.industry,
    a.company_size,
    cs.engaged_contacts,
    cs.senior_decision_makers,
    cs.champion_contacts,
    cs.job_level_diversity,
    cs.department_coverage,
    cs.cross_department_flag,
    cs.total_committee_events,
    cs.committee_strength_score,
    cs.committee_strength_rank,
    -- ABM readiness classification
    CASE
        WHEN cs.senior_decision_makers >= 2
         AND cs.cross_department_flag = 1
         AND cs.committee_strength_score >= 15 THEN 'ABM Ready - Full Committee'
        WHEN cs.senior_decision_makers >= 1
         AND cs.department_coverage >= 2        THEN 'ABM Ready - Partial Committee'
        WHEN cs.engaged_contacts >= 3           THEN 'Multi-Contact Engaged'
        ELSE                                         'Single Contact'
    END                                              AS buying_committee_status
FROM committee_scored cs
JOIN accounts a ON cs.account_id = a.account_id
ORDER BY cs.committee_strength_score DESC;


-- ============================================================
-- QUERY 6: Engagement Velocity and Trend Analysis
-- ============================================================
-- Business Context:
--   Velocity (rate of change in engagement) is a leading
--   indicator of intent. Accounts with accelerating engagement
--   should receive immediate sales attention. Decelerating
--   accounts may be at-risk and need retention campaigns.
--   Weekly granularity captures short-term momentum shifts.
--
-- Technical Approach:
--   CTE 1: weekly_scores  — aggregate per account per ISO week
--   CTE 2: with_lag       — LAG/LEAD for WoW and MoM comparison
--   CTE 3: velocity_flags — threshold-based trend classification
--   Final:  latest week with full trend context
-- ============================================================

WITH weekly_engagement AS (
    -- Weekly engagement score per account
    SELECT
        account_id,
        -- ISO week identifier for consistent weekly bucketing
        strftime('%Y-W%W', event_timestamp)          AS iso_week,
        strftime('%Y-%m', event_timestamp)            AS year_month,
        SUM(CASE event_type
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
            END)                                     AS weekly_score,
        COUNT(*)                                     AS weekly_events,
        COUNT(DISTINCT contact_id)                   AS weekly_active_contacts
    FROM engagement_events
    WHERE event_timestamp >= date('2026-03-28', '-84 days')  -- 12 weeks = 84 days
    GROUP BY account_id, iso_week
),

weekly_with_trends AS (
    -- Apply window functions for WoW and rolling comparisons
    SELECT
        account_id,
        iso_week,
        year_month,
        weekly_score,
        weekly_events,
        weekly_active_contacts,
        -- Week-over-week: previous week
        LAG(weekly_score, 1) OVER (
            PARTITION BY account_id ORDER BY iso_week
        )                                            AS prev_week_score,
        -- 2-weeks ago (for short-term trend smoothing)
        LAG(weekly_score, 2) OVER (
            PARTITION BY account_id ORDER BY iso_week
        )                                            AS score_2w_ago,
        -- 4-weeks ago (for monthly comparison)
        LAG(weekly_score, 4) OVER (
            PARTITION BY account_id ORDER BY iso_week
        )                                            AS score_4w_ago,
        -- Next week forecast peek (LEAD for lookahead context)
        LEAD(weekly_score, 1) OVER (
            PARTITION BY account_id ORDER BY iso_week
        )                                            AS next_week_score,
        ROW_NUMBER() OVER (
            PARTITION BY account_id ORDER BY iso_week DESC
        )                                            AS week_recency_rank
    FROM weekly_engagement
),

velocity_calculated AS (
    SELECT
        account_id,
        iso_week,
        weekly_score,
        weekly_events,
        weekly_active_contacts,
        prev_week_score,
        score_4w_ago,
        next_week_score,
        week_recency_rank,
        -- WoW velocity ratio
        CASE
            WHEN prev_week_score IS NULL OR prev_week_score = 0 THEN NULL
            ELSE ROUND(weekly_score * 1.0 / prev_week_score, 4)
        END                                          AS wow_velocity,
        -- Monthly velocity (current week vs 4 weeks ago)
        CASE
            WHEN score_4w_ago IS NULL OR score_4w_ago = 0 THEN NULL
            ELSE ROUND(weekly_score * 1.0 / score_4w_ago, 4)
        END                                          AS monthly_velocity,
        -- Absolute WoW change
        COALESCE(weekly_score - prev_week_score, 0)  AS wow_score_delta,
        -- Rolling 4-week average for trend smoothing
        AVG(weekly_score) OVER (
            PARTITION BY account_id
            ORDER BY iso_week
            ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
        )                                            AS rolling_4w_avg
    FROM weekly_with_trends
)

SELECT
    vc.account_id,
    a.company_name,
    a.industry,
    vc.iso_week                                      AS latest_week,
    vc.weekly_score,
    vc.weekly_events,
    vc.weekly_active_contacts,
    ROUND(vc.rolling_4w_avg, 2)                      AS rolling_4w_avg_score,
    vc.wow_velocity,
    vc.monthly_velocity,
    vc.wow_score_delta,
    -- Trend classification based on velocity thresholds
    CASE
        WHEN vc.wow_velocity >= 2.0                    THEN 'Surge'
        WHEN vc.wow_velocity BETWEEN 1.25 AND 1.99    THEN 'Accelerating'
        WHEN vc.wow_velocity BETWEEN 0.80 AND 1.24    THEN 'Stable'
        WHEN vc.wow_velocity BETWEEN 0.50 AND 0.79    THEN 'Declining'
        WHEN vc.wow_velocity < 0.50 AND vc.wow_velocity IS NOT NULL
                                                       THEN 'Sharp Decline'
        ELSE                                               'Insufficient Data'
    END                                              AS weekly_trend,
    -- Action recommendation
    CASE
        WHEN vc.wow_velocity >= 1.5 AND vc.weekly_score >= 50 THEN 'Immediate Sales Follow-up'
        WHEN vc.wow_velocity >= 1.25                          THEN 'Accelerate Nurture'
        WHEN vc.wow_velocity IS NULL                          THEN 'Initiate Contact'
        WHEN vc.wow_velocity < 0.50                           THEN 'Retention Campaign'
        ELSE                                                       'Continue Nurture'
    END                                              AS recommended_action
FROM velocity_calculated vc
JOIN accounts a ON vc.account_id = a.account_id
WHERE vc.week_recency_rank = 1  -- Most recent week per account
ORDER BY vc.wow_velocity DESC NULLS LAST;


-- ============================================================
-- QUERY 7: Channel Mix Optimization by Segment
-- ============================================================
-- Business Context:
--   Different audience segments respond differently to channel
--   mix. Enterprise accounts convert better via email and
--   direct outreach; SMBs via paid social and organic search.
--   This query builds a channel effectiveness profile per
--   company size segment to guide budget optimization.
--
-- Technical Approach:
--   CTE 1: channel_events    — event counts per account+channel
--   CTE 2: high_value_by_ch  — high-value events per channel
--   CTE 3: pivoted           — CASE-based pivot for channel mix
--   CTE 4: effectiveness     — PERCENT_RANK for ROI proxy ranking
--   Final:  channel mix matrix with relative effectiveness scores
-- ============================================================

WITH account_channel_activity AS (
    -- Aggregate events and high-value actions per account+channel
    SELECT
        e.account_id,
        a.company_size,
        a.industry,
        e.channel,
        COUNT(*)                                     AS total_events,
        SUM(CASE WHEN e.event_type IN ('demo_request','trial_signup','webinar_attend')
                 THEN 1 ELSE 0 END)                  AS high_value_events,
        COUNT(DISTINCT e.contact_id)                 AS unique_contacts,
        COUNT(DISTINCT e.campaign_id)                AS unique_campaigns
    FROM engagement_events e
    JOIN accounts a ON e.account_id = a.account_id
    WHERE e.event_timestamp >= date('2026-03-28', '-90 days')
    GROUP BY e.account_id, a.company_size, a.industry, e.channel
),

channel_effectiveness AS (
    -- Channel-level effectiveness: high-value event rate per channel
    SELECT
        company_size,
        channel,
        SUM(total_events)                            AS segment_channel_events,
        SUM(high_value_events)                       AS segment_high_value_events,
        COUNT(DISTINCT account_id)                   AS accounts_via_channel,
        SUM(unique_contacts)                         AS total_contacts_reached,
        -- High-value conversion rate per channel within segment
        ROUND(
            SUM(high_value_events) * 1.0 /
            NULLIF(SUM(total_events), 0),
            4
        )                                            AS hv_conversion_rate,
        -- Average events per account using this channel
        ROUND(
            SUM(total_events) * 1.0 /
            NULLIF(COUNT(DISTINCT account_id), 0),
            2
        )                                            AS avg_events_per_account
    FROM account_channel_activity
    GROUP BY company_size, channel
),

channel_ranked AS (
    -- Rank channels by effectiveness within each company_size segment
    SELECT
        company_size,
        channel,
        segment_channel_events,
        segment_high_value_events,
        accounts_via_channel,
        hv_conversion_rate,
        avg_events_per_account,
        -- Relative effectiveness percentile rank within segment
        ROUND(PERCENT_RANK() OVER (
            PARTITION BY company_size
            ORDER BY hv_conversion_rate ASC
        ) * 100, 1)                                  AS effectiveness_percentile,
        -- Volume rank (by total events in segment)
        ROW_NUMBER() OVER (
            PARTITION BY company_size
            ORDER BY segment_channel_events DESC
        )                                            AS volume_rank,
        -- Efficiency rank (by hv rate)
        ROW_NUMBER() OVER (
            PARTITION BY company_size
            ORDER BY hv_conversion_rate DESC
        )                                            AS efficiency_rank
    FROM channel_effectiveness
)

SELECT
    company_size,
    channel,
    segment_channel_events,
    segment_high_value_events,
    accounts_via_channel,
    ROUND(hv_conversion_rate * 100, 2)               AS hv_conversion_rate_pct,
    avg_events_per_account,
    effectiveness_percentile,
    volume_rank,
    efficiency_rank,
    -- Strategic recommendation based on volume/efficiency quadrant
    CASE
        WHEN volume_rank <= 3 AND efficiency_rank <= 3  THEN 'Invest — High Volume + High Efficiency'
        WHEN volume_rank <= 3 AND efficiency_rank > 3   THEN 'Optimize — High Volume, Low Efficiency'
        WHEN volume_rank > 3  AND efficiency_rank <= 3  THEN 'Scale — Low Volume, High Efficiency'
        ELSE                                                 'Deprioritize'
    END                                              AS channel_strategy
FROM channel_ranked
ORDER BY company_size, efficiency_rank;
