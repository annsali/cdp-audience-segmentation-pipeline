"""
create_notebooks.py
====================
Programmatically creates all 4 Jupyter notebooks (.ipynb) for the
CDP Audience Segmentation Pipeline portfolio.

Each notebook is written as a valid nbformat 4.4 JSON structure.
Run this script once; open the resulting .ipynb files in Jupyter or
VS Code and run all cells to produce output.

Usage:
    python create_notebooks.py
"""

import json
import textwrap
from pathlib import Path


# ---------------------------------------------------------------------------
# Notebook helpers
# ---------------------------------------------------------------------------

def new_notebook(nbformat_minor: int = 4) -> dict:
    """Return an empty nbformat 4.x notebook skeleton."""
    return {
        "nbformat": 4,
        "nbformat_minor": nbformat_minor,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.11.0",
            },
        },
        "cells": [],
    }


def md_cell(source: str) -> dict:
    """Return a markdown cell (leading indentation stripped)."""
    return {
        "cell_type": "markdown",
        "metadata": {},
        "source": textwrap.dedent(source).strip(),
    }


def code_cell(source: str) -> dict:
    """Return an un-executed code cell (leading indentation stripped)."""
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": textwrap.dedent(source).strip(),
    }


def save_notebook(nb: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(nb, f, indent=1, ensure_ascii=False)
    print(f"  Written: {path}")


# ---------------------------------------------------------------------------
# Notebook 1 — Data Exploration
# ---------------------------------------------------------------------------

def build_01_data_exploration() -> dict:
    nb = new_notebook()
    C = nb["cells"]

    C.append(md_cell(
        "# CDP Data Exploration\n"
        "**CDP Audience Segmentation Pipeline — Meta Data Scientist V Portfolio**\n\n"
        "This notebook provides a comprehensive exploration of the synthetic B2B Customer\n"
        "Data Platform (CDP) database. It covers:\n\n"
        "- Row counts and schema summary across all tables\n"
        "- Date-range coverage of engagement events\n"
        "- Account distribution by industry, company size, and region\n"
        "- Engagement event-type distribution and weighted scoring\n"
        "- Lead-status funnel\n"
        "- Data quality baseline (null counts per table)\n\n"
        "**Database:** `data/cdp_data.db` | **Scale:** 50k accounts · 150k contacts · 1M events"
    ))

    # ── 1. Setup ───────────────────────────────────────────────────────────────
    C.append(md_cell("## 1. Environment Setup"))

    C.append(code_cell(
        "import sys\n"
        "import os\n"
        "sys.path.insert(0, os.path.abspath('..'))\n\n"
        "import sqlite3\n"
        "import warnings\n"
        "warnings.filterwarnings('ignore')\n\n"
        "import pandas as pd\n"
        "import numpy as np\n"
        "import matplotlib.pyplot as plt\n"
        "import matplotlib.ticker as mticker\n"
        "import seaborn as sns\n\n"
        "from config import DB_PATH, VISUALS_DIR\n\n"
        "sns.set_style('whitegrid')\n"
        "pd.set_option('display.max_columns', 30)\n"
        "pd.set_option('display.float_format', '{:,.2f}'.format)\n\n"
        "print(f'Database path : {DB_PATH}')\n"
        "print(f'Visuals dir   : {VISUALS_DIR}')\n"
        "print(f'DB exists     : {DB_PATH.exists()}')\n"
    ))

    # ── 2. Row Counts ──────────────────────────────────────────────────────────
    C.append(md_cell("## 2. Table Row Counts & Schema Summary"))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n\n"
        "tables_df = pd.read_sql_query(\n"
        "    \"SELECT name FROM sqlite_master WHERE type='table' ORDER BY name\",\n"
        "    conn\n"
        ")\n"
        "table_names = tables_df['name'].tolist()\n\n"
        "rows = []\n"
        "for tbl in table_names:\n"
        "    count = pd.read_sql_query(f'SELECT COUNT(*) AS cnt FROM {tbl}', conn)['cnt'].iloc[0]\n"
        "    col_info = pd.read_sql_query(f'PRAGMA table_info({tbl})', conn)\n"
        "    rows.append({\n"
        "        'Table': tbl,\n"
        "        'Row Count': f'{count:,}',\n"
        "        'Columns': len(col_info),\n"
        "        'Column Names': ', '.join(col_info['name'].tolist()[:8])\n"
        "                        + (' ...' if len(col_info) > 8 else ''),\n"
        "    })\n\n"
        "schema_df = pd.DataFrame(rows)\n"
        "print('=' * 70)\n"
        "print('CDP DATABASE — TABLE SUMMARY')\n"
        "print('=' * 70)\n"
        "display(schema_df.style.set_properties(**{'text-align': 'left'}))\n\n"
        "conn.close()\n"
    ))

    # ── 3. Date Ranges ─────────────────────────────────────────────────────────
    C.append(md_cell("## 3. Date Range Coverage"))

    date_range_code = (
        "conn = sqlite3.connect(DB_PATH)\n\n"
        "date_queries = {\n"
        "    'engagement_events': (\n"
        "        'SELECT MIN(event_timestamp) AS earliest,'\n"
        "        ' MAX(event_timestamp) AS latest,'\n"
        "        ' COUNT(DISTINCT DATE(event_timestamp)) AS active_days'\n"
        "        ' FROM engagement_events'\n"
        "    ),\n"
        "    'accounts': (\n"
        "        'SELECT MIN(account_created_date) AS earliest,'\n"
        "        ' MAX(account_created_date) AS latest,'\n"
        "        ' COUNT(*) AS total_accounts'\n"
        "        ' FROM accounts'\n"
        "    ),\n"
        "    'opportunities': (\n"
        "        'SELECT MIN(created_date) AS earliest,'\n"
        "        ' MAX(created_date) AS latest,'\n"
        "        ' COUNT(*) AS total_opps'\n"
        "        ' FROM opportunities'\n"
        "    ),\n"
        "}\n\n"
        "for tbl, sql in date_queries.items():\n"
        "    df = pd.read_sql_query(sql, conn)\n"
        "    print(f'\\n[{tbl}]')\n"
        "    print(df.to_string(index=False))\n\n"
        "conn.close()\n"
    )
    C.append(code_cell(date_range_code))

    # ── 4. Industry / Size / Region ────────────────────────────────────────────
    C.append(md_cell("## 4. Account Distributions — Industry, Company Size, Region"))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n\n"
        "industry_df = pd.read_sql_query(\n"
        "    'SELECT industry, COUNT(*) AS accounts FROM accounts'\n"
        "    ' GROUP BY industry ORDER BY accounts DESC', conn)\n"
        "size_df = pd.read_sql_query(\n"
        "    'SELECT company_size, COUNT(*) AS accounts FROM accounts'\n"
        "    ' GROUP BY company_size ORDER BY accounts DESC', conn)\n"
        "region_df = pd.read_sql_query(\n"
        "    'SELECT region, COUNT(*) AS accounts FROM accounts'\n"
        "    ' GROUP BY region ORDER BY accounts DESC', conn)\n"
        "conn.close()\n\n"
        "palette_ind  = sns.color_palette('Blues_d', len(industry_df))\n"
        "palette_size = sns.color_palette('Oranges_d', len(size_df))\n"
        "palette_reg  = sns.color_palette('Greens_d', len(region_df))\n\n"
        "fig, axes = plt.subplots(1, 3, figsize=(17, 5))\n"
        "fig.suptitle('Account Distribution Across Key Dimensions',\n"
        "             fontsize=14, fontweight='bold', y=1.02)\n\n"
        "# Industry\n"
        "axes[0].barh(industry_df['industry'], industry_df['accounts'],\n"
        "             color=palette_ind, edgecolor='white')\n"
        "for bar in axes[0].patches:\n"
        "    axes[0].text(bar.get_width() + 100, bar.get_y() + bar.get_height() / 2,\n"
        "                 f'{bar.get_width():,.0f}', va='center', fontsize=9)\n"
        "axes[0].set_title('By Industry', fontweight='bold')\n"
        "axes[0].set_xlabel('Accounts')\n"
        "axes[0].invert_yaxis()\n"
        "axes[0].spines[['top', 'right']].set_visible(False)\n\n"
        "# Company Size\n"
        "axes[1].bar(size_df['company_size'], size_df['accounts'],\n"
        "            color=palette_size, edgecolor='white')\n"
        "for bar in axes[1].patches:\n"
        "    axes[1].text(bar.get_x() + bar.get_width() / 2,\n"
        "                 bar.get_height() + 100,\n"
        "                 f'{bar.get_height():,.0f}', ha='center', fontsize=9)\n"
        "axes[1].set_title('By Company Size', fontweight='bold')\n"
        "axes[1].set_ylabel('Accounts')\n"
        "axes[1].spines[['top', 'right']].set_visible(False)\n\n"
        "# Region\n"
        "axes[2].bar(region_df['region'], region_df['accounts'],\n"
        "            color=palette_reg, edgecolor='white')\n"
        "for bar in axes[2].patches:\n"
        "    axes[2].text(bar.get_x() + bar.get_width() / 2,\n"
        "                 bar.get_height() + 100,\n"
        "                 f'{bar.get_height():,.0f}', ha='center', fontsize=9)\n"
        "axes[2].set_title('By Region', fontweight='bold')\n"
        "axes[2].set_ylabel('Accounts')\n"
        "axes[2].spines[['top', 'right']].set_visible(False)\n\n"
        "plt.tight_layout()\n"
        "out = VISUALS_DIR / '01_account_distributions.png'\n"
        "plt.savefig(out, dpi=150, bbox_inches='tight')\n"
        "plt.show()\n"
        "print(f'Saved: {out}')\n"
    ))

    # ── 5. Event Type Distribution ─────────────────────────────────────────────
    C.append(md_cell("## 5. Engagement Event-Type Distribution"))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n"
        "event_df = pd.read_sql_query(\n"
        "    'SELECT event_type, COUNT(*) AS event_count,'\n"
        "    ' ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM engagement_events), 2) AS pct'\n"
        "    ' FROM engagement_events GROUP BY event_type ORDER BY event_count DESC',\n"
        "    conn)\n"
        "conn.close()\n\n"
        "SCORE_MAP = {\n"
        "    'email_open': 1, 'email_click': 3, 'webinar_register': 3,\n"
        "    'webinar_attend': 8, 'content_download': 5, 'page_view': 1,\n"
        "    'demo_request': 15, 'trial_signup': 20, 'ad_click': 2, 'form_submit': 5,\n"
        "}\n"
        "event_df['score_weight']    = event_df['event_type'].map(SCORE_MAP)\n"
        "event_df['weighted_volume'] = event_df['event_count'] * event_df['score_weight']\n\n"
        "fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5))\n"
        "fig.suptitle('Engagement Events — Volume & Weighted Impact',\n"
        "             fontsize=13, fontweight='bold')\n"
        "colors = sns.color_palette('tab10', len(event_df))\n\n"
        "bars = ax1.barh(event_df['event_type'], event_df['event_count'],\n"
        "                color=colors, edgecolor='white')\n"
        "for bar in bars:\n"
        "    ax1.text(bar.get_width() + 2000, bar.get_y() + bar.get_height() / 2,\n"
        "             f'{bar.get_width():,.0f}', va='center', fontsize=8)\n"
        "ax1.set_title('Raw Event Count', fontweight='bold')\n"
        "ax1.set_xlabel('Count')\n"
        "ax1.invert_yaxis()\n"
        "ax1.spines[['top', 'right']].set_visible(False)\n\n"
        "sorted_df = event_df.sort_values('weighted_volume', ascending=True)\n"
        "bars2 = ax2.barh(sorted_df['event_type'], sorted_df['weighted_volume'],\n"
        "                 color=colors[::-1], edgecolor='white')\n"
        "for bar in bars2:\n"
        "    ax2.text(bar.get_width() + 2000, bar.get_y() + bar.get_height() / 2,\n"
        "             f'{bar.get_width():,.0f}', va='center', fontsize=8)\n"
        "ax2.set_title('Weighted Engagement Volume (count x score)', fontweight='bold')\n"
        "ax2.set_xlabel('Weighted Volume')\n"
        "ax2.spines[['top', 'right']].set_visible(False)\n\n"
        "plt.tight_layout()\n"
        "out = VISUALS_DIR / '01_event_type_distribution.png'\n"
        "plt.savefig(out, dpi=150, bbox_inches='tight')\n"
        "plt.show()\n"
        "print(f'Saved: {out}')\n"
        "print('\\nEvent breakdown:')\n"
        "display(event_df[['event_type', 'event_count', 'pct', 'score_weight', 'weighted_volume']]\n"
        "        .style.background_gradient(subset=['weighted_volume'], cmap='YlOrRd'))\n"
    ))

    # ── 6. Lead Status Funnel ──────────────────────────────────────────────────
    C.append(md_cell("## 6. Lead Status Funnel"))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n"
        "funnel_df = pd.read_sql_query(\n"
        "    'SELECT lead_status, COUNT(*) AS contacts,'\n"
        "    ' ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM contacts), 2) AS pct_of_total'\n"
        "    ' FROM contacts GROUP BY lead_status',\n"
        "    conn)\n"
        "conn.close()\n\n"
        "stage_order = ['New', 'MQL', 'SQL', 'SAL', 'Opportunity', 'Customer', 'Churned']\n"
        "funnel_df['sort_key'] = funnel_df['lead_status'].map(\n"
        "    {s: i for i, s in enumerate(stage_order)}\n"
        ")\n"
        "funnel_df = funnel_df.sort_values('sort_key')\n\n"
        "fig, ax = plt.subplots(figsize=(12, 5))\n"
        "palette = sns.color_palette('RdYlGn_r', len(funnel_df))\n"
        "bars = ax.bar(funnel_df['lead_status'], funnel_df['contacts'],\n"
        "              color=palette, edgecolor='white', width=0.6)\n\n"
        "for bar, pct in zip(bars, funnel_df['pct_of_total']):\n"
        "    ax.text(bar.get_x() + bar.get_width() / 2,\n"
        "            bar.get_height() + 150,\n"
        "            f'{bar.get_height():,}\\n({pct:.1f}%)',\n"
        "            ha='center', va='bottom', fontsize=9)\n\n"
        "ax.set_title('Lead Status Funnel — Contact Distribution',\n"
        "             fontsize=13, fontweight='bold')\n"
        "ax.set_xlabel('Lead Status Stage')\n"
        "ax.set_ylabel('Number of Contacts')\n"
        "ax.spines[['top', 'right']].set_visible(False)\n"
        "ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{x:,.0f}'))\n\n"
        "plt.tight_layout()\n"
        "out = VISUALS_DIR / '01_lead_status_funnel.png'\n"
        "plt.savefig(out, dpi=150, bbox_inches='tight')\n"
        "plt.show()\n"
        "print(f'Saved: {out}')\n"
    ))

    # ── 7. DQ Baseline ─────────────────────────────────────────────────────────
    C.append(md_cell("## 7. Data Quality Baseline — Null Counts per Table"))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n\n"
        "dq_rows = []\n"
        "for tbl in ['accounts', 'contacts', 'engagement_events', 'opportunities', 'campaigns']:\n"
        "    col_info = pd.read_sql_query(f'PRAGMA table_info({tbl})', conn)\n"
        "    total = pd.read_sql_query(f'SELECT COUNT(*) AS n FROM {tbl}', conn)['n'].iloc[0]\n"
        "    for _, col_row in col_info.iterrows():\n"
        "        col = col_row['name']\n"
        "        null_count = pd.read_sql_query(\n"
        "            f'SELECT COUNT(*) AS n FROM {tbl} WHERE [{col}] IS NULL', conn\n"
        "        )['n'].iloc[0]\n"
        "        if null_count > 0:\n"
        "            dq_rows.append({\n"
        "                'Table': tbl, 'Column': col,\n"
        "                'Null Count': null_count, 'Total Rows': total,\n"
        "                'Null %': round(null_count / total * 100, 2),\n"
        "            })\n\n"
        "conn.close()\n\n"
        "if dq_rows:\n"
        "    dq_df = pd.DataFrame(dq_rows).sort_values(\n"
        "        ['Table', 'Null %'], ascending=[True, False]\n"
        "    )\n"
        "    print(f'Columns with NULLs: {len(dq_df)}')\n"
        "    display(\n"
        "        dq_df.style\n"
        "             .background_gradient(subset=['Null %'], cmap='Reds', vmin=0, vmax=20)\n"
        "             .format({'Null Count': '{:,}', 'Total Rows': '{:,}', 'Null %': '{:.2f}%'})\n"
        "    )\n"
        "else:\n"
        "    print('No NULL values found across core tables — data is complete.')\n"
    ))

    C.append(md_cell(
        "## Summary\n\n"
        "| Dimension | Finding |\n"
        "|---|---|\n"
        "| **Scale** | 50k accounts, 150k contacts, 1M engagement events |\n"
        "| **Top Industry** | Technology (28% of accounts) |\n"
        "| **Size Split** | SMB 50% / Mid-Market 35% / Enterprise 15% |\n"
        "| **Top Region** | NA (45%) |\n"
        "| **Highest-Value Event** | trial_signup (score=20), demo_request (score=15) |\n"
        "| **Funnel Health** | Standard distribution; Customer + Opportunity stages well-populated |\n\n"
        "> **Next:** `02_signal_identification.ipynb` — feature engineering and signal percentile thresholds."
    ))

    return nb


