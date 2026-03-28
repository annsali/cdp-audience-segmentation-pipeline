-- ============================================================
-- Segment Overlap Analysis
-- CDP Audience Segmentation Pipeline
-- ============================================================
-- Computes pairwise segment overlap using Jaccard similarity
-- to identify audience saturation and prioritization conflicts.
-- Reference date: 2026-03-28
-- ============================================================


-- ============================================================
-- QUERY 1: Pairwise Segment Overlap (Jaccard Similarity)
-- ============================================================
-- Jaccard(A,B) = |A ∩ B| / |A ∪ B|
-- Value of 0.0 = no overlap; 1.0 = identical audiences
-- Business Use: Identify segment conflicts and over-targeting.

WITH segment_accounts AS (
    -- Pull unique account-level segment membership
    SELECT DISTINCT account_id, segment_name
    FROM segment_members
),

segment_pairs AS (
    -- Generate all ordered pairs of segments
    SELECT
        a.segment_name                               AS segment_a,
        b.segment_name                               AS segment_b,
        a.account_id
    FROM segment_accounts a
    JOIN segment_accounts b
      ON a.account_id = b.account_id
     AND a.segment_name < b.segment_name  -- Avoid duplicates + self-joins
),

intersection AS (
    SELECT
        segment_a,
        segment_b,
        COUNT(DISTINCT account_id)                   AS accounts_in_both
    FROM segment_pairs
    GROUP BY segment_a, segment_b
),

segment_sizes AS (
    SELECT segment_name, COUNT(DISTINCT account_id) AS segment_size
    FROM segment_accounts
    GROUP BY segment_name
)

SELECT
    i.segment_a,
    i.segment_b,
    i.accounts_in_both,
    sa.segment_size                                  AS size_a,
    sb.segment_size                                  AS size_b,
    -- Jaccard similarity: intersection / union
    ROUND(
        i.accounts_in_both * 1.0 /
        (sa.segment_size + sb.segment_size - i.accounts_in_both),
        4
    )                                                AS jaccard_similarity,
    -- Overlap as % of smaller segment (saturation risk)
    ROUND(
        i.accounts_in_both * 100.0 /
        NULLIF(MIN(sa.segment_size, sb.segment_size), 0),
        2
    )                                                AS overlap_pct_of_smaller,
    CASE
        WHEN i.accounts_in_both * 1.0 /
             (sa.segment_size + sb.segment_size - i.accounts_in_both) > 0.50
        THEN 'High Overlap — Review'
        WHEN i.accounts_in_both * 1.0 /
             (sa.segment_size + sb.segment_size - i.accounts_in_both) > 0.25
        THEN 'Moderate Overlap'
        ELSE 'Low Overlap — Acceptable'
    END                                              AS overlap_status
FROM intersection i
JOIN segment_sizes sa ON i.segment_a = sa.segment_name
JOIN segment_sizes sb ON i.segment_b = sb.segment_name
ORDER BY jaccard_similarity DESC;


-- ============================================================
-- QUERY 2: Over-Saturated Accounts (3+ Segments)
-- ============================================================
-- Accounts appearing in 3 or more segments risk messaging
-- fatigue. Identify and recommend de-duplication strategy.

WITH account_segment_count AS (
    SELECT
        account_id,
        COUNT(DISTINCT segment_name)                 AS segment_count,
        GROUP_CONCAT(segment_name, ' | ')            AS segments_in
    FROM segment_members
    GROUP BY account_id
),

ranked AS (
    SELECT
        asc2.account_id,
        asc2.segment_count,
        asc2.segments_in,
        a.company_name,
        a.company_size,
        a.industry,
        s.engagement_score,
        s.recency_days,
        -- Rank by engagement score to determine primary segment assignment
        ROW_NUMBER() OVER (ORDER BY s.engagement_score DESC)  AS engagement_rank
    FROM account_segment_count asc2
    JOIN accounts a ON asc2.account_id = a.account_id
    LEFT JOIN account_signals s ON asc2.account_id = s.account_id
    WHERE asc2.segment_count >= 3
)

SELECT
    account_id,
    company_name,
    company_size,
    industry,
    segment_count,
    segments_in,
    ROUND(engagement_score, 2)                       AS engagement_score,
    ROUND(recency_days, 1)                           AS recency_days,
    engagement_rank,
    'Assign to highest-priority segment only'        AS recommendation
FROM ranked
ORDER BY segment_count DESC, engagement_score DESC;


-- ============================================================
-- QUERY 3: Segment Coverage Analysis
-- ============================================================
-- What % of total addressable accounts are covered by
-- at least one segment? What's the gap in coverage?

WITH total_accounts AS (
    SELECT COUNT(DISTINCT account_id) AS total
    FROM accounts
),

segmented_accounts AS (
    SELECT COUNT(DISTINCT account_id) AS segmented
    FROM segment_members
),

unsegmented AS (
    SELECT a.account_id, a.company_size, a.industry, a.region
    FROM accounts a
    LEFT JOIN segment_members sm ON a.account_id = sm.account_id
    WHERE sm.account_id IS NULL
)

SELECT
    t.total                                          AS total_accounts,
    s.segmented                                      AS accounts_in_segments,
    (t.total - s.segmented)                          AS accounts_not_segmented,
    ROUND(s.segmented * 100.0 / t.total, 2)          AS pct_coverage,
    ROUND((t.total - s.segmented) * 100.0 / t.total, 2) AS pct_gap
FROM total_accounts t, segmented_accounts s;
