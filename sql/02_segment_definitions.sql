-- ============================================================
-- Audience Segment Definitions
-- CDP Audience Segmentation Pipeline
-- ============================================================
-- These queries define the 8 audience segments used for
-- marketing campaign targeting. Each segment is derived
-- from the account_signals materialized table plus the
-- raw CDP tables.
-- Reference date: 2026-03-28
-- ============================================================


-- ============================================================
-- SEGMENT 1: High-Intent Accounts
-- ============================================================
-- Business Use: Prioritize for immediate sales outreach.
--   These accounts are showing buying signals RIGHT NOW —
--   high engagement quality, recent activity, and content
--   depth (demo/trial/webinar) indicating purchase intent.
-- Logic: engagement_score > P80 AND content_depth > 0.30
--        AND recency_days < 14
-- ============================================================

WITH score_thresholds AS (
    SELECT
        PERCENTILE_CONT(0.80) WITHIN GROUP (ORDER BY engagement_score) AS p80_score
    FROM account_signals
),

high_intent AS (
    SELECT
        s.account_id,
        c.contact_id,
        'High-Intent Accounts'                       AS segment_name,
        1                                            AS segment_priority,
        date('2026-03-28')                           AS qualification_date,
        date('2026-03-28', '+30 days')               AS expiration_date,
        s.engagement_score,
        s.content_depth,
        s.recency_days,
        s.channel_diversity,
        s.multi_contact_engagement
    FROM account_signals s
    CROSS JOIN score_thresholds t
    JOIN contacts c ON s.account_id = c.account_id
    WHERE s.engagement_score > t.p80_score
      AND s.content_depth > 0.30
      AND s.recency_days < 14
      AND c.email_opt_in = 1
      AND c.email IS NOT NULL
)

SELECT * FROM high_intent
ORDER BY engagement_score DESC;


-- ============================================================
-- SEGMENT 2: Accelerating Accounts
-- ============================================================
-- Business Use: Nurture with mid-funnel content.
--   Accounts whose engagement velocity is increasing —
--   they're warming up but not yet at the demo/trial stage.
--   Strike while the iron is hot with thought leadership.
-- Logic: engagement_velocity > 1.5
--        AND frequency_30d > (frequency_90d/3) * 1.5
-- ============================================================

SELECT
    s.account_id,
    c.contact_id,
    'Accelerating Accounts'                          AS segment_name,
    2                                                AS segment_priority,
    date('2026-03-28')                               AS qualification_date,
    date('2026-03-28', '+30 days')                   AS expiration_date,
    s.engagement_score,
    s.engagement_velocity,
    s.frequency_30d,
    s.frequency_90d,
    ROUND(s.frequency_90d / 3.0, 2)                  AS baseline_monthly_freq
FROM account_signals s
JOIN contacts c ON s.account_id = c.account_id
WHERE s.engagement_velocity > 1.5
  AND s.frequency_30d > (s.frequency_90d / 3.0) * 1.5
  AND s.engagement_velocity IS NOT NULL
  AND c.email_opt_in = 1
  AND c.email IS NOT NULL
ORDER BY s.engagement_velocity DESC;


-- ============================================================
-- SEGMENT 3: Multi-Stakeholder Ready (ABM)
-- ============================================================
-- Business Use: Account-based marketing campaigns.
--   These accounts have buying committee formation signals:
--   multiple contacts engaging across multiple channels.
--   High-touch ABM with personalized account-specific content.
-- Logic: multi_contact_engagement >= 3 AND channel_diversity >= 3
-- ============================================================

SELECT
    s.account_id,
    c.contact_id,
    'Multi-Stakeholder Ready'                        AS segment_name,
    1                                                AS segment_priority,
    date('2026-03-28')                               AS qualification_date,
    date('2026-03-28', '+30 days')                   AS expiration_date,
    s.engagement_score,
    s.multi_contact_engagement,
    s.channel_diversity,
    s.content_depth,
    a.company_size,
    a.annual_revenue_tier
FROM account_signals s
JOIN accounts a ON s.account_id = a.account_id
JOIN contacts c ON s.account_id = c.account_id
WHERE s.multi_contact_engagement >= 3
  AND s.channel_diversity >= 3
  AND c.email_opt_in = 1
  AND c.email IS NOT NULL
ORDER BY s.multi_contact_engagement DESC, s.engagement_score DESC;


-- ============================================================
-- SEGMENT 4: Re-Engagement Targets
-- ============================================================
-- Business Use: Win-back campaigns for lapsed accounts.
--   Previously active accounts that have gone quiet but had
--   solid historical engagement. A targeted reactivation
--   campaign with relevant content can revive intent.
-- Logic: recency_days BETWEEN 30 AND 90
--        AND engagement_score > P50 (historical)
-- ============================================================

WITH historical_p50 AS (
    SELECT
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY engagement_score) AS p50_score
    FROM account_signals
    WHERE engagement_score > 0
)

SELECT
    s.account_id,
    c.contact_id,
    'Re-Engagement Targets'                          AS segment_name,
    3                                                AS segment_priority,
    date('2026-03-28')                               AS qualification_date,
    date('2026-03-28', '+30 days')                   AS expiration_date,
    s.engagement_score,
    s.recency_days,
    s.engagement_velocity,
    s.last_campaign_id,
    a.industry
FROM account_signals s
CROSS JOIN historical_p50 h
JOIN accounts a ON s.account_id = a.account_id
JOIN contacts c ON s.account_id = c.account_id
WHERE s.recency_days BETWEEN 30 AND 90
  AND s.engagement_score > h.p50_score
  AND c.email_opt_in = 1
  AND c.email IS NOT NULL