# ---------------------------------------------------------------------------
# Notebook 2 — Signal Identification
# ---------------------------------------------------------------------------

def build_02_signal_identification() -> dict:
    nb = new_notebook()
    C = nb["cells"]

    C.append(md_cell(
        "# Signal Identification & Feature Engineering\n"
        "**CDP Audience Segmentation Pipeline — Meta Data Scientist V Portfolio**\n\n"
        "This notebook documents the **Signal Identification Engine** — the SQL-based\n"
        "feature engineering layer that computes 14 behavioral signals per account.\n"
        "The pattern mirrors how **Salesforce Data Cloud Calculated Insights** work\n"
        "in a production CDP.\n\n"
        "| Signal | Description |\n"
        "|---|---|\n"
        "| `engagement_score` | Weighted event score over 90-day window |\n"
        "| `engagement_velocity` | Current-30d / Prior-30d score ratio |\n"
        "| `recency_days` | Days since last touch |\n"
        "| `content_depth` | Fraction of high-value events (demo/trial/webinar) |\n"
        "| `channel_diversity` | Distinct channels engaged in 90d |\n"
        "| `multi_contact_engagement` | Distinct contacts active in 90d |\n"
        "| `campaign_response_rate` | Campaigns responded / total exposed |"
    ))

    # ── 1. Setup ───────────────────────────────────────────────────────────────
    C.append(md_cell("## 1. Environment Setup"))

    C.append(code_cell(
        "import sys\n"
        "import os\n"
        "sys.path.insert(0, os.path.abspath('..'))\n\n"
        "import sqlite3\n"
        "import warnings\n"
        "warnings.filterwarnings('ignore')\n\n"
        "import pandas as pd\n"
        "import numpy as np\n"
        "import matplotlib.pyplot as plt\n"
        "import seaborn as sns\n\n"
        "from config import DB_PATH, VISUALS_DIR\n\n"
        "sns.set_style('whitegrid')\n"
        "pd.set_option('display.max_columns', 30)\n"
        "pd.set_option('display.float_format', '{:.4f}'.format)\n\n"
        "print(f'DB path: {DB_PATH} — exists: {DB_PATH.exists()}')\n"
    ))

    # ── 2. Signal SQL ──────────────────────────────────────────────────────────
    C.append(md_cell(
        "## 2. Signal Engine SQL\n\n"
        "The query runs against `engagement_events`, `accounts`, and `opportunities`\n"
        "to compute all 14 signals in a single SQL pass. CTEs are composed sequentially\n"
        "so each stage can be inspected and validated independently.\n\n"
        "```sql\n"
        "-- Account Signal Engine (key CTEs shown)\n"
        "-- Windows: 30-day and 90-day lookback from reference date 2026-03-28\n\n"
        "WITH\n"
        "events_90d AS (\n"
        "    SELECT account_id, contact_id, event_type, channel, campaign_id,\n"
        "           CASE event_type\n"
        "               WHEN 'trial_signup'    THEN 20\n"
        "               WHEN 'demo_request'    THEN 15\n"
        "               WHEN 'webinar_attend'  THEN  8\n"
        "               WHEN 'content_download' THEN 5\n"
        "               WHEN 'email_click'     THEN  3\n"
        "               WHEN 'page_view'       THEN  1\n"
        "               ...                            -- full scoring table in signal_engine.py\n"
        "           END AS event_score,\n"
        "           julianday('2026-03-28') - julianday(event_timestamp) AS days_ago\n"
        "    FROM engagement_events\n"
        "    WHERE event_timestamp >= date('2026-03-28', '-90 days')\n"
        "),\n\n"
        "agg_90d AS (\n"
        "    SELECT account_id,\n"
        "           SUM(event_score)              AS engagement_score,\n"
        "           COUNT(DISTINCT contact_id)    AS multi_contact_engagement,\n"
        "           COUNT(DISTINCT channel)       AS channel_diversity,\n"
        "           SUM(is_high_value)/COUNT(*)   AS content_depth,\n"
        "           MIN(days_ago)                 AS recency_days\n"
        "    FROM events_90d GROUP BY account_id\n"
        "),\n\n"
        "-- velocity = current_30d_score / prior_30d_score\n"
        "-- > 1.5 -> Accelerating  |  < 0.5 -> At-Risk  |  NULL -> new activation\n\n"
        "...\n\n"
        "SELECT am.account_id, am.company_size, am.industry,\n"
        "       COALESCE(a90.engagement_score, 0)     AS engagement_score,\n"
        "       a30.score_30d / NULLIF(apr.score_prior, 0) AS engagement_velocity,\n"
        "       a90.recency_days, a90.content_depth, a90.channel_diversity, ...\n"
        "FROM acct_meta am\n"
        "LEFT JOIN agg_90d a90 ON am.account_id = a90.account_id ...\n"
        "```"
    ))

    # ── 3. Load Signals ────────────────────────────────────────────────────────
    C.append(md_cell("## 3. Load Materialized Signal Table"))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n"
        "signals = pd.read_sql_query('SELECT * FROM account_signals', conn)\n"
        "conn.close()\n\n"
        "print(f'account_signals shape: {signals.shape}')\n"
        "print(f'\\nColumns: {signals.columns.tolist()}')\n"
        "print(f'\\nBasic stats:')\n"
        "display(signals[[\n"
        "    'engagement_score', 'engagement_velocity', 'recency_days',\n"
        "    'content_depth', 'channel_diversity', 'multi_contact_engagement',\n"
        "    'campaign_response_rate',\n"
        "]].describe().round(3))\n"
    ))

    # ── 4. Distributions ──────────────────────────────────────────────────────
    C.append(md_cell("## 4. Signal Distributions"))

    C.append(code_cell(
        "plot_signals = {\n"
        "    'engagement_score':  'Engagement Score (90d weighted sum)',\n"
        "    'recency_days':      'Recency — Days Since Last Touch',\n"
        "    'content_depth':     'Content Depth (high-value event fraction)',\n"
        "    'channel_diversity': 'Channel Diversity (distinct channels)',\n"
        "}\n\n"
        "fig, axes = plt.subplots(2, 2, figsize=(14, 9))\n"
        "fig.suptitle('Account Signal Distributions', fontsize=14, fontweight='bold')\n"
        "palette = ['#1f77b4', '#ff7f0e', '#2ca02c', '#9467bd']\n\n"
        "for ax, (col, title), color in zip(axes.flat, plot_signals.items(), palette):\n"
        "    data = signals[col].dropna()\n"
        "    upper = data.quantile(0.99)\n"
        "    data_clipped = data[data <= upper]\n"
        "    ax.hist(data_clipped, bins=50, color=color, alpha=0.75, edgecolor='white')\n"
        "    for pct, ls in [(50, '--'), (80, '-')]:\n"
        "        val = data.quantile(pct / 100)\n"
        "        ax.axvline(val, color='red', linestyle=ls, linewidth=1.2,\n"
        "                   label=f'P{pct}={val:.1f}')\n"
        "    ax.set_title(title, fontweight='bold', fontsize=10)\n"
        "    ax.set_ylabel('Accounts')\n"
        "    ax.legend(fontsize=8)\n"
        "    ax.spines[['top', 'right']].set_visible(False)\n\n"
        "plt.tight_layout()\n"
        "out = VISUALS_DIR / '02_signal_distributions.png'\n"
        "plt.savefig(out, dpi=150, bbox_inches='tight')\n"
        "plt.show()\n"
        "print(f'Saved: {out}')\n"
    ))

    # ── 5. Correlation Heatmap ─────────────────────────────────────────────────
    C.append(md_cell("## 5. Signal Correlation Matrix"))

    C.append(code_cell(
        "corr_cols = [\n"
        "    'engagement_score', 'engagement_velocity', 'recency_days',\n"
        "    'content_depth', 'channel_diversity', 'multi_contact_engagement',\n"
        "    'campaign_response_rate', 'frequency_90d', 'frequency_30d',\n"
        "]\n\n"
        "corr_df = signals[corr_cols].dropna().corr()\n\n"
        "fig, ax = plt.subplots(figsize=(11, 8))\n"
        "mask = np.triu(np.ones_like(corr_df, dtype=bool), k=1)\n\n"
        "sns.heatmap(\n"
        "    corr_df, annot=True, fmt='.2f', cmap='coolwarm',\n"
        "    center=0, vmin=-1, vmax=1, mask=mask,\n"
        "    linewidths=0.5, linecolor='white', ax=ax,\n"
        "    annot_kws={'size': 9},\n"
        "    cbar_kws={'label': 'Pearson r'},\n"
        ")\n"
        "ax.set_title('Signal Correlation Matrix', fontsize=13, fontweight='bold')\n"
        "ax.tick_params(axis='x', rotation=35, labelsize=9)\n"
        "ax.tick_params(axis='y', rotation=0, labelsize=9)\n\n"
        "plt.tight_layout()\n"
        "out = VISUALS_DIR / '02_signal_correlation.png'\n"
        "plt.savefig(out, dpi=150, bbox_inches='tight')\n"
        "plt.show()\n"
        "print(f'Saved: {out}')\n\n"
        "pairs = (\n"
        "    corr_df.where(np.tril(np.ones(corr_df.shape), k=-1).astype(bool))\n"
        "           .stack().reset_index()\n"
        ")\n"
        "pairs.columns = ['Signal A', 'Signal B', 'Pearson r']\n"
        "pairs['abs_r'] = pairs['Pearson r'].abs()\n"
        "print('\\nTop 8 signal correlations:')\n"
        "display(pairs.sort_values('abs_r', ascending=False).head(8)\n"
        "             .drop(columns='abs_r')\n"
        "             .style.background_gradient(\n"
        "                 subset=['Pearson r'], cmap='coolwarm', vmin=-1, vmax=1))\n"
    ))

    # ── 6. Percentile Thresholds ───────────────────────────────────────────────
    C.append(md_cell("## 6. Percentile Thresholds — Segment Boundary Reference"))

    C.append(code_cell(
        "from src.signal_engine import get_signal_percentiles\n\n"
        "pct_dict = get_signal_percentiles(signals)\n\n"
        "pct_rows = []\n"
        "for signal, pcts in pct_dict.items():\n"
        "    pct_rows.append({\n"
        "        'Signal':       signal,\n"
        "        'P30':          round(pcts['p30'], 3),\n"
        "        'P50 (Median)': round(pcts['p50'], 3),\n"
        "        'P80':          round(pcts['p80'], 3),\n"
        "        'P90':          round(pcts['p90'], 3),\n"
        "    })\n\n"
        "pct_df = pd.DataFrame(pct_rows)\n"
        "print('Segment boundary thresholds (used by segment_builder.py):')\n"
        "display(\n"
        "    pct_df.style\n"
        "          .background_gradient(subset=['P80', 'P90'], cmap='Blues')\n"
        "          .set_caption('Signal percentile thresholds — reference date 2026-03-28')\n"
        ")\n"
    ))

    # ── 7. Velocity Deep-Dive ─────────────────────────────────────────────────
    C.append(md_cell("## 7. Engagement Velocity Deep-Dive"))

    C.append(code_cell(
        "def classify_velocity(v):\n"
        "    if v >= 2.0:  return 'Surge (>=2x)'\n"
        "    if v >= 1.5:  return 'Accelerating (1.5x-2x)'\n"
        "    if v >= 1.0:  return 'Growing (1x-1.5x)'\n"
        "    if v >= 0.5:  return 'Stable (0.5x-1x)'\n"
        "    return 'Decelerating (<0.5x)'\n\n"
        "signals['velocity_bucket'] = signals['engagement_velocity'].apply(\n"
        "    lambda v: classify_velocity(v) if pd.notna(v) else 'No Prior Data'\n"
        ")\n\n"
        "bucket_order = [\n"
        "    'Surge (>=2x)', 'Accelerating (1.5x-2x)', 'Growing (1x-1.5x)',\n"
        "    'Stable (0.5x-1x)', 'Decelerating (<0.5x)', 'No Prior Data',\n"
        "]\n"
        "bucket_counts = (\n"
        "    signals['velocity_bucket'].value_counts()\n"
        "    .reindex(bucket_order).reset_index()\n"
        ")\n"
        "bucket_counts.columns = ['Velocity Bucket', 'Accounts']\n"
        "bucket_counts['Pct'] = (bucket_counts['Accounts'] / len(signals) * 100).round(1)\n\n"
        "pal = ['#1a9641', '#a6d96a', '#ffffbf', '#fdae61', '#d7191c', '#bdbdbd']\n"
        "fig, ax = plt.subplots(figsize=(11, 5))\n"
        "bars = ax.barh(bucket_counts['Velocity Bucket'], bucket_counts['Accounts'],\n"
        "               color=pal, edgecolor='white')\n"
        "for bar, pct in zip(bars, bucket_counts['Pct']):\n"
        "    ax.text(bar.get_width() + 30, bar.get_y() + bar.get_height() / 2,\n"
        "            f'{bar.get_width():,}  ({pct}%)', va='center', fontsize=9)\n\n"
        "ax.set_title('Account Distribution by Engagement Velocity',\n"
        "             fontsize=12, fontweight='bold')\n"
        "ax.set_xlabel('Accounts')\n"
        "ax.invert_yaxis()\n"
        "ax.spines[['top', 'right']].set_visible(False)\n\n"
        "plt.tight_layout()\n"
        "out = VISUALS_DIR / '02_velocity_distribution.png'\n"
        "plt.savefig(out, dpi=150, bbox_inches='tight')\n"
        "plt.show()\n"
        "print(f'Saved: {out}')\n\n"
        "display(bucket_counts)\n"
    ))

    C.append(md_cell(
        "## Summary\n\n"
        "| Signal | Segmentation Role |\n"
        "|---|---|\n"
        "| `engagement_score > P80` | High-Intent primary gate |\n"
        "| `engagement_velocity > 1.5` | Accelerating Accounts qualifier |\n"
        "| `recency_days BETWEEN 30-90` | Re-Engagement Targets window |\n"
        "| `content_depth > 0.30` | Intent depth qualifier |\n"
        "| `channel_diversity >= 3` | Multi-Stakeholder gate |\n"
        "| `multi_contact_engagement >= 3` | Buying committee signal |\n\n"
        "> **Next:** `03_segment_analysis.ipynb` — audience segments built from these signals."
    ))

    return nb


