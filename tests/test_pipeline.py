"""
Integration Tests — Full Pipeline
Runs the full pipeline end-to-end on a small dataset and
verifies outputs exist with the expected shape.
"""

import json
import sqlite3
import tempfile
from pathlib import Path

import pandas as pd
import pytest

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))


# ── Minimal Pipeline Run ───────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def pipeline_output(tmp_path_factory):
    """
    Run the full pipeline on a scaled-down dataset and return
    a dict of output paths and DataFrames.
    """
    tmp = tmp_path_factory.mktemp("pipeline")
    db_path = tmp / "test_cdp.db"
    outputs_dir = tmp / "outputs"
    visuals_dir = tmp / "visuals"

    # Patch config to use temp paths
    import config as cfg
    original_db = cfg.DB_PATH
    original_out = cfg.OUTPUTS_DIR
    original_vis = cfg.VISUALS_DIR
    original_n_accts = cfg.NUM_ACCOUNTS
    original_n_cons = cfg.NUM_CONTACTS
    original_n_events = cfg.NUM_EVENTS
    original_n_opps = cfg.NUM_OPPORTUNITIES

    cfg.DB_PATH = db_path
    cfg.OUTPUTS_DIR = outputs_dir
    cfg.VISUALS_DIR = visuals_dir
    cfg.NUM_ACCOUNTS = 500
    cfg.NUM_CONTACTS = 1500
    cfg.NUM_EVENTS = 10_000
    cfg.NUM_OPPORTUNITIES = 250

    outputs = {}
    try:
        # Step 1: Generate data
        from src.data_generator import generate_all
        generate_all(force=True)
        assert db_path.exists(), "Database not created"
        outputs["db_path"] = db_path

        # Verify tables exist and have rows
        conn = sqlite3.connect(db_path)
        for table in ["accounts", "contacts", "engagement_events", "opportunities"]:
            count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert count > 0, f"{table} is empty"
        conn.close()

        # Step 2: Compute signals
        from src.signal_engine import compute_signals
        signals_df = compute_signals(db_path=db_path, materialize=True)
        assert len(signals_df) > 0, "Signal computation returned empty DataFrame"
        assert "engagement_score" in signals_df.columns
        outputs["signals_df"] = signals_df

        # Verify materialized table
        conn = sqlite3.connect(db_path)
        sig_count = conn.execute("SELECT COUNT(*) FROM account_signals").fetchone()[0]
        conn.close()
        assert sig_count > 0, "account_signals table is empty"

        # Step 3: Build segments
        from src.segment_builder import build_segments
        summary_df = build_segments(db_path=db_path)
        assert isinstance(summary_df, pd.DataFrame)
        outputs["segment_summary"] = summary_df

        conn = sqlite3.connect(db_path)
        seg_count = conn.execute("SELECT COUNT(*) FROM segment_members").fetchone()[0]
        conn.close()
        assert seg_count > 0, "segment_members table is empty"

        # Step 4: Data quality
        from src.data_quality import DataQualityEngine
        engine = DataQualityEngine(db_path=db_path)
        report = engine.run_all()
        assert len(report.results) == 6
        assert 0 <= report.overall_score <= 100
        outputs["dq_report"] = report

        # Step 5: Activation exports
        from src.activation_exporter import export_all
        result = export_all(db_path=db_path, output_dir=outputs_dir)
        outputs["activation"] = result

        # Step 6: Overlap analysis (skip plots on CI — just verify computation)
        from src.overlap_analysis import (
            load_segment_accounts, compute_jaccard_matrix, compute_overlap_detail
        )
        segment_sets = load_segment_accounts(db_path)
        if len(segment_sets) >= 2:
            jaccard_df = compute_jaccard_matrix(segment_sets)
            assert jaccard_df.shape[0] == jaccard_df.shape[1]
            assert (jaccard_df.values >= 0).all()
            assert (jaccard_df.values <= 1).all()
            outputs["jaccard_df"] = jaccard_df

    finally:
        # Restore config
        cfg.DB_PATH = original_db
        cfg.OUTPUTS_DIR = original_out
        cfg.VISUALS_DIR = original_vis
        cfg.NUM_ACCOUNTS = original_n_accts
        cfg.NUM_CONTACTS = original_n_cons
        cfg.NUM_EVENTS = original_n_events
        cfg.NUM_OPPORTUNITIES = original_n_opps

    return outputs


# ── Tests ──────────────────────────────────────────────────────────────────────