ORDER BY s.engagement_score DESC;


-- ============================================================
-- SEGMENT 5: New Prospect Nurture
-- ============================================================
-- Business Use: Top-of-funnel education for new accounts.
--   Recently created accounts showing early engagement signals.
--   Should receive foundational content — product overviews,
--   case studies, ROI calculators.
-- Logic: account_age_days < 90 AND engagement_score > P30
-- ============================================================

WITH p30_threshold AS (
    SELECT PERCENTILE_CONT(0.30) WITHIN GROUP (ORDER BY engagement_score) AS p30_score
    FROM account_signals WHERE engagement_score > 0
)

SELECT
    s.account_id,
    c.contact_id,
    'New Prospect Nurture'                           AS segment_name,
    4                                                AS segment_priority,
    date('2026-03-28')                               AS qualification_date,
    date('2026-03-28', '+30 days')                   AS expiration_date,
    s.engagement_score,
    s.account_age_days,
    s.frequency_30d,
    s.channel_diversity,
    a.industry,
    a.company_size
FROM account_signals s
CROSS JOIN p30_threshold p
JOIN accounts a ON s.account_id = a.account_id
JOIN contacts c ON s.account_id = c.account_id
WHERE s.account_age_days < 90
  AND s.engagement_score > p.p30_score
  AND c.email_opt_in = 1
  AND c.email IS NOT NULL
ORDER BY s.account_age_days ASC, s.engagement_score DESC;


-- ============================================================
-- SEGMENT 6: Enterprise Expansion
-- ============================================================
-- Business Use: Upsell and cross-sell to existing customers.
--   Enterprise accounts with active opportunities or won deals
--   that are still engaging — signals readiness for expansion.
-- Logic: company_size = 'Enterprise'
--        AND (has_open_opportunity OR has_won_opportunity)
--        AND engagement_velocity > 0
-- ============================================================

SELECT
    s.account_id,
    c.contact_id,
    'Enterprise Expansion'                           AS segment_name,
    2                                                AS segment_priority,
    date('2026-03-28')                               AS qualification_date,
    date('2026-03-28', '+30 days')                   AS expiration_date,
    s.engagement_score,
    s.engagement_velocity,
    s.has_open_opportunity,
    s.has_won_opportunity,
    s.days_since_opportunity,
    a.annual_revenue_tier,
    a.industry
FROM account_signals s
JOIN accounts a ON s.account_id = a.account_id
JOIN contacts c ON s.account_id = c.account_id
WHERE a.company_size = 'Enterprise'
  AND (s.has_open_opportunity = 1 OR s.has_won_opportunity = 1)
  AND (s.engagement_velocity > 0 OR s.engagement_velocity IS NULL)
  AND s.engagement_score > 0
  AND c.email_opt_in = 1
  AND c.email IS NOT NULL
ORDER BY s.engagement_score DESC;


-- ============================================================
-- SEGMENT 7: At-Risk Accounts
-- ============================================================
-- Business Use: Retention campaigns for churning accounts.
--   These accounts were previously engaged but disengagement
--   velocity is negative and significant. Proactive outreach
--   with value-reinforcement content (ROI studies, success
--   stories) may prevent churn.
-- Logic: recency_days > 60 AND engagement_velocity < -0.5
-- ============================================================

SELECT
    s.account_id,
    c.contact_id,
    'At-Risk Accounts'                               AS segment_name,
    1                                                AS segment_priority,
    date('2026-03-28')                               AS qualification_date,
    date('2026-03-28', '+30 days')                   AS expiration_date,
    s.engagement_score,
    s.recency_days,
    s.engagement_velocity,
    s.frequency_30d,
    s.frequency_90d,
    s.last_campaign_id,
    a.company_size,
    a.industry
FROM account_signals s
JOIN accounts a ON s.account_id = a.account_id
JOIN contacts c ON s.account_id = c.account_id
WHERE s.recency_days > 60
  AND s.engagement_velocity < -0.5
  AND s.engagement_velocity IS NOT NULL
  AND s.frequency_90d > 0
  AND c.email_opt_in = 1
  AND c.email IS NOT NULL
ORDER BY s.engagement_velocity ASC;


-- ============================================================
-- SEGMENT 8: Campaign Non-Responders
-- ============================================================
-- Business Use: Exclusion lists or channel switch candidates.
--   Accounts that have been exposed to multiple campaigns but
--   consistently fail to respond. Either exclude from further
--   campaigns (to protect deliverability / brand fatigue) or
--   switch to a completely different channel approach.
-- Logic: campaign_response_rate < 0.10
--        AND total_campaigns_exposed >= 3
-- ============================================================

SELECT
    s.account_id,
    c.contact_id,
    'Campaign Non-Responders'                        AS segment_name,
    5                                                AS segment_priority,
    date('2026-03-28')                               AS qualification_date,
    date('2026-03-28', '+30 days')                   AS expiration_date,
    s.campaign_response_rate,
    s.total_campaigns_exposed,
    s.campaigns_responded_90d,
    s.recency_days,
    s.channel_diversity,
    a.company_size,
    a.region
FROM account_signals s
JOIN accounts a ON s.account_id = a.account_id
JOIN contacts c ON s.account_id = c.account_id
WHERE s.campaign_response_rate < 0.10
  AND s.total_campaigns_exposed >= 3
  AND c.email_opt_in = 1
  AND c.email IS NOT NULL
ORDER BY s.total_campaigns_exposed DESC, s.campaign_response_rate ASC;