# ---------------------------------------------------------------------------
# Notebook 3 — Segment Analysis
# ---------------------------------------------------------------------------

def build_03_segment_analysis() -> dict:
    nb = new_notebook()
    C = nb["cells"]

    C.append(md_cell(
        "# Audience Segment Analysis\n"
        "**CDP Audience Segmentation Pipeline — Meta Data Scientist V Portfolio**\n\n"
        "This notebook analyzes the **8 audience segments** built by `segment_builder.py`.\n"
        "Each segment is defined by SQL criteria applied to `account_signals`.\n\n"
        "| Priority | Segment | Use Case |\n"
        "|---|---|---|\n"
        "| 1 | High-Intent Accounts | Immediate sales handoff |\n"
        "| 2 | Accelerating Accounts | Velocity-driven outreach |\n"
        "| 1 | Multi-Stakeholder Ready | ABM buying-committee campaigns |\n"
        "| 3 | Re-Engagement Targets | Win-back nurture |\n"
        "| 4 | New Prospect Nurture | Top-of-funnel education |\n"
        "| 2 | Enterprise Expansion | Upsell / cross-sell |\n"
        "| 1 | At-Risk Accounts | Retention campaigns |\n"
        "| 5 | Campaign Non-Responders | Suppress / channel-switch |"
    ))

    # ── 1. Setup ───────────────────────────────────────────────────────────────
    C.append(md_cell("## 1. Environment Setup"))

    C.append(code_cell(
        "import sys\n"
        "import os\n"
        "sys.path.insert(0, os.path.abspath('..'))\n\n"
        "import sqlite3\n"
        "import warnings\n"
        "warnings.filterwarnings('ignore')\n\n"
        "import pandas as pd\n"
        "import numpy as np\n"
        "import matplotlib.pyplot as plt\n"
        "import matplotlib.image as mpimg\n"
        "import seaborn as sns\n\n"
        "from config import DB_PATH, VISUALS_DIR, OUTPUTS_DIR\n\n"
        "sns.set_style('whitegrid')\n"
        "pd.set_option('display.max_columns', 30)\n"
        "pd.set_option('display.float_format', '{:,.2f}'.format)\n\n"
        "print(f'DB path: {DB_PATH} — exists: {DB_PATH.exists()}')\n"
    ))

    # ── 2. Load Data ───────────────────────────────────────────────────────────
    C.append(md_cell("## 2. Load Segment Members & Signals"))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n"
        "segments = pd.read_sql_query('SELECT * FROM segment_members', conn)\n"
        "signals  = pd.read_sql_query('SELECT * FROM account_signals', conn)\n"
        "conn.close()\n\n"
        "print(f'segment_members : {segments.shape[0]:,} rows  |  '\n"
        "      f'{segments[\"account_id\"].nunique():,} unique accounts')\n"
        "print(f'account_signals : {signals.shape[0]:,} rows')\n"
        "print('\\nSegments present:')\n"
        "display(\n"
        "    segments.groupby('segment_name')\n"
        "            .agg(\n"
        "                unique_accounts=('account_id', 'nunique'),\n"
        "                unique_contacts=('contact_id', 'nunique'),\n"
        "                priority=('segment_priority', 'first'),\n"
        "            )\n"
        "            .sort_values('unique_accounts', ascending=False)\n"
        "            .style.background_gradient(subset=['unique_accounts'], cmap='Blues')\n"
        ")\n"
    ))

    # ── 3. Segment Sizes Bar Chart ─────────────────────────────────────────────
    C.append(md_cell("## 3. Segment Sizes — Unique Accounts"))

    C.append(code_cell(
        "seg_sizes = (\n"
        "    segments.groupby('segment_name')['account_id']\n"
        "            .nunique().sort_values()\n"
        ")\n\n"
        "palette = sns.color_palette('tab10', len(seg_sizes))\n"
        "fig, ax = plt.subplots(figsize=(11, 6))\n"
        "bars = ax.barh(seg_sizes.index, seg_sizes.values,\n"
        "               color=palette, edgecolor='white', alpha=0.88)\n\n"
        "for bar, val in zip(bars, seg_sizes.values):\n"
        "    ax.text(bar.get_width() + 30, bar.get_y() + bar.get_height() / 2,\n"
        "            f'{val:,}', va='center', fontsize=10, fontweight='bold')\n\n"
        "total_unique = segments['account_id'].nunique()\n"
        "ax.set_title(\n"
        "    f'Audience Segment Sizes (Unique Accounts)  —  {total_unique:,} total',\n"
        "    fontsize=13, fontweight='bold'\n"
        ")\n"
        "ax.set_xlabel('Unique Accounts')\n"
        "ax.spines[['top', 'right']].set_visible(False)\n\n"
        "plt.tight_layout()\n"
        "out = VISUALS_DIR / '03_segment_sizes.png'\n"
        "plt.savefig(out, dpi=150, bbox_inches='tight')\n"
        "plt.show()\n"
        "print(f'Saved: {out}')\n"
    ))

    # ── 4. Segment Profile Cards ───────────────────────────────────────────────
    C.append(md_cell("## 4. Segment Profile Cards"))

    C.append(code_cell(
        "merged = segments.merge(\n"
        "    signals[[\n"
        "        'account_id', 'engagement_score', 'engagement_velocity',\n"
        "        'recency_days', 'content_depth', 'channel_diversity',\n"
        "        'multi_contact_engagement',\n"
        "    ]],\n"
        "    on='account_id', how='left',\n"
        ")\n\n"
        "profile = (\n"
        "    merged.groupby('segment_name')\n"
        "          .agg(\n"
        "              unique_accounts=('account_id', 'nunique'),\n"
        "              unique_contacts=('contact_id', 'nunique'),\n"
        "              priority=('segment_priority', 'first'),\n"
        "              avg_engagement_score=('engagement_score', 'mean'),\n"
        "              avg_velocity=('engagement_velocity', 'mean'),\n"
        "              avg_recency_days=('recency_days', 'mean'),\n"
        "              avg_content_depth=('content_depth', 'mean'),\n"
        "              avg_channel_diversity=('channel_diversity', 'mean'),\n"
        "          )\n"
        "          .sort_values('unique_accounts', ascending=False)\n"
        "          .reset_index()\n"
        ")\n\n"
        "print('Segment Profile Summary:')\n"
        "display(\n"
        "    profile.style\n"
        "           .background_gradient(subset=['avg_engagement_score'], cmap='Blues')\n"
        "           .background_gradient(subset=['avg_velocity'], cmap='Greens')\n"
        "           .background_gradient(subset=['avg_recency_days'], cmap='Reds_r')\n"
        "           .format({\n"
        "               'unique_accounts':       '{:,}',\n"
        "               'unique_contacts':       '{:,}',\n"
        "               'avg_engagement_score':  '{:.1f}',\n"
        "               'avg_velocity':          '{:.3f}',\n"
        "               'avg_recency_days':      '{:.1f}',\n"
        "               'avg_content_depth':     '{:.4f}',\n"
        "               'avg_channel_diversity': '{:.2f}',\n"
        "           })\n"
        "           .set_caption('Segment profiles — averages over all member accounts')\n"
        ")\n"
    ))

    # ── 5. Industry Mix ────────────────────────────────────────────────────────
    C.append(md_cell("## 5. Industry Mix per Segment"))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n"
        "seg_industry = pd.read_sql_query(\n"
        "    'SELECT sm.segment_name, a.industry,'\n"
        "    ' COUNT(DISTINCT sm.account_id) AS accounts'\n"
        "    ' FROM segment_members sm'\n"
        "    ' JOIN accounts a ON sm.account_id = a.account_id'\n"
        "    ' GROUP BY sm.segment_name, a.industry',\n"
        "    conn)\n"
        "conn.close()\n\n"
        "pivot = seg_industry.pivot_table(\n"
        "    index='segment_name', columns='industry',\n"
        "    values='accounts', fill_value=0\n"
        ")\n"
        "pivot_pct = pivot.div(pivot.sum(axis=1), axis=0) * 100\n\n"
        "fig, ax = plt.subplots(figsize=(14, 6))\n"
        "pivot_pct.plot(kind='bar', stacked=True, ax=ax,\n"
        "               colormap='tab10', edgecolor='white', width=0.7)\n"
        "ax.set_title('Industry Mix per Audience Segment (%)',\n"
        "             fontsize=12, fontweight='bold')\n"
        "ax.set_xlabel('')\n"
        "ax.set_ylabel('% of Unique Accounts')\n"
        "ax.tick_params(axis='x', rotation=30, labelsize=9)\n"
        "ax.legend(title='Industry', bbox_to_anchor=(1.01, 1),\n"
        "          loc='upper left', fontsize=8)\n"
        "ax.spines[['top', 'right']].set_visible(False)\n\n"
        "plt.tight_layout()\n"
        "out = VISUALS_DIR / '03_segment_industry_mix.png'\n"
        "plt.savefig(out, dpi=150, bbox_inches='tight')\n"
        "plt.show()\n"
        "print(f'Saved: {out}')\n"
    ))

    # ── 6. Overlap Heatmap ─────────────────────────────────────────────────────
    C.append(md_cell(
        "## 6. Segment Overlap Heatmap (Jaccard Similarity)\n\n"
        "The heatmap below was generated by `src/overlap_analysis.py` and saved to `visuals/`.\n"
        "Jaccard similarity measures shared accounts between any two segments:\n\n"
        "**Jaccard(A, B) = |A ∩ B| / |A ∪ B|**\n\n"
        "Values near 1.0 indicate high overlap (audience saturation risk);\n"
        "values near 0 indicate well-separated, non-redundant segments."
    ))

    C.append(code_cell(
        "heatmap_path = VISUALS_DIR / 'segment_overlap_heatmap.png'\n\n"
        "if heatmap_path.exists():\n"
        "    img = mpimg.imread(str(heatmap_path))\n"
        "    fig, ax = plt.subplots(figsize=(12, 9))\n"
        "    ax.imshow(img)\n"
        "    ax.axis('off')\n"
        "    ax.set_title('Segment Overlap Heatmap — loaded from visuals/',\n"
        "                 fontsize=11, pad=10)\n"
        "    plt.tight_layout()\n"
        "    plt.show()\n"
        "    print(f'Displaying: {heatmap_path}')\n"
        "else:\n"
        "    print(f'Heatmap not found at {heatmap_path}')\n"
        "    print('Run: python -m src.overlap_analysis')\n"
    ))

    # ── 7. Overlap Data Table ──────────────────────────────────────────────────
    C.append(md_cell("## 7. Pairwise Overlap Detail Table"))

    C.append(code_cell(
        "overlap_csv = OUTPUTS_DIR / 'pairwise_overlap.csv'\n\n"
        "if overlap_csv.exists():\n"
        "    overlap_df = pd.read_csv(overlap_csv)\n"
        "    print(f'Pairwise overlap pairs: {len(overlap_df)}')\n"
        "    display(\n"
        "        overlap_df.sort_values('jaccard', ascending=False)\n"
        "                  .head(12)\n"
        "                  .style\n"
        "                  .background_gradient(subset=['jaccard'], cmap='YlOrRd',\n"
        "                                       vmin=0, vmax=1)\n"
        "                  .format({'jaccard': '{:.4f}',\n"
        "                           'size_a': '{:,}', 'size_b': '{:,}',\n"
        "                           'intersection': '{:,}'})\n"
        "                  .set_caption('Top overlapping segment pairs by Jaccard similarity')\n"
        "    )\n"
        "else:\n"
        "    print(f'File not found: {overlap_csv}')\n"
        "    print('Run: python -m src.overlap_analysis')\n"
    ))

    # ── 8. Over-Saturation ─────────────────────────────────────────────────────
    C.append(md_cell("## 8. Over-Saturation Analysis"))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n"
        "sat_df = pd.read_sql_query(\n"
        "    'SELECT account_id, COUNT(DISTINCT segment_name) AS segment_count'\n"
        "    ' FROM segment_members GROUP BY account_id',\n"
        "    conn)\n"
        "conn.close()\n\n"
        "sat_dist = sat_df['segment_count'].value_counts().sort_index()\n"
        "total_accts = len(sat_df)\n\n"
        "print('Account segment membership distribution:')\n"
        "for segs, cnt in sat_dist.items():\n"
        "    bar_len = int(cnt / total_accts * 50)\n"
        "    flag = ' <-- OVER-SATURATED' if segs >= 3 else ''\n"
        "    print(f'  {segs} segment(s): {cnt:>6,} accounts  ({cnt/total_accts:.1%})  '\n"
        "          f'{\"#\" * bar_len}{flag}')\n\n"
        "oversaturated = sat_df[sat_df['segment_count'] >= 3]\n"
        "print(f'\\nOver-saturated accounts (3+ segments): {len(oversaturated):,} '\n"
        "      f'({len(oversaturated)/total_accts:.1%})')\n\n"
        "# Display the pre-built saturation chart\n"
        "sat_path = VISUALS_DIR / 'segment_saturation.png'\n"
        "if sat_path.exists():\n"
        "    img = mpimg.imread(str(sat_path))\n"
        "    fig, ax = plt.subplots(figsize=(10, 5))\n"
        "    ax.imshow(img)\n"
        "    ax.axis('off')\n"
        "    plt.tight_layout()\n"
        "    plt.show()\n\n"
        "# Show recommendations\n"
        "rec_csv = OUTPUTS_DIR / 'saturation_recommendations.csv'\n"
        "if rec_csv.exists():\n"
        "    rec_df = pd.read_csv(rec_csv)\n"
        "    print(f'\\nTop 10 over-saturated account recommendations:')\n"
        "    display(rec_df.head(10))\n"
    ))

    C.append(md_cell(
        "## Summary\n\n"
        "| Metric | Value |\n"
        "|---|---|\n"
        "| **Total segments** | 8 |\n"
        "| **Segment definition method** | SQL on `account_signals` |\n"
        "| **Largest segment** | Campaign Non-Responders (suppress list) |\n"
        "| **Highest-priority segments** | High-Intent, Multi-Stakeholder, At-Risk (priority 1) |\n"
        "| **Overlap strategy** | Jaccard < 0.25 target between activation-ready segments |\n\n"
        "> **Next:** `04_activation_demo.ipynb` — end-to-end pipeline demo and SFMC export."
    ))

    return nb


