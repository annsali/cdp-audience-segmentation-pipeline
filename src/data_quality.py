"""
Automated Data Quality Engine
===============================
Runs 6 validation checks on the CDP data and segment outputs
before SFMC activation. Produces a DQ report with pass/fail
per check, affected record counts, and an overall quality score.

Usage:
    python -m src.data_quality
"""

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    DB_PATH, OUTPUTS_DIR,
    DQ_MIN_SEGMENT_SIZE, DQ_MAX_SEGMENT_PCT, DQ_DATA_FRESHNESS_DAYS,
)

REF_DATE = "2026-03-28"


@dataclass
class DQCheckResult:
    """Result of a single data quality check."""
    check_name: str
    check_category: str
    status: str              # PASS / WARN / FAIL
    affected_records: int
    total_records: int
    pct_affected: float
    details: str
    score_contribution: float  # 0-100 points to overall score

    @property
    def passed(self) -> bool:
        return self.status == "PASS"

    @property
    def as_dict(self) -> dict:
        return {
            "check_name":        self.check_name,
            "check_category":    self.check_category,
            "status":            self.status,
            "affected_records":  self.affected_records,
            "total_records":     self.total_records,
            "pct_affected":      round(self.pct_affected, 4),
            "details":           self.details,
            "score_contribution":self.score_contribution,
        }


