"""
SFMC Activation Exporter
=========================
Generates Salesforce Marketing Cloud (SFMC)-compatible activation
files from built audience segments. Outputs CSV for direct SFMC
import and JSON metadata for campaign configuration.

Usage:
    python -m src.activation_exporter
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import DB_PATH, OUTPUTS_DIR

REF_DATE = "2026-03-28"


# ── SFMC Column Mapping ────────────────────────────────────────────────────────
# Maps internal columns to SFMC-compatible field names.

SFMC_COLUMN_MAP = {
    "contact_id":           "SubscriberKey",
    "email":                "EmailAddress",
    "segment_name":         "SegmentName",
    "segment_priority":     "SegmentPriority",
    "account_id":           "AccountID",
    "salesforce_id":        "SalesforceID",
    "industry":             "PersonalizationField1",
    "company_size":         "PersonalizationField2",
    "last_campaign_id":     "PersonalizationField3",
    "qualification_date":   "ActivationDate",
    "expiration_date":      "ExpirationDate",
}


def _load_segment_data(db_path: Path) -> pd.DataFrame:
    """Join segment members with contact, account, and signal data."""
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT
            sm.account_id,
            sm.contact_id,
            sm.segment_name,
            sm.segment_priority,
            sm.qualification_date,
            sm.expiration_date,
            c.email,
            c.first_name,
            c.last_name,
            c.job_title,
            c.job_level,
            c.department,
            c.lead_status,
            a.company_name,
            a.industry,
            a.company_size,
            a.annual_revenue_tier,
            a.region,
            a.salesforce_id,
            COALESCE(s.last_campaign_id, 'N/A')     AS last_campaign_id,
            COALESCE(s.engagement_score, 0)          AS engagement_score,
            COALESCE(s.engagement_velocity, 0)       AS engagement_velocity,
            COALESCE(s.recency_days, 999)            AS recency_days,
            COALESCE(s.content_depth, 0)             AS content_depth,
            COALESCE(s.channel_diversity, 0)         AS channel_diversity,
            COALESCE(s.device_preference, 'unknown') AS device_preference,
            COALESCE(s.peak_engagement_daypart, 'unknown') AS peak_engagement_daypart
        FROM segment_members sm
        JOIN contacts c ON sm.contact_id = c.contact_id
        JOIN accounts a ON sm.account_id = a.account_id
        LEFT JOIN account_signals s ON sm.account_id = s.account_id
        WHERE c.email IS NOT NULL
          AND c.email_opt_in = 1
    """, conn)
    conn.close()
    return df


def build_sfmc_csv(db_path: Path = DB_PATH,
                   output_dir: Path = OUTPUTS_DIR) -> Path:
    """
    Build SFMC-format CSV activation file with all segments.

    Returns path to the output CSV file.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    df = _load_segment_data(db_path)

    # Select and rename columns to SFMC format
    sfmc_df = df[[
        "contact_id", "email", "segment_name", "segment_priority",
        "account_id", "salesforce_id", "industry", "company_size",
        "last_campaign_id", "qualification_date", "expiration_date",
    ]].copy()

    sfmc_df = sfmc_df.rename(columns=SFMC_COLUMN_MAP)

    # De-duplicate: keep the record with lowest SegmentPriority per contact+segment
    sfmc_df = sfmc_df.sort_values("SegmentPriority")
    sfmc_df = sfmc_df.drop_duplicates(subset=["SubscriberKey", "SegmentName"])

    # Add export metadata
    sfmc_df["ExportTimestamp"] = REF_DATE
    sfmc_df["DataSource"] = "CDP_Audience_Pipeline_v1"

    out_path = output_dir / f"sfmc_activation_{REF_DATE.replace('-', '')}.csv"
    sfmc_df.to_csv(out_path, index=False)
    print(f"  SFMC CSV exported: {out_path} ({len(sfmc_df):,} rows)")
    return out_path


def build_segment_metadata_json(db_path: Path = DB_PATH,
                                 output_dir: Path = OUTPUTS_DIR) -> Path:
    """
    Build JSON metadata file with segment-level summary statistics.
    Useful for campaign configuration in SFMC Journey Builder.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    df = _load_segment_data(db_path)

    metadata = {}
    for seg_name, grp in df.groupby("segment_name"):
        top_industries = (
            grp.groupby("industry")["account_id"]
            .nunique()
            .sort_values(ascending=False)
            .head(3)
            .index.tolist()
        )
        top_channels = (
            grp.groupby("channel_diversity")["account_id"]
            .nunique()
            .sort_values(ascending=False)
        )
        # Recommended channel based on primary device preference
        device_dist = grp["device_preference"].value_counts()
        primary_device = device_dist.index[0] if len(device_dist) > 0 else "desktop"
        channel_map = {"desktop": "email", "mobile": "paid_social", "tablet": "email"}
        recommended_channel = channel_map.get(primary_device, "email")

        metadata[seg_name] = {
            "segment_name":          seg_name,
            "segment_priority":      int(grp["segment_priority"].iloc[0]),
            "unique_accounts":       int(grp["account_id"].nunique()),
            "record_count":          int(len(grp)),
            "avg_engagement_score":  round(float(grp["engagement_score"].mean()), 2),
            "avg_content_depth":     round(float(grp["content_depth"].mean()), 4),
            "avg_recency_days":      round(float(grp["recency_days"].mean()), 1),
            "top_industries":        top_industries,
            "company_size_mix":      grp.groupby("company_size")["account_id"]
                                        .nunique().to_dict(),
            "region_mix":            grp.groupby("region")["account_id"]
                                        .nunique().to_dict(),
            "primary_device":        primary_device,
            "recommended_channel":   recommended_channel,
            "activation_date":       REF_DATE,
            "expiration_date":       grp["expiration_date"].iloc[0],
        }

    out_path = output_dir / f"segment_metadata_{REF_DATE.replace('-', '')}.json"
    with open(out_path, "w") as f:
        json.dump(metadata, f, indent=2, default=str)
    print(f"  Segment metadata JSON: {out_path} ({len(metadata)} segments)")
    return out_path