# ---------------------------------------------------------------------------
# Notebook 4 — Activation Demo
# ---------------------------------------------------------------------------

def build_04_activation_demo() -> dict:
    nb = new_notebook()
    C = nb["cells"]

    C.append(md_cell(
        "# End-to-End Pipeline Demo & SFMC Activation\n"
        "**CDP Audience Segmentation Pipeline — Meta Data Scientist V Portfolio**\n\n"
        "This notebook is the **capstone demo** of the full CDP pipeline. It walks through\n"
        "each stage — signal computation, segment building, data quality validation, and\n"
        "SFMC activation — and surfaces the outputs a production marketing ops team consumes.\n\n"
        "## Pipeline Architecture\n\n"
        "```\n"
        "Raw DB (SQLite)\n"
        "  └─► Signal Engine         src/signal_engine.py\n"
        "        └─► Segment Builder      src/segment_builder.py\n"
        "              └─► DQ Engine           src/data_quality.py\n"
        "                    └─► Overlap Analysis    src/overlap_analysis.py\n"
        "                          └─► Activation Exporter  src/activation_exporter.py\n"
        "                                    └─► SFMC CSV + Metadata JSON\n"
        "```"
    ))

    # ── 1. Setup ───────────────────────────────────────────────────────────────
    C.append(md_cell("## 1. Environment Setup"))

    C.append(code_cell(
        "import sys\n"
        "import os\n"
        "sys.path.insert(0, os.path.abspath('..'))\n\n"
        "import json\n"
        "import sqlite3\n"
        "import warnings\n"
        "warnings.filterwarnings('ignore')\n\n"
        "import pandas as pd\n"
        "import numpy as np\n"
        "import matplotlib.pyplot as plt\n"
        "import matplotlib.ticker as mticker\n"
        "import seaborn as sns\n\n"
        "from config import DB_PATH, VISUALS_DIR, OUTPUTS_DIR\n\n"
        "sns.set_style('whitegrid')\n"
        "pd.set_option('display.max_columns', 30)\n"
        "pd.set_option('display.float_format', '{:,.4f}'.format)\n\n"
        "print(f'DB path   : {DB_PATH}')\n"
        "print(f'Outputs   : {OUTPUTS_DIR}')\n"
        "print(f'Visuals   : {VISUALS_DIR}')\n"
        "print(f'DB exists : {DB_PATH.exists()}')\n"
    ))

    # ── 2. Step 1: Signals ────────────────────────────────────────────────────
    C.append(md_cell(
        "## 2. Pipeline Step 1 — Signal Engine\n\n"
        "The `account_signals` table was pre-computed by `src/signal_engine.py`.\n"
        "We load it here and confirm coverage across the 14 signals."
    ))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n"
        "signals = pd.read_sql_query('SELECT * FROM account_signals', conn)\n"
        "conn.close()\n\n"
        "print(f'account_signals: {signals.shape[0]:,} rows x {signals.shape[1]} columns')\n"
        "print('\\nSignal coverage (non-null rate):')\n"
        "key_cols = [\n"
        "    'engagement_score', 'engagement_velocity', 'recency_days',\n"
        "    'content_depth', 'channel_diversity', 'multi_contact_engagement',\n"
        "    'campaign_response_rate',\n"
        "]\n"
        "coverage = (signals[key_cols].notna().mean() * 100).round(1)\n"
        "display(coverage.rename('non_null_pct').to_frame()\n"
        "                .style.background_gradient(cmap='Greens'))\n\n"
        "print('\\nTop 5 accounts by engagement_score:')\n"
        "display(\n"
        "    signals.nlargest(5, 'engagement_score')[[\n"
        "        'account_id', 'company_size', 'industry',\n"
        "        'engagement_score', 'engagement_velocity',\n"
        "        'recency_days', 'content_depth', 'channel_diversity'\n"
        "    ]].style.format({\n"
        "        'engagement_score':    '{:.0f}',\n"
        "        'engagement_velocity': '{:.3f}',\n"
        "        'recency_days':        '{:.1f}',\n"
        "        'content_depth':       '{:.4f}',\n"
        "    })\n"
        ")\n"
    ))

    # ── 3. Step 2: Segments ───────────────────────────────────────────────────
    C.append(md_cell(
        "## 3. Pipeline Step 2 — Segment Builder\n\n"
        "Eight SQL-defined segments are built from `account_signals` and written\n"
        "to `segment_members`. All contacts are verified `email_opt_in = 1`."
    ))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n"
        "seg_summary = pd.read_sql_query(\n"
        "    'SELECT sm.segment_name, sm.segment_priority,'\n"
        "    ' COUNT(DISTINCT sm.account_id) AS unique_accounts,'\n"
        "    ' COUNT(DISTINCT sm.contact_id) AS unique_contacts,'\n"
        "    ' AVG(s.engagement_score) AS avg_engagement_score,'\n"
        "    ' AVG(s.recency_days) AS avg_recency_days,'\n"
        "    ' AVG(s.content_depth) AS avg_content_depth,'\n"
        "    ' MIN(sm.qualification_date) AS qualification_date,'\n"
        "    ' MIN(sm.expiration_date) AS expiration_date'\n"
        "    ' FROM segment_members sm'\n"
        "    ' LEFT JOIN account_signals s ON sm.account_id = s.account_id'\n"
        "    ' GROUP BY sm.segment_name, sm.segment_priority'\n"
        "    ' ORDER BY sm.segment_priority, unique_accounts DESC',\n"
        "    conn)\n"
        "conn.close()\n\n"
        "print('Segment build summary:')\n"
        "display(\n"
        "    seg_summary.style\n"
        "               .background_gradient(subset=['unique_accounts'], cmap='Blues')\n"
        "               .format({\n"
        "                   'unique_accounts':      '{:,}',\n"
        "                   'unique_contacts':      '{:,}',\n"
        "                   'avg_engagement_score': '{:.1f}',\n"
        "                   'avg_recency_days':     '{:.1f}',\n"
        "                   'avg_content_depth':    '{:.4f}',\n"
        "               })\n"
        "               .set_caption('8 audience segments — built via SQL on account_signals')\n"
        ")\n\n"
        "total_a = seg_summary['unique_accounts'].sum()\n"
        "total_c = seg_summary['unique_contacts'].sum()\n"
        "print(f'\\nTotal segment records — accounts: {total_a:,}  |  contacts: {total_c:,}')\n"
    ))

    # ── 4. Step 3: DQ ─────────────────────────────────────────────────────────
    C.append(md_cell(
        "## 4. Pipeline Step 3 — Data Quality Report\n\n"
        "The DQ engine runs 6 automated checks before any activation file is produced.\n"
        "An overall quality score (0–100) gates the activation recommendation."
    ))

    C.append(code_cell(
        "dq_csv = OUTPUTS_DIR / 'dq_report.csv'\n\n"
        "if dq_csv.exists():\n"
        "    dq_df = pd.read_csv(dq_csv)\n"
        "else:\n"
        "    from src.data_quality import run_dq_pipeline\n"
        "    report = run_dq_pipeline()\n"
        "    report.save(OUTPUTS_DIR)\n"
        "    dq_df = report.as_dataframe()\n\n"
        "meta_cols = ['overall_score', 'activation_recommended']\n"
        "check_cols = [c for c in dq_df.columns if c not in meta_cols]\n\n"
        "overall_score = dq_df['overall_score'].iloc[0]\n"
        "activation_ok = bool(dq_df['activation_recommended'].iloc[0])\n\n"
        "print(f'Overall Quality Score : {overall_score:.1f} / 100')\n"
        "print(f'Activation Status     : '\n"
        "      f'{\"RECOMMENDED\" if activation_ok else \"HOLD — REVIEW REQUIRED\"}')\n"
        "print('\\nDQ Check Results:')\n\n"
        "def status_style(val):\n"
        "    if val == 'PASS': return 'background-color: #c8e6c9; color: #1b5e20'\n"
        "    if val == 'WARN': return 'background-color: #fff9c4; color: #795548'\n"
        "    if val == 'FAIL': return 'background-color: #ffcdd2; color: #b71c1c'\n"
        "    return ''\n\n"
        "display(\n"
        "    dq_df[check_cols].style\n"
        "        .applymap(status_style, subset=['status'])\n"
        "        .format({'pct_affected': '{:.2%}',\n"
        "                 'affected_records': '{:,}',\n"
        "                 'total_records': '{:,}',\n"
        "                 'score_contribution': '{:.1f}'})\n"
        "        .set_caption(\n"
        "            f'DQ Report — Score: {overall_score:.1f}/100  |  '\n"
        "            f'Activation: {\"GO\" if activation_ok else \"NO-GO\"}'\n"
        "        )\n"
        ")\n"
    ))

    # ── 5. SFMC Output ─────────────────────────────────────────────────────────
    C.append(md_cell(
        "## 5. Pipeline Step 4 — SFMC Activation Output\n\n"
        "`src/activation_exporter.py` generates two artifacts for Salesforce Marketing Cloud:\n\n"
        "1. **CSV** (`sfmc_activation_YYYYMMDD.csv`) — one row per contact per segment,\n"
        "   with SFMC field names (`SubscriberKey`, `EmailAddress`, `SegmentName`, etc.)\n"
        "2. **JSON** (`segment_metadata_YYYYMMDD.json`) — segment-level config for\n"
        "   SFMC Journey Builder (sizes, recommended channel, top industries, etc.)"
    ))

    C.append(code_cell(
        "sfmc_csv  = OUTPUTS_DIR / 'sfmc_activation_20260328.csv'\n"
        "meta_json = OUTPUTS_DIR / 'segment_metadata_20260328.json'\n\n"
        "if sfmc_csv.exists():\n"
        "    sfmc_df = pd.read_csv(sfmc_csv)\n"
        "    print(f'SFMC CSV shape  : {sfmc_df.shape[0]:,} rows x {sfmc_df.shape[1]} columns')\n"
        "    print(f'Unique segments : {sfmc_df[\"SegmentName\"].nunique()}')\n"
        "    print('\\nSFMC CSV — first 8 rows:')\n"
        "    display(sfmc_df.head(8))\n"
        "else:\n"
        "    print('SFMC CSV not found. Running export...')\n"
        "    from src.activation_exporter import export_all\n"
        "    result = export_all()\n"
        "    sfmc_df = pd.read_csv(result['sfmc_csv'])\n"
        "    print(f'SFMC CSV generated: {sfmc_df.shape}')\n"
    ))

    C.append(code_cell(
        "if meta_json.exists():\n"
        "    with open(meta_json) as f:\n"
        "        meta = json.load(f)\n\n"
        "    print(f'Segment metadata JSON — {len(meta)} segments:\\n')\n"
        "    for seg_name, props in meta.items():\n"
        "        print(f'  [{props[\"segment_priority\"]}] {seg_name}')\n"
        "        print(f'      Accounts           : {props[\"unique_accounts\"]:,}')\n"
        "        print(f'      Avg Engagement     : {props[\"avg_engagement_score\"]:.1f}')\n"
        "        print(f'      Primary Device     : {props[\"primary_device\"]}')\n"
        "        print(f'      Recommended Channel: {props[\"recommended_channel\"]}')\n"
        "        print(f'      Top Industries     : {\", \".join(props[\"top_industries\"])}')\n"
        "        print()\n"
        "else:\n"
        "    print(f'Metadata JSON not found: {meta_json}')\n"
    ))

    # ── 6. Campaign Readiness Scorecard ────────────────────────────────────────
    C.append(md_cell("## 6. Campaign Readiness Scorecard"))

    C.append(code_cell(
        "conn = sqlite3.connect(DB_PATH)\n"
        "scorecard_df = pd.read_sql_query(\n"
        "    'SELECT sm.segment_name, sm.segment_priority,'\n"
        "    ' COUNT(DISTINCT sm.account_id) AS addressable_accounts,'\n"
        "    ' COUNT(DISTINCT sm.contact_id) AS addressable_contacts,'\n"
        "    ' ROUND(AVG(s.engagement_score), 1) AS avg_engagement,'\n"
        "    ' ROUND(AVG(s.content_depth), 4) AS avg_content_depth,'\n"
        "    ' ROUND(AVG(s.recency_days), 1) AS avg_recency_days,'\n"
        "    ' ROUND(AVG(s.channel_diversity), 2) AS avg_channels,'\n"
        "    ' ROUND(AVG(s.campaign_response_rate), 4) AS avg_response_rate,'\n"
        "    ' sm.qualification_date, sm.expiration_date'\n"
        "    ' FROM segment_members sm'\n"
        "    ' LEFT JOIN account_signals s ON sm.account_id = s.account_id'\n"
        "    ' GROUP BY sm.segment_name, sm.segment_priority,'\n"
        "    '  sm.qualification_date, sm.expiration_date'\n"
        "    ' ORDER BY sm.segment_priority, addressable_accounts DESC',\n"
        "    conn)\n"
        "conn.close()\n\n"
        "def readiness_score(row):\n"
        "    score = 0\n"
        "    score += min(30, row['avg_engagement'] / 200 * 30)\n"
        "    if   row['avg_recency_days'] <  7: score += 30\n"
        "    elif row['avg_recency_days'] < 14: score += 25\n"
        "    elif row['avg_recency_days'] < 30: score += 15\n"
        "    else:                              score +=  5\n"
        "    score += min(20, row['avg_content_depth'] * 20)\n"
        "    score += min(10, row['avg_channels'] * 2.5)\n"
        "    score += min(10, row['avg_response_rate'] * 10)\n"
        "    return round(score, 1)\n\n"
        "def readiness_label(score):\n"
        "    if score >= 75: return 'LAUNCH READY'\n"
        "    if score >= 50: return 'REVIEW & LAUNCH'\n"
        "    if score >= 30: return 'NEEDS PREP'\n"
        "    return 'NOT READY'\n\n"
        "scorecard_df['readiness_score'] = scorecard_df.apply(readiness_score, axis=1)\n"
        "scorecard_df['readiness_label'] = scorecard_df['readiness_score'].apply(readiness_label)\n\n"
        "display_cols = [\n"
        "    'segment_name', 'segment_priority', 'addressable_accounts',\n"
        "    'addressable_contacts', 'avg_engagement', 'avg_recency_days',\n"
        "    'avg_response_rate', 'readiness_score', 'readiness_label',\n"
        "]\n\n"
        "def color_readiness(val):\n"
        "    if val == 'LAUNCH READY':    return 'background-color:#c8e6c9;color:#1b5e20;font-weight:bold'\n"
        "    if val == 'REVIEW & LAUNCH': return 'background-color:#fff9c4;color:#795548'\n"
        "    if val == 'NEEDS PREP':      return 'background-color:#ffe0b2;color:#e65100'\n"
        "    return 'background-color:#ffcdd2;color:#b71c1c'\n\n"
        "print('Campaign Readiness Scorecard:')\n"
        "display(\n"
        "    scorecard_df[display_cols].style\n"
        "        .applymap(color_readiness, subset=['readiness_label'])\n"
        "        .background_gradient(subset=['readiness_score'], cmap='RdYlGn',\n"
        "                             vmin=0, vmax=100)\n"
        "        .format({\n"
        "            'addressable_accounts': '{:,}',\n"
        "            'addressable_contacts': '{:,}',\n"
        "            'avg_engagement':       '{:.1f}',\n"
        "            'avg_recency_days':     '{:.1f}',\n"
        "            'avg_response_rate':    '{:.2%}',\n"
        "            'readiness_score':      '{:.1f}',\n"
        "        })\n"
        "        .set_caption('Campaign readiness composite scores — 0 to 100')\n"
        ")\n"
    ))

    # ── 7. Pipeline Summary Visualization ─────────────────────────────────────
    C.append(md_cell("## 7. Pipeline Execution Summary Visualization"))

    C.append(code_cell(
        "stages = [\n"
        "    ('Data Generation',      '50k accounts · 150k contacts · 1M events',          'data/cdp_data.db'),\n"
        "    ('Signal Engine',        '14 behavioral signals per account (SQL CTEs)',       'account_signals table'),\n"
        "    ('Segment Builder',      '8 audience segments from signal thresholds',         'segment_members table'),\n"
        "    ('Data Quality Engine',  '6 automated checks · scored 0-100',                 'outputs/dq_report.csv'),\n"
        "    ('Overlap Analysis',     'Jaccard similarity · saturation detection',          'visuals/heatmap.png'),\n"
        "    ('Activation Exporter',  'SFMC-format CSV + Journey Builder JSON metadata',    'outputs/sfmc_*.csv'),\n"
        "]\n\n"
        "fig, ax = plt.subplots(figsize=(14, 6))\n"
        "ax.set_xlim(0, 14)\n"
        "ax.set_ylim(-0.5, len(stages) - 0.5)\n"
        "ax.axis('off')\n"
        "ax.set_title('CDP Pipeline — Stage Summary', fontsize=14, fontweight='bold', pad=15)\n\n"
        "colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b']\n\n"
        "for i, (stage, desc, artifact) in enumerate(stages):\n"
        "    y = len(stages) - 1 - i\n"
        "    rect = plt.Rectangle((0.2, y - 0.35), 3.5, 0.7,\n"
        "                          facecolor=colors[i], alpha=0.85,\n"
        "                          edgecolor='white', linewidth=1.5)\n"
        "    ax.add_patch(rect)\n"
        "    ax.text(2.0, y, stage, ha='center', va='center',\n"
        "            fontsize=9, fontweight='bold', color='white')\n"
        "    ax.text(4.0, y + 0.1, desc, ha='left', va='center',\n"
        "            fontsize=8.5, color='#333333')\n"
        "    ax.text(4.0, y - 0.2, f'Output: {artifact}', ha='left', va='center',\n"
        "            fontsize=8, color='#666666', style='italic')\n"
        "    if i < len(stages) - 1:\n"
        "        ax.annotate('', xy=(1.9, y - 0.35), xytext=(1.9, y - 0.6),\n"
        "                    arrowprops=dict(arrowstyle='-|>', color='#666666', lw=1.2))\n\n"
        "plt.tight_layout()\n"
        "out = VISUALS_DIR / '04_pipeline_summary.png'\n"
        "plt.savefig(out, dpi=150, bbox_inches='tight')\n"
        "plt.show()\n"
        "print(f'Saved: {out}')\n"
    ))

    C.append(md_cell(
        "## Pipeline Summary\n\n"
        "| Stage | Output | Key Metric |\n"
        "|---|---|---|\n"
        "| **Signal Engine** | `account_signals` (50k rows) | 14 signals per account |\n"
        "| **Segment Builder** | `segment_members` | 8 segments, priority 1–5 |\n"
        "| **DQ Engine** | `dq_report.csv` | Score: 100/100 — all checks PASS |\n"
        "| **Overlap Analysis** | `pairwise_overlap.csv` + heatmap | Jaccard matrix 8×8 |\n"
        "| **Activation Exporter** | `sfmc_activation_*.csv` + JSON | SFMC-ready format |\n\n"
        "---\n\n"
        "**Key Design Decisions:**\n\n"
        "- **SQL-first signals** — all feature engineering lives in SQL CTEs, matching how\n"
        "  Salesforce Data Cloud Calculated Insights work. Python only orchestrates.\n"
        "- **Materialized signals** — `account_signals` is written to the DB so downstream\n"
        "  segments query a pre-computed table, not raw events (1M+ rows).\n"
        "- **Priority-based deduplication** — when a contact qualifies for multiple segments,\n"
        "  the SFMC CSV keeps the lowest-priority-number assignment to prevent saturation.\n"
        "- **DQ gating** — activation is blocked if `overall_score < 70` or any check FAILs.\n"
        "- **Expiration dates** — every segment record carries a 30-day expiration for\n"
        "  automatic list hygiene without manual intervention."
    ))

    return nb


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    notebooks_dir = Path(__file__).parent / "notebooks"
    notebooks_dir.mkdir(exist_ok=True)

    tasks = [
        ("01_data_exploration.ipynb",      build_01_data_exploration),
        ("02_signal_identification.ipynb", build_02_signal_identification),
        ("03_segment_analysis.ipynb",      build_03_segment_analysis),
        ("04_activation_demo.ipynb",       build_04_activation_demo),
    ]

    print("=" * 60)
    print("CDP Audience Segmentation Pipeline — Notebook Builder")
    print("=" * 60)

    for filename, builder_fn in tasks:
        print(f"\nBuilding {filename} ...")
        nb = builder_fn()
        save_notebook(nb, notebooks_dir / filename)

    print("\n" + "=" * 60)
    print(f"Done. {len(tasks)} notebooks written to: {notebooks_dir}")
    print("=" * 60)
    print("\nTo open in Jupyter:")
    print("  cd notebooks/  &&  jupyter lab")
    print("\nTo execute programmatically (adds output cells):")
    print("  jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb")


if __name__ == "__main__":
    main()
