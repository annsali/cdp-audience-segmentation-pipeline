"""
Segment Overlap and Sizing Analysis
=====================================
Computes pairwise Jaccard similarity between audience segments,
identifies over-saturated accounts (3+ segments), and generates
visualizations saved to the visuals/ directory.

Usage:
    python -m src.overlap_analysis
"""

import sqlite3
from pathlib import Path
from itertools import combinations

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # Non-interactive backend for file output
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import seaborn as sns

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import DB_PATH, VISUALS_DIR, OUTPUTS_DIR

REF_DATE = "2026-03-28"

# Color palette consistent with professional brand look
PALETTE = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728",
           "#9467bd", "#8c564b", "#e377c2", "#7f7f7f"]


# ── Data Loading ───────────────────────────────────────────────────────────────

def load_segment_accounts(db_path: Path = DB_PATH) -> dict[str, set]:
    """Return dict of {segment_name: set(account_ids)}."""
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT DISTINCT segment_name, account_id
        FROM segment_members
    """, conn)
    conn.close()
    return {seg: set(grp["account_id"]) for seg, grp in df.groupby("segment_name")}


def load_segment_contacts(db_path: Path = DB_PATH) -> dict[str, set]:
    """Return dict of {segment_name: set(contact_ids)}."""
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT DISTINCT segment_name, contact_id
        FROM segment_members
    """, conn)
    conn.close()
    return {seg: set(grp["contact_id"]) for seg, grp in df.groupby("segment_name")}


def load_account_segment_counts(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Return accounts with their segment count and list."""
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        WITH agg AS (
            SELECT
                account_id,
                COUNT(DISTINCT segment_name) AS segment_count,
                GROUP_CONCAT(DISTINCT segment_name) AS segments
            FROM segment_members
            GROUP BY account_id
        )
        SELECT
            agg.account_id,
            agg.segment_count,
            agg.segments,
            a.company_size,
            a.industry,
            COALESCE(s.engagement_score, 0) AS engagement_score
        FROM agg
        JOIN accounts a ON agg.account_id = a.account_id
        LEFT JOIN account_signals s ON agg.account_id = s.account_id
        ORDER BY agg.segment_count DESC, s.engagement_score DESC
    """, conn)
    conn.close()
    return df


# ── Jaccard Computation ────────────────────────────────────────────────────────

def compute_jaccard_matrix(segment_sets: dict[str, set]) -> pd.DataFrame:
    """
    Compute pairwise Jaccard similarity for all segment pairs.
    Jaccard(A,B) = |A ∩ B| / |A ∪ B|
    Returns a symmetric DataFrame indexed by segment name.
    """
    segments = sorted(segment_sets.keys())
    n = len(segments)
    matrix = np.zeros((n, n))

    for i, seg_a in enumerate(segments):
        matrix[i, i] = 1.0  # Self-overlap is 1.0
        for j, seg_b in enumerate(segments):
            if i >= j:
                continue
            set_a = segment_sets[seg_a]
            set_b = segment_sets[seg_b]
            intersection = len(set_a & set_b)
            union = len(set_a | set_b)
            jaccard = intersection / union if union > 0 else 0.0
            matrix[i, j] = jaccard
            matrix[j, i] = jaccard  # Symmetric

    return pd.DataFrame(matrix, index=segments, columns=segments)


def compute_overlap_detail(segment_sets: dict[str, set]) -> pd.DataFrame:
    """
    Return a DataFrame with intersection size, union size, and Jaccard
    for every pair of segments.
    """
    rows = []
    for seg_a, seg_b in combinations(sorted(segment_sets.keys()), 2):
        set_a = segment_sets[seg_a]
        set_b = segment_sets[seg_b]
        intersection = len(set_a & set_b)
        union = len(set_a | set_b)
        jaccard = intersection / union if union > 0 else 0.0
        rows.append({
            "segment_a":       seg_a,
            "segment_b":       seg_b,
            "size_a":          len(set_a),
            "size_b":          len(set_b),
            "intersection":    intersection,
            "union":           union,
            "jaccard":         round(jaccard, 4),
            "overlap_pct_a":   round(intersection / len(set_a) * 100, 2) if set_a else 0,
            "overlap_pct_b":   round(intersection / len(set_b) * 100, 2) if set_b else 0,
            "overlap_status":  (
                "High — Review"       if jaccard > 0.50 else
                "Moderate"            if jaccard > 0.25 else
                "Low — Acceptable"
            ),
        })
    return pd.DataFrame(rows).sort_values("jaccard", ascending=False)


