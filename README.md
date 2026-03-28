# CDP Audience Segmentation Pipeline

> End-to-end audience segmentation engine simulating Salesforce Data Cloud workflows —
> signal identification, expert SQL Calculated Insights, audience segment activation,
> and automated data quality validation at scale.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white)
![SQL](https://img.shields.io/badge/SQL-SQLite-green?logo=sqlite&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-49%20passing-brightgreen)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## Overview

Modern marketing teams generate enormous volumes of behavioral and transactional signals across email,
web, paid social, and events. Translating those raw signals into targeted, measurable audience segments
is the core challenge of Customer Data Platform (CDP) operations.

This project builds a **production-grade CDP segmentation pipeline** on synthetic B2B marketing data,
modeled on the Salesforce Data Cloud architecture used by enterprise marketing organizations:

1. **Signal Identification** — compute 14 behavioral signals per account (engagement score, velocity,
   buying committee strength, channel diversity) using SQL-based Calculated Insights
2. **Segment Creation** — apply business-logic segment definitions across 8 audience cohorts
3. **Data Quality Validation** — automated pre-activation DQ checks with a 0–100 quality score
4. **SFMC Activation** — export SFMC-compatible CSV and JSON metadata for campaign deployment
5. **Overlap Analysis** — Jaccard similarity heatmap to prevent audience saturation

The dataset includes **1,000,000 engagement events** across **50,000 accounts** and **150,000 contacts**,
with realistic B2B patterns: weekday/business-hours bias, campaign clustering, lead status correlation,
and intentional data quality issues to validate the DQ engine.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                     CDP Audience Segmentation Pipeline                    │
└─────────────────────────────────────────────────────────────────────────┘

  Raw CDP Data                Signal Engine              Segmentation
  ┌──────────┐               ┌──────────────┐           ┌────────────────┐
  │ accounts │──────────────▶│ signal_engine│──────────▶│segment_builder │
  │ contacts │               │              │           │                │
  │ events   │  SQL CTEs +   │ 14 signals   │  account  │ 8 segments     │
  │ opps     │  window fns   │ per account  │  signals  │ SQL-defined    │
  └──────────┘               └──────────────┘           └───────┬────────┘
        │                          │                            │
        │                   Calculated Insights           DQ Validation
        │                   ┌──────────────┐           ┌────────────────┐
        └──────────────────▶│ 7 expert SQL │           │ data_quality   │
                            │ queries:     │           │                │
                            │ - MoM velocity│          │ 6 checks       │
                            │ - Funnel     │           │ Quality score  │
                            │ - Attribution│           │ 0-100          │
                            │ - Buying Cte │           └───────┬────────┘
                            │ - WoW trends │                   │
                            │ - Channel mix│         SFMC Activation
                            └──────────────┘         ┌─────────────────┐
                                                      │activation_export│
                                                      │                 │
                                                      │ CSV (SFMC fmt)  │
                                                      │ JSON metadata   │
                                                      │ Overlap heatmap │
                                                      └─────────────────┘
```

---

## Key Features

| Feature | Detail |
|---------|--------|
| **Scale** | 1M engagement events, 50K accounts, 150K contacts, 25K opportunities |
| **Signal Engine** | 14 behavioral signals including velocity, content depth, buying committee |
| **SQL Showcase** | 7 expert queries: CTEs, window functions (LAG, LEAD, FIRST_VALUE, NTILE, PERCENT_RANK), date arithmetic |
| **Segments** | 8 audience cohorts with prioritized, SQL-defined business logic |
| **DQ Engine** | 6 automated checks — completeness, uniqueness, consistency, volume, compliance |
| **Activation** | SFMC-compatible CSV + JSON metadata, 92/100 DQ score |
| **Overlap Analysis** | Jaccard similarity matrix, saturation detection, prioritization recommendations |
| **Tests** | 49 tests (unit + integration), 100% pass rate |

---

## Quick Start

```bash
# 1. Clone and install
git clone https://github.com/yourusername/cdp-audience-segmentation-pipeline
cd cdp-audience-segmentation-pipeline
pip install -r requirements.txt

# 2. Generate synthetic data (~3.5 min, ~310 MB database)
python -m src.data_generator

# 3. Compute account signals
python -c "from src.signal_engine import compute_signals; compute_signals(materialize=True)"

# 4. Build audience segments
python -m src.segment_builder

# 5. Run data quality checks
python -m src.data_quality

# 6. Export for SFMC activation
python -m src.activation_exporter

# 7. Segment overlap analysis + visuals
python -m src.overlap_analysis

# 8. Run all tests
python -m pytest tests/ -v

# 9. Explore in Jupyter
jupyter lab notebooks/
```

---

## SQL Showcase

The `sql/01_calculated_insights.sql` and `src/calculated_insights.py` files contain **7 expert-level
SQL queries** targeting distinct marketing analytics use cases. All queries demonstrate:
`WITH` CTEs, ordered window functions, `NULL` handling, and business-context comments.

### Query 1 — Account Engagement Score with MoM Velocity

```sql
WITH weighted_events AS (
    -- Pre-scored materialized table: event_score, is_high_value columns
    SELECT account_id, year_month, event_score, is_high_value
    FROM monthly_account_events
    WHERE event_timestamp >= date('2026-03-28', '-12 months')
),

monthly_scores AS (
    SELECT account_id, year_month,
           SUM(event_score)                              AS monthly_score,
           COUNT(*)                                      AS event_count,
           ROUND(SUM(is_high_value) * 1.0 / COUNT(*), 4) AS content_depth_ratio
    FROM weighted_events
    GROUP BY account_id, year_month
),

with_velocity AS (
    SELECT account_id, year_month, monthly_score, event_count,
           -- Month-over-month velocity via LAG window function
           LAG(monthly_score, 1) OVER (
               PARTITION BY account_id ORDER BY year_month
           )                                             AS prev_month_score,
           CASE
               WHEN LAG(monthly_score, 1) OVER (
                        PARTITION BY account_id ORDER BY year_month
                    ) IS NULL OR LAG(monthly_score, 1) OVER (
                        PARTITION BY account_id ORDER BY year_month
                    ) = 0 THEN NULL
               ELSE ROUND(monthly_score * 1.0 /
                   LAG(monthly_score, 1) OVER (
                       PARTITION BY account_id ORDER BY year_month
                   ), 4)
           END                                           AS mom_velocity,
           ROW_NUMBER() OVER (
               PARTITION BY account_id ORDER BY year_month DESC
           )                                             AS recency_rank
    FROM monthly_scores
)
SELECT v.account_id, a.company_name, a.industry, v.year_month,
       v.monthly_score, v.mom_velocity,
       CASE WHEN v.mom_velocity > 1.5 THEN 'Accelerating'
            WHEN v.mom_velocity > 1.0 THEN 'Growing'
            WHEN v.mom_velocity > 0.5 THEN 'Stable'
            ELSE 'Decelerating' END AS engagement_trend
FROM with_velocity v
JOIN accounts a ON v.account_id = a.account_id
WHERE v.recency_rank = 1
ORDER BY v.monthly_score DESC;
```

### Query 5 — Buying Committee Analysis

```sql
-- Identifies accounts with multi-stakeholder engagement patterns
-- (VP, Director, and C-Suite contacts from multiple departments)
-- as ABM readiness signals.
WITH recent_active AS (
    SELECT DISTINCT e.contact_id, e.account_id,
           c.job_level, c.department,
           CASE c.job_level
               WHEN 'C-Suite' THEN 3 WHEN 'VP' THEN 2 WHEN 'Director' THEN 2
               ELSE 1 END AS seniority_weight,
           COUNT(*) OVER (PARTITION BY e.contact_id) AS contact_events
    FROM monthly_account_events e
    JOIN contacts c ON e.contact_id = c.contact_id
    WHERE e.event_timestamp >= date('2026-03-28', '-90 days')
),
committee AS (
    SELECT account_id,
           COUNT(DISTINCT contact_id)                    AS engaged_contacts,
           COUNT(DISTINCT CASE WHEN job_level IN ('C-Suite','VP','Director')
                               THEN contact_id END)      AS senior_dms,
           COUNT(DISTINCT department)                    AS dept_coverage,
           CASE WHEN COUNT(DISTINCT department) >= 3 THEN 1 ELSE 0 END AS cross_dept
    FROM recent_active GROUP BY account_id
    HAVING COUNT(DISTINCT contact_id) >= 2
),
scored AS (
    SELECT *,
           (senior_dms * 3) + (dept_coverage * 2) + (cross_dept * 5) AS committee_score,
           DENSE_RANK() OVER (
               ORDER BY (senior_dms*3) + (dept_coverage*2) + (cross_dept*5) DESC
           ) AS committee_rank
    FROM committee
)
SELECT s.account_id, a.company_name, s.senior_dms, s.dept_coverage,
       s.committee_score, s.committee_rank,
       CASE WHEN s.senior_dms >= 2 AND s.cross_dept = 1 AND s.committee_score >= 15
                THEN 'ABM Ready — Full Committee'
            WHEN s.senior_dms >= 1 AND s.dept_coverage >= 2
                THEN 'ABM Ready — Partial Committee'
            ELSE 'Multi-Contact Engaged' END AS buying_committee_status
FROM scored s JOIN accounts a ON s.account_id = a.account_id
ORDER BY s.committee_score DESC;
```

---

## Segment Definitions

| # | Segment | Business Logic | Use Case | Accounts |
|---|---------|----------------|----------|----------|
| 1 | **High-Intent Accounts** | Score > P80, content_depth > 0.30, recency < 14d | Immediate sales outreach | 1,314 |
| 2 | **Accelerating Accounts** | velocity > 1.5x, freq_30d > 1.5× monthly baseline | Mid-funnel content acceleration | 6,708 |
| 3 | **Multi-Stakeholder Ready** | 3+ contacts engaged, 3+ channels | ABM campaigns | 12,793 |
| 4 | **Re-Engagement Targets** | recency 30–90d, score > P50 historical | Win-back campaigns | 3,059 |
| 5 | **New Prospect Nurture** | account_age < 90d, score > P30 | Top-of-funnel education | 2,221 |
| 6 | **Enterprise Expansion** | Enterprise size, has opportunity, engaging | Upsell / cross-sell | 4,202 |
| 7 | **At-Risk Accounts** | recency > 60d, velocity IS NULL or < 0.5 | Retention campaigns | 3,543 |
| 8 | **Campaign Non-Responders** | response_rate < 10%, 3+ campaigns exposed | Exclusion / channel switch | 7,589 |

**Total addressable audience:** 31,479 unique accounts (63% of total), 92,328 contacts

---

## Pipeline Results

### Segment Sizes

| Segment | Accounts | Contacts | Avg Engagement Score |
|---------|----------|----------|----------------------|
| Multi-Stakeholder Ready | 12,793 | 51,440 | 26.2 |
| Campaign Non-Responders | 7,589 | 16,380 | 3.0 |
| Accelerating Accounts | 6,708 | 17,335 | 14.1 |
| Enterprise Expansion | 4,202 | 12,024 | 17.5 |
| At-Risk Accounts | 3,543 | 7,387 | 5.6 |
| Re-Engagement Targets | 3,059 | 8,645 | 21.6 |
| New Prospect Nurture | 2,221 | 6,952 | 22.0 |
| High-Intent Accounts | 1,314 | 4,351 | 41.8 |

### Data Quality Report

| Check | Status | Score |
|-------|--------|-------|
| Email Completeness | PASS | 20/20 |
| Account ID Completeness | PASS | 15/15 |
| Contact-Segment Uniqueness | PASS | 20/20 |
| Segment Volume | WARN | 12/20 |
| Contact-Account Consistency | PASS | 15/15 |
| Opt-In Compliance | PASS | 10/10 |
| **Overall** | **RECOMMENDED** | **92/100** |

### Overlap Analysis

Maximum pairwise Jaccard similarity is **0.112** (At-Risk ↔ Non-Responders),
indicating low inter-segment overlap and well-differentiated targeting cohorts.
3.7% of accounts appear in 3+ segments — these receive single-segment prioritization
recommendations via the saturation analysis output.

---

## Project Structure

```
cdp-audience-segmentation-pipeline/
│
├── README.md                          # This file
├── requirements.txt                   # Python dependencies
├── config.py                          # Thresholds, paths, distribution weights
│
├── data/                              # Generated at runtime (not committed)
│   └── cdp_data.db                    # SQLite database (~310 MB)
│
├── src/
│   ├── data_generator.py              # 1M record synthetic data generation
│   ├── signal_engine.py               # 14 behavioral signals via SQL
│   ├── calculated_insights.py         # 7 expert SQL queries (the showcase)
│   ├── segment_builder.py             # 8 audience segment definitions
│   ├── activation_exporter.py         # SFMC CSV + JSON export
│   ├── data_quality.py                # 6 automated DQ checks
│   └── overlap_analysis.py            # Jaccard similarity + visualizations
│
├── sql/
│   ├── 01_calculated_insights.sql     # Standalone SQL — Calculated Insights
│   ├── 02_segment_definitions.sql     # Standalone SQL — Segment queries
│   ├── 03_overlap_analysis.sql        # Standalone SQL — Overlap queries
│   └── 04_performance_metrics.sql     # Standalone SQL — Readiness scorecard
│
├── notebooks/
│   ├── 01_data_exploration.ipynb      # EDA on the synthetic dataset
│   ├── 02_signal_identification.ipynb # Signal engineering walkthrough
│   ├── 03_segment_analysis.ipynb      # Segment profiling and overlap
│   └── 04_activation_demo.ipynb       # End-to-end pipeline demo
│
├── outputs/                           # Generated at runtime
│   ├── sfmc_activation_20260328.csv   # SFMC activation file (124K rows)
│   ├── segment_metadata_20260328.json # Segment configuration metadata
│   ├── dq_report.csv                  # Data quality check results
│   └── pairwise_overlap.csv           # Jaccard similarity detail
│
├── tests/
│   ├── test_data_quality.py           # 14 unit tests for DQ checks
│   ├── test_segments.py               # 12 unit tests for segment logic
│   └── test_pipeline.py               # 23 integration tests
│
└── visuals/
    ├── segment_overlap_heatmap.png    # Jaccard similarity heatmap
    ├── segment_sizes.png              # Segment size comparison
    └── segment_saturation.png         # Account saturation distribution
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Data Generation** | Python, NumPy, Faker, pandas |
| **Database** | SQLite (production patterns: indexes, materialized tables) |
| **SQL Engine** | sqlite3 / SQLAlchemy |
| **Signal Computation** | SQL CTEs + window functions via Python wrapper |
| **Visualization** | Matplotlib, Seaborn |
| **Testing** | pytest (49 tests, unit + integration) |
| **Notebooks** | Jupyter Lab |

### SQL Patterns Demonstrated

- `WITH` CTEs (chained, 2–5 levels deep)
- `ROW_NUMBER()`, `RANK()`, `DENSE_RANK()`
- `LAG()`, `LEAD()` for period-over-period comparisons
- `FIRST_VALUE()`, `LAST_VALUE()` for attribution
- `NTILE()` for quartile-based segmentation
- `PERCENT_RANK()` for relative effectiveness scoring
- `AVG()` with `ROWS BETWEEN N PRECEDING AND CURRENT ROW` for rolling averages
- `CASE WHEN` scoring matrices
- `NULLIF()`, `COALESCE()` for NULL safety
- `HAVING` for set-level filtering
- Subquery-based percentile thresholds (`OFFSET ... LIMIT 1`)

---

## License

MIT