class DataQualityEngine:
    """
    Runs automated DQ checks on the CDP database and segment outputs.
    Generates a scored quality report.
    """

    def __init__(self, db_path: Path = DB_PATH, ref_date: str = REF_DATE):
        self.db_path = db_path
        self.ref_date = ref_date
        self.results: list[DQCheckResult] = []
        self._conn = None

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _query(self, sql: str) -> pd.DataFrame:
        conn = self._connect()
        try:
            return pd.read_sql_query(sql, conn)
        finally:
            conn.close()

    # ── Check 1: Completeness — NULL emails ──────────────────────────────────

    def check_email_completeness(self) -> DQCheckResult:
        """Flag contacts with NULL email in segment_members."""
        df = self._query("""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN c.email IS NULL THEN 1 ELSE 0 END) AS null_emails
            FROM segment_members sm
            JOIN contacts c ON sm.contact_id = c.contact_id
        """)
        total = int(df["total"].iloc[0])
        bad = int(df["null_emails"].iloc[0])
        pct = bad / total if total > 0 else 0.0

        if bad == 0:
            status, score = "PASS", 20.0
            details = f"All {total:,} records have valid email addresses."
        elif pct < 0.02:
            status, score = "WARN", 15.0
            details = f"{bad:,} records ({pct:.2%}) have NULL email."
        else:
            status, score = "FAIL", 0.0
            details = f"{bad:,} records ({pct:.2%}) have NULL email — exceeds 2% threshold."

        return DQCheckResult("Email Completeness", "Completeness",
                             status, bad, total, pct, details, score)

    # ── Check 2: Completeness — NULL account_id ───────────────────────────────

    def check_account_completeness(self) -> DQCheckResult:
        """Ensure all segment records have a valid account_id."""
        df = self._query("""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN sm.account_id IS NULL THEN 1 ELSE 0 END) AS null_accounts
            FROM segment_members sm
        """)
        total = int(df["total"].iloc[0])
        bad = int(df["null_accounts"].iloc[0])
        pct = bad / total if total > 0 else 0.0

        status = "PASS" if bad == 0 else ("WARN" if pct < 0.01 else "FAIL")
        score = 15.0 if bad == 0 else (10.0 if pct < 0.01 else 0.0)
        details = (
            f"All {total:,} records have valid account_id."
            if bad == 0
            else f"{bad:,} records ({pct:.2%}) have NULL account_id."
        )
        return DQCheckResult("Account ID Completeness", "Completeness",
                             status, bad, total, pct, details, score)

    # ── Check 3: Uniqueness — duplicate contact-segment assignments ───────────

    def check_contact_segment_uniqueness(self) -> DQCheckResult:
        """Detect duplicate (contact_id, segment_name) pairs."""
        df = self._query("""
            SELECT
                COUNT(*) AS total_rows,
                COUNT(DISTINCT contact_id || '|' || segment_name) AS unique_pairs,
                COUNT(*) - COUNT(DISTINCT contact_id || '|' || segment_name)
                    AS duplicate_count
            FROM segment_members
        """)
        total = int(df["total_rows"].iloc[0])
        dupes = int(df["duplicate_count"].iloc[0])
        pct = dupes / total if total > 0 else 0.0

        status = "PASS" if dupes == 0 else ("WARN" if pct < 0.01 else "FAIL")
        score = 20.0 if dupes == 0 else (12.0 if pct < 0.01 else 0.0)
        details = (
            f"No duplicate contact-segment assignments detected."
            if dupes == 0
            else f"{dupes:,} duplicate assignments ({pct:.2%}) found."
        )
        return DQCheckResult("Contact-Segment Uniqueness", "Uniqueness",
                             status, dupes, total, pct, details, score)

    # ── Check 4: Volume — segment size thresholds ─────────────────────────────

    def check_segment_volume(self) -> DQCheckResult:
        """Alert if any segment has < 100 or > 50% of total population."""
        df = self._query("""
            WITH seg_counts AS (
                SELECT segment_name, COUNT(DISTINCT contact_id) AS cnt
                FROM segment_members
                GROUP BY segment_name
            ),
            total AS (
                SELECT COUNT(DISTINCT contact_id) AS total_contacts
                FROM segment_members
            )
            SELECT
                s.segment_name,
                s.cnt,
                t.total_contacts,
                ROUND(s.cnt * 100.0 / t.total_contacts, 2) AS pct_of_total
            FROM seg_counts s, total t
        """)

        min_size = DQ_MIN_SEGMENT_SIZE
        total_contacts = int(df["total_contacts"].iloc[0]) if len(df) > 0 else 0
        max_pct = DQ_MAX_SEGMENT_PCT * 100

        too_small = df[df["cnt"] < min_size]
        too_large = df[df["pct_of_total"] > max_pct]

        issues = len(too_small) + len(too_large)
        status = "PASS" if issues == 0 else ("WARN" if issues <= 2 else "FAIL")
        score = 20.0 if issues == 0 else (12.0 if issues <= 2 else 5.0)

        parts = []
        if len(too_small) > 0:
            parts.append(f"{len(too_small)} segments below {min_size} records: "
                         f"{', '.join(too_small['segment_name'].tolist())}")
        if len(too_large) > 0:
            parts.append(f"{len(too_large)} segments exceed {max_pct:.0f}% of population: "
                         f"{', '.join(too_large['segment_name'].tolist())}")
        if not parts:
            parts.append(f"All {len(df)} segments within acceptable size bounds.")

        details = " | ".join(parts)
        return DQCheckResult("Segment Volume", "Volume",
                             status, issues, len(df), issues / max(len(df), 1),
                             details, score)

    # ── Check 5: Consistency — contact belongs to the account in segment ──────

    def check_contact_account_consistency(self) -> DQCheckResult:
        """Verify that each contact in segment_members belongs to the account."""
        df = self._query("""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN c.account_id != sm.account_id THEN 1 ELSE 0 END)
                    AS mismatched
            FROM segment_members sm
            JOIN contacts c ON sm.contact_id = c.contact_id
        """)
        total = int(df["total"].iloc[0])
        bad = int(df["mismatched"].iloc[0])
        pct = bad / total if total > 0 else 0.0

        status = "PASS" if bad == 0 else "FAIL"
        score = 15.0 if bad == 0 else 0.0
        details = (
            f"All {total:,} contact-account pairs are consistent."
            if bad == 0
            else f"CRITICAL: {bad:,} contacts ({pct:.2%}) do not match their account."
        )
        return DQCheckResult("Contact-Account Consistency", "Consistency",
                             status, bad, total, pct, details, score)

    # ── Check 6: Opt-in Compliance ────────────────────────────────────────────

    def check_optin_compliance(self) -> DQCheckResult:
        """Ensure no opted-out contacts are in segment_members."""
        df = self._query("""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN c.email_opt_in = 0 THEN 1 ELSE 0 END)
                    AS opted_out
            FROM segment_members sm
            JOIN contacts c ON sm.contact_id = c.contact_id
        """)
        total = int(df["total"].iloc[0])
        bad = int(df["opted_out"].iloc[0])
        pct = bad / total if total > 0 else 0.0

        status = "PASS" if bad == 0 else "FAIL"
        score = 10.0 if bad == 0 else 0.0
        details = (
            f"Opt-in compliance verified: {total:,} records all opted-in."
            if bad == 0
            else f"CRITICAL COMPLIANCE ISSUE: {bad:,} opted-out contacts in segments."
        )
        return DQCheckResult("Opt-In Compliance", "Compliance",
                             status, bad, total, pct, details, score)

    # ── Run All Checks ────────────────────────────────────────────────────────

    def run_all(self) -> "DQReport":
        """Execute all DQ checks and return a DQReport."""
        print("  Running data quality checks...")
        checks = [
            self.check_email_completeness,
            self.check_account_completeness,
            self.check_contact_segment_uniqueness,
            self.check_segment_volume,
            self.check_contact_account_consistency,
            self.check_optin_compliance,
        ]
        self.results = []
        for check_fn in checks:
            result = check_fn()
            self.results.append(result)
            icon = "OK" if result.passed else ("WN" if result.status == "WARN" else "!!")
            print(f"    [{icon}] {result.check_name}: {result.status} "
                  f"({result.affected_records:,} affected)")

        return DQReport(self.results)