# ── Visualizations ─────────────────────────────────────────────────────────────

def plot_overlap_heatmap(jaccard_df: pd.DataFrame,
                          output_path: Path) -> None:
    """Save a Jaccard similarity heatmap to disk."""
    # Shorten long segment names for readability
    short_names = {
        "High-Intent Accounts":      "High-Intent",
        "Accelerating Accounts":     "Accelerating",
        "Multi-Stakeholder Ready":   "Multi-Stakeholder",
        "Re-Engagement Targets":     "Re-Engagement",
        "New Prospect Nurture":      "New Prospect",
        "Enterprise Expansion":      "Enterprise Exp.",
        "At-Risk Accounts":          "At-Risk",
        "Campaign Non-Responders":   "Non-Responders",
    }
    df = jaccard_df.copy()
    df.index   = [short_names.get(n, n) for n in df.index]
    df.columns = [short_names.get(n, n) for n in df.columns]

    fig, ax = plt.subplots(figsize=(10, 8))
    mask = np.eye(len(df), dtype=bool)  # Mask self-overlaps

    sns.heatmap(
        df,
        annot=True,
        fmt=".2f",
        cmap="YlOrRd",
        vmin=0, vmax=1,
        mask=mask,
        linewidths=0.5,
        linecolor="white",
        ax=ax,
        annot_kws={"size": 9},
        cbar_kws={"label": "Jaccard Similarity"},
    )
    ax.set_title("Audience Segment Overlap (Jaccard Similarity)",
                 fontsize=14, fontweight="bold", pad=15)
    ax.set_xlabel("Segment B", fontsize=11)
    ax.set_ylabel("Segment A", fontsize=11)
    ax.tick_params(axis="x", rotation=35, labelsize=9)
    ax.tick_params(axis="y", rotation=0, labelsize=9)

    # Add interpretation legend
    legend_handles = [
        mpatches.Patch(color="#fee08b", label="> 0.50: High Overlap — Review"),
        mpatches.Patch(color="#fc8d59", label="> 0.25: Moderate Overlap"),
        mpatches.Patch(color="#d73027", label="≤ 0.10: Low Overlap"),
    ]
    ax.legend(handles=legend_handles, loc="upper left",
              bbox_to_anchor=(0, -0.18), ncol=3, fontsize=8)

    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Overlap heatmap saved: {output_path}")