class TestDataGeneration:
    def test_database_created(self, pipeline_output):
        assert pipeline_output["db_path"].exists()

    def test_database_has_expected_tables(self, pipeline_output):
        conn = sqlite3.connect(pipeline_output["db_path"])
        tables = {
            row[0] for row in
            conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        conn.close()
        assert {"accounts", "contacts", "engagement_events", "opportunities"}.issubset(tables)

    def test_accounts_table_populated(self, pipeline_output):
        conn = sqlite3.connect(pipeline_output["db_path"])
        count = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        conn.close()
        assert count > 0

    def test_contacts_table_populated(self, pipeline_output):
        conn = sqlite3.connect(pipeline_output["db_path"])
        count = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
        conn.close()
        assert count > 0

    def test_events_table_populated(self, pipeline_output):
        conn = sqlite3.connect(pipeline_output["db_path"])
        count = conn.execute("SELECT COUNT(*) FROM engagement_events").fetchone()[0]
        conn.close()
        assert count > 0


class TestSignalEngine:
    def test_signals_dataframe_not_empty(self, pipeline_output):
        assert len(pipeline_output["signals_df"]) > 0

    def test_signals_has_required_columns(self, pipeline_output):
        df = pipeline_output["signals_df"]
        required = {
            "account_id", "engagement_score", "engagement_velocity",
            "recency_days", "content_depth", "channel_diversity",
            "multi_contact_engagement", "campaign_response_rate",
        }
        assert required.issubset(set(df.columns))

    def test_engagement_scores_non_negative(self, pipeline_output):
        df = pipeline_output["signals_df"]
        assert (df["engagement_score"] >= 0).all()

    def test_content_depth_between_0_and_1(self, pipeline_output):
        df = pipeline_output["signals_df"]
        valid = df["content_depth"].dropna()
        assert (valid >= 0).all() and (valid <= 1).all()


class TestSegmentBuilder:
    def test_segment_summary_not_empty(self, pipeline_output):
        assert len(pipeline_output["segment_summary"]) > 0

    def test_segment_members_table_exists(self, pipeline_output):
        conn = sqlite3.connect(pipeline_output["db_path"])
        count = conn.execute("SELECT COUNT(*) FROM segment_members").fetchone()[0]
        conn.close()
        assert count > 0

    def test_all_segments_opted_in(self, pipeline_output):
        conn = sqlite3.connect(pipeline_output["db_path"])
        df = pd.read_sql_query("""
            SELECT c.email_opt_in
            FROM segment_members sm
            JOIN contacts c ON sm.contact_id = c.contact_id
        """, conn)
        conn.close()
        assert (df["email_opt_in"] == 1).all()

    def test_no_null_emails_in_segments(self, pipeline_output):
        conn = sqlite3.connect(pipeline_output["db_path"])
        df = pd.read_sql_query("""
            SELECT c.email
            FROM segment_members sm
            JOIN contacts c ON sm.contact_id = c.contact_id
        """, conn)
        conn.close()
        assert df["email"].notna().all()


class TestDataQuality:
    def test_report_has_six_checks(self, pipeline_output):
        assert len(pipeline_output["dq_report"].results) == 6

    def test_score_in_valid_range(self, pipeline_output):
        score = pipeline_output["dq_report"].overall_score
        assert 0 <= score <= 100

    def test_report_as_dataframe(self, pipeline_output):
        df = pipeline_output["dq_report"].as_dataframe()
        assert isinstance(df, pd.DataFrame)
        assert set(df.columns).issuperset({"check_name", "status", "affected_records"})


class TestActivationExport:
    def test_sfmc_csv_created(self, pipeline_output):
        sfmc_path = Path(pipeline_output["activation"]["sfmc_csv"])
        assert sfmc_path.exists()
        assert sfmc_path.stat().st_size > 0

    def test_sfmc_csv_has_required_columns(self, pipeline_output):
        sfmc_path = Path(pipeline_output["activation"]["sfmc_csv"])
        df = pd.read_csv(sfmc_path)
        required = {
            "SubscriberKey", "EmailAddress", "SegmentName",
            "SegmentPriority", "AccountID", "SalesforceID",
            "ActivationDate", "ExpirationDate",
        }
        assert required.issubset(set(df.columns))

    def test_metadata_json_created(self, pipeline_output):
        json_path = Path(pipeline_output["activation"]["metadata_json"])
        assert json_path.exists()
        with open(json_path) as f:
            data = json.load(f)
        assert len(data) > 0

    def test_metadata_json_has_expected_fields(self, pipeline_output):
        json_path = Path(pipeline_output["activation"]["metadata_json"])
        with open(json_path) as f:
            data = json.load(f)
        for seg_name, meta in data.items():
            assert "record_count" in meta
            assert "avg_engagement_score" in meta
            assert "top_industries" in meta
            assert "recommended_channel" in meta


class TestOverlapAnalysis:
    def test_jaccard_matrix_symmetric(self, pipeline_output):
        if "jaccard_df" not in pipeline_output:
            pytest.skip("Not enough segments for overlap analysis")
        jdf = pipeline_output["jaccard_df"]
        assert (jdf.values == jdf.values.T).all()

    def test_jaccard_diagonal_is_one(self, pipeline_output):
        if "jaccard_df" not in pipeline_output:
            pytest.skip("Not enough segments for overlap analysis")
        jdf = pipeline_output["jaccard_df"]
        assert (jdf.values.diagonal() == 1.0).all()

    def test_jaccard_values_in_range(self, pipeline_output):
        if "jaccard_df" not in pipeline_output:
            pytest.skip("Not enough segments for overlap analysis")
        jdf = pipeline_output["jaccard_df"]
        assert (jdf.values >= 0).all() and (jdf.values <= 1).all()
