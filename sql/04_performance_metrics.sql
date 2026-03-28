-- ============================================================
-- Campaign Readiness & Performance Metrics
-- CDP Audience Segmentation Pipeline
-- ============================================================
-- Pre-activation scorecard queries that validate segments are
-- ready for SFMC deployment. Combines signal quality, audience
-- size, data freshness, and opt-in compliance.
-- ============================================================


-- ============================================================
-- QUERY 1: Segment Readiness Scorecard
-- ============================================================
-- Evaluates each segment on 5 dimensions before activation:
-- Size, Signal Quality, Recency, Opt-in Rate, Industry Diversity

WITH segment_stats AS (
    SELECT
        sm.segment_name,
        sm.segment_priority,
        COUNT(DISTINCT sm.account_id)                AS account_count,
        COUNT(DISTINCT sm.contact_id)                AS contact_count,
        AVG(s.engagement_score)                      AS avg_engagement_score,
        AVG(s.content_depth)                         AS avg_content_depth,
        AVG(s.recency_days)                          AS avg_recency_days,
        MIN(s.recency_days)                          AS min_recency_days,
        COUNT(DISTINCT a.industry)                   AS industry_diversity,
        COUNT(DISTINCT a.region)                     AS region_diversity,
        -- Opt-in rate for deliverability health
        ROUND(
            SUM(CASE WHEN c.email_opt_in = 1 AND c.email IS NOT NULL THEN 1 ELSE 0 END)
            * 100.0 / NULLIF(COUNT(*), 0),
            2
        )                                            AS opt_in_pct,
        COUNT(CASE WHEN c.email IS NULL THEN 1 END)  AS null_email_count
    FROM segment_members sm
    LEFT JOIN account_signals s ON sm.account_id = s.account_id
    JOIN accounts a ON sm.account_id = a.account_id
    JOIN contacts c ON sm.contact_id = c.contact_id
    GROUP BY sm.segment_name, sm.segment_priority
),

scored AS (
    SELECT
        *,
        -- Size score (0-25): penalize too small (<100) or too large (>25K)
        CASE
            WHEN contact_count < 100    THEN 0
            WHEN contact_count < 500    THEN 10
            WHEN contact_count < 5000   THEN 25
            WHEN contact_count < 25000  THEN 20
            ELSE 15
        END                                          AS size_score,
        -- Signal quality score (0-25): based on avg engagement score
        CASE
            WHEN avg_engagement_score >= 100 THEN 25
            WHEN avg_engagement_score >= 50  THEN 20
            WHEN avg_engagement_score >= 20  THEN 15
            WHEN avg_engagement_score >= 5   THEN 10
            ELSE 5
        END                                          AS signal_score,
        -- Recency score (0-25): fresher is better
        CASE
            WHEN avg_recency_days <= 7   THEN 25
            WHEN avg_recency_days <= 14  THEN 22
            WHEN avg_recency_days <= 30  THEN 18
            WHEN avg_recency_days <= 60  THEN 12
            ELSE 5
        END                                          AS recency_score,
        -- Opt-in score (0-25): compliance critical
        CASE
            WHEN opt_in_pct >= 95 THEN 25
            WHEN opt_in_pct >= 85 THEN 20
            WHEN opt_in_pct >= 75 THEN 15
            WHEN opt_in_pct >= 60 THEN 10
            ELSE 0
        END                                          AS optin_score
    FROM segment_stats
)

SELECT
    segment_name,
    segment_priority,
    account_count,
    contact_count,
    ROUND(avg_engagement_score, 2)                   AS avg_engagement_score,
    ROUND(avg_content_depth, 4)                      AS avg_content_depth,
    ROUND(avg_recency_days, 1)                       AS avg_recency_days,
    industry_diversity,
    region_diversity,
    ROUND(opt_in_pct, 2)                             AS opt_in_pct,
    null_email_count,
    size_score,
    signal_score,
    recency_score,
    optin_score,
    (size_score + signal_score + recency_score + optin_score) AS total_readiness_score,
    CASE
        WHEN (size_score + signal_score + recency_score + optin_score) >= 85 THEN 'Ready to Activate'
        WHEN (size_score + signal_score + recency_score + optin_score) >= 65 THEN 'Activate with Caution'
        WHEN (size_score + signal_score + recency_score + optin_score) >= 40 THEN 'Needs Improvement'
        ELSE 'Hold — Do Not Activate'
    END                                              AS activation_status
FROM scored
ORDER BY total_readiness_score DESC;


-- ============================================================
-- QUERY 2: Audience Size Projection by Segment x Industry
-- ============================================================
-- Breaks down each segment by industry to assess targeting
-- precision and identify over-representation of any vertical.

SELECT
    sm.segment_name,
    a.industry,
    COUNT(DISTINCT sm.account_id)                    AS accounts,
    COUNT(DISTINCT sm.contact_id)                    AS contacts,
    ROUND(AVG(s.engagement_score), 2)                AS avg_eng_score,
    -- % of this segment from this industry
    ROUND(
        COUNT(DISTINCT sm.account_id) * 100.0 /
        SUM(COUNT(DISTINCT sm.account_id)) OVER (PARTITION BY sm.segment_name),
        2
    )                                                AS pct_of_segment,
    -- Rank industry by account count within segment
    ROW_NUMBER() OVER (
        PARTITION BY sm.segment_name
        ORDER BY COUNT(DISTINCT sm.account_id) DESC
    )                                                AS industry_rank
FROM segment_members sm
JOIN accounts a ON sm.account_id = a.account_id
LEFT JOIN account_signals s ON sm.account_id = s.account_id
GROUP BY sm.segment_name, a.industry
ORDER BY sm.segment_name, accounts DESC;