def plot_segment_sizes(segment_sets: dict[str, set],
                        output_path: Path) -> None:
    """Horizontal bar chart of segment sizes (unique accounts)."""
    sizes = {k: len(v) for k, v in sorted(segment_sets.items(), key=lambda x: len(x[1]))}

    fig, ax = plt.subplots(figsize=(10, 5))
    bars = ax.barh(list(sizes.keys()), list(sizes.values()),
                   color=PALETTE[:len(sizes)], alpha=0.85, edgecolor="white")

    # Add value labels
    for bar, val in zip(bars, sizes.values()):
        ax.text(bar.get_width() + 30, bar.get_y() + bar.get_height() / 2,
                f"{val:,}", va="center", ha="left", fontsize=9)

    ax.set_xlabel("Unique Accounts", fontsize=11)
    ax.set_title("Audience Segment Sizes (Unique Accounts)", fontsize=13, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(axis="y", labelsize=9)
    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Segment sizes chart saved: {output_path}")


def plot_saturation_distribution(account_seg_df: pd.DataFrame,
                                   output_path: Path) -> None:
    """Bar chart showing distribution of accounts by segment membership count."""
    counts = account_seg_df["segment_count"].value_counts().sort_index()
    colors = ["#2ca02c" if c == 1 else "#ff7f0e" if c == 2 else "#d62728"
              for c in counts.index]

    fig, ax = plt.subplots(figsize=(8, 4))
    bars = ax.bar(counts.index.astype(str), counts.values, color=colors, alpha=0.85, edgecolor="white")
    for bar, val in zip(bars, counts.values):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 20,
                f"{val:,}", ha="center", fontsize=9)

    ax.set_xlabel("Number of Segments an Account Belongs To", fontsize=11)
    ax.set_ylabel("Number of Accounts", fontsize=11)
    ax.set_title("Account Segment Saturation", fontsize=13, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    legend_handles = [
        mpatches.Patch(color="#2ca02c", label="1 segment — Clean"),
        mpatches.Patch(color="#ff7f0e", label="2 segments — Monitor"),
        mpatches.Patch(color="#d62728", label="3+ segments — Over-Saturated"),
    ]
    ax.legend(handles=legend_handles, fontsize=9)
    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Saturation distribution chart saved: {output_path}")


# ── Saturation Recommendations ────────────────────────────────────────────────

def get_saturation_recommendations(account_seg_df: pd.DataFrame,
                                     priority_map: dict[str, int] | None = None
                                     ) -> pd.DataFrame:
    """
    For accounts in 3+ segments, recommend which single segment to assign them to
    based on highest priority (lowest priority number) and highest engagement.
    """
    if priority_map is None:
        priority_map = {
            "High-Intent Accounts":    1,
            "Accelerating Accounts":   2,
            "Multi-Stakeholder Ready": 1,
            "Re-Engagement Targets":   3,
            "New Prospect Nurture":    4,
            "Enterprise Expansion":    2,
            "At-Risk Accounts":        1,
            "Campaign Non-Responders": 5,
        }

    over_saturated = account_seg_df[account_seg_df["segment_count"] >= 3].copy()
    if len(over_saturated) == 0:
        return pd.DataFrame()

    over_saturated["recommended_segment"] = over_saturated["segments"].apply(
        lambda segs_str: min(
            [s.strip() for s in segs_str.split(",")],
            key=lambda s: priority_map.get(s, 99)
        ) if segs_str else None
    )
    return over_saturated[["account_id", "company_size", "industry",
                            "segment_count", "segments", "engagement_score",
                            "recommended_segment"]].head(100)


# ── Main ───────────────────────────────────────────────────────────────────────

def run_overlap_analysis(db_path: Path = DB_PATH,
                          visuals_dir: Path = VISUALS_DIR,
                          output_dir: Path = OUTPUTS_DIR) -> dict:
    """
    Full overlap analysis: compute matrices, generate visuals, return summary.
    """
    print("=" * 60)
    print("Overlap Analysis — Computing segment overlaps")
    print("=" * 60)

    segment_sets = load_segment_accounts(db_path)
    print(f"  Loaded {len(segment_sets)} segments")

    # Jaccard matrix
    jaccard_df = compute_jaccard_matrix(segment_sets)
    overlap_detail = compute_overlap_detail(segment_sets)

    # Saturation analysis
    account_seg_df = load_account_segment_counts(db_path)
    oversaturated = account_seg_df[account_seg_df["segment_count"] >= 3]
    recommendations = get_saturation_recommendations(account_seg_df)

    print(f"\n  Total segmented accounts: {len(account_seg_df):,}")
    print(f"  Over-saturated accounts (3+ segments): {len(oversaturated):,} "
          f"({len(oversaturated)/len(account_seg_df)*100:.1f}%)")

    # Highest overlapping pairs
    top_overlaps = overlap_detail.head(5)
    print("\n  Top 5 overlapping segment pairs:")
    for _, row in top_overlaps.iterrows():
        print(f"    {row['segment_a']} <-> {row['segment_b']}: "
              f"Jaccard={row['jaccard']:.3f} ({row['intersection']:,} accounts)")

    # Plots
    visuals_dir.mkdir(parents=True, exist_ok=True)
    plot_overlap_heatmap(jaccard_df, visuals_dir / "segment_overlap_heatmap.png")
    plot_segment_sizes(segment_sets, visuals_dir / "segment_sizes.png")
    plot_saturation_distribution(account_seg_df, visuals_dir / "segment_saturation.png")

    # Save detail CSV
    output_dir.mkdir(parents=True, exist_ok=True)
    overlap_detail.to_csv(output_dir / "pairwise_overlap.csv", index=False)
    if len(recommendations) > 0:
        recommendations.to_csv(output_dir / "saturation_recommendations.csv", index=False)
        print(f"\n  Saturation recommendations saved for {len(recommendations):,} accounts")

    return {
        "jaccard_matrix":        jaccard_df,
        "overlap_detail":        overlap_detail,
        "account_segments":      account_seg_df,
        "oversaturated_count":   len(oversaturated),
        "recommendations":       recommendations,
    }


if __name__ == "__main__":
    results = run_overlap_analysis()
    print("\nJaccard Matrix:")
    print(results["jaccard_matrix"].round(3).to_string())