def build_summary_report(db_path: Path = DB_PATH,
                          output_dir: Path = OUTPUTS_DIR) -> pd.DataFrame:
    """
    Build a segment summary report covering:
    - Segment sizes (accounts and contacts)
    - Pairwise overlap percentages
    - Total addressable audience
    - DQ summary
    """
    conn = sqlite3.connect(db_path)

    # Segment sizes
    sizes = pd.read_sql_query("""
        SELECT
            sm.segment_name,
            sm.segment_priority,
            COUNT(DISTINCT sm.account_id)  AS unique_accounts,
            COUNT(DISTINCT sm.contact_id)  AS unique_contacts,
            AVG(s.engagement_score)        AS avg_engagement_score
        FROM segment_members sm
        LEFT JOIN account_signals s ON sm.account_id = s.account_id
        GROUP BY sm.segment_name, sm.segment_priority
        ORDER BY unique_accounts DESC
    """, conn)

    # Total addressable (unique across all segments)
    total = pd.read_sql_query("""
        SELECT
            COUNT(DISTINCT account_id) AS total_accounts_segmented,
            COUNT(DISTINCT contact_id) AS total_contacts_segmented
        FROM segment_members
    """, conn)

    # Pairwise overlap
    overlap = pd.read_sql_query("""
        WITH seg_acc AS (
            SELECT DISTINCT account_id, segment_name FROM segment_members
        ),
        pairs AS (
            SELECT a.segment_name AS seg_a, b.segment_name AS seg_b, a.account_id
            FROM seg_acc a
            JOIN seg_acc b ON a.account_id = b.account_id AND a.segment_name < b.segment_name
        ),
        inter AS (
            SELECT seg_a, seg_b, COUNT(DISTINCT account_id) AS both_count
            FROM pairs GROUP BY seg_a, seg_b
        ),
        sizes AS (
            SELECT segment_name, COUNT(DISTINCT account_id) AS sz
            FROM seg_acc GROUP BY segment_name
        )
        SELECT
            i.seg_a,
            i.seg_b,
            i.both_count,
            sa.sz AS size_a,
            sb.sz AS size_b,
            ROUND(i.both_count * 100.0 / NULLIF(MIN(sa.sz, sb.sz), 0), 2) AS overlap_pct
        FROM inter i
        JOIN sizes sa ON i.seg_a = sa.segment_name
        JOIN sizes sb ON i.seg_b = sb.segment_name
        ORDER BY overlap_pct DESC
    """, conn)

    conn.close()

    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / f"segment_summary_{REF_DATE.replace('-', '')}.csv"
    sizes.to_csv(report_path, index=False)

    overlap_path = output_dir / f"segment_overlap_{REF_DATE.replace('-', '')}.csv"
    overlap.to_csv(overlap_path, index=False)

    print(f"  Summary report: {report_path}")
    print(f"  Overlap report: {overlap_path}")
    print(f"\n  Total addressable audience:")
    print(f"    Accounts: {total['total_accounts_segmented'].iloc[0]:,}")
    print(f"    Contacts: {total['total_contacts_segmented'].iloc[0]:,}")

    return sizes


def export_all(db_path: Path = DB_PATH,
               output_dir: Path = OUTPUTS_DIR) -> dict:
    """Run all exports and return paths."""
    print("=" * 60)
    print("Activation Exporter — Generating SFMC outputs")
    print("=" * 60)

    csv_path = build_sfmc_csv(db_path, output_dir)
    json_path = build_segment_metadata_json(db_path, output_dir)
    summary = build_summary_report(db_path, output_dir)

    return {
        "sfmc_csv":         str(csv_path),
        "metadata_json":    str(json_path),
        "segment_summary":  summary,
    }


if __name__ == "__main__":
    result = export_all()
    print("\nSegment Summary:")
    print(result["segment_summary"].to_string(index=False))