@dataclass
class DQReport:
    """Compiled DQ report with scoring and export capabilities."""
    results: list[DQCheckResult]

    @property
    def overall_score(self) -> float:
        """Quality score 0–100."""
        return min(100.0, sum(r.score_contribution for r in self.results))

    @property
    def pass_count(self) -> int:
        return sum(1 for r in self.results if r.status == "PASS")

    @property
    def warn_count(self) -> int:
        return sum(1 for r in self.results if r.status == "WARN")

    @property
    def fail_count(self) -> int:
        return sum(1 for r in self.results if r.status == "FAIL")

    @property
    def activation_recommended(self) -> bool:
        return self.overall_score >= 70 and self.fail_count == 0

    def as_dataframe(self) -> pd.DataFrame:
        return pd.DataFrame([r.as_dict for r in self.results])

    def print_summary(self) -> None:
        df = self.as_dataframe()
        print("\n" + "=" * 60)
        print("DATA QUALITY REPORT")
        print("=" * 60)
        print(df[["check_name", "check_category", "status",
                   "affected_records", "pct_affected"]].to_string(index=False))
        print("=" * 60)
        print(f"Checks Passed:  {self.pass_count} / {len(self.results)}")
        print(f"Checks Warned:  {self.warn_count}")
        print(f"Checks Failed:  {self.fail_count}")
        print(f"Quality Score:  {self.overall_score:.1f} / 100")
        print(f"Activation:     {'RECOMMENDED' if self.activation_recommended else 'HOLD — REVIEW REQUIRED'}")
        print("=" * 60)

    def save(self, output_dir: Path = OUTPUTS_DIR) -> Path:
        """Save DQ report to CSV."""
        output_dir.mkdir(parents=True, exist_ok=True)
        out_path = output_dir / "dq_report.csv"
        df = self.as_dataframe()
        df["overall_score"] = self.overall_score
        df["activation_recommended"] = self.activation_recommended
        df.to_csv(out_path, index=False)
        print(f"  DQ report saved: {out_path}")
        return out_path


def run_dq_pipeline(db_path: Path = DB_PATH) -> DQReport:
    """Run full DQ pipeline and return report."""
    engine = DataQualityEngine(db_path)
    report = engine.run_all()
    return report


if __name__ == "__main__":
    print("=" * 60)
    print("Data Quality Engine — Running all checks")
    print("=" * 60)
    report = run_dq_pipeline()
    report.print_summary()
    report.save()
