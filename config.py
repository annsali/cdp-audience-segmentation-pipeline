"""
Configuration constants for the CDP Audience Segmentation Pipeline.
Centralizes all thresholds, date ranges, and business parameters.
"""
from pathlib import Path
import os

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
SQL_DIR = BASE_DIR / "sql"
OUTPUTS_DIR = BASE_DIR / "outputs"
VISUALS_DIR = BASE_DIR / "visuals"
DB_PATH = DATA_DIR / "cdp_data.db"

# ── Reproducibility ────────────────────────────────────────────────────────────
RANDOM_SEED = 42

# ── Data Scale ─────────────────────────────────────────────────────────────────
NUM_ACCOUNTS = 50_000
NUM_CONTACTS = 150_000
NUM_EVENTS = 1_000_000
NUM_OPPORTUNITIES = 25_000
NUM_CAMPAIGNS = 50

# ── Date Range (last 18 months) ────────────────────────────────────────────────
DATA_START_MONTHS_AGO = 18
SIGNAL_WINDOW_90D = 90
SIGNAL_WINDOW_30D = 30

# ── Industry Distribution (weighted) ──────────────────────────────────────────
INDUSTRIES = ["Technology", "Healthcare", "Finance", "Retail", "Manufacturing", "Media", "Education"]
INDUSTRY_WEIGHTS = [0.28, 0.18, 0.15, 0.14, 0.12, 0.08, 0.05]

# ── Company Size Distribution ──────────────────────────────────────────────────
COMPANY_SIZES = ["SMB", "Mid-Market", "Enterprise"]
COMPANY_SIZE_WEIGHTS = [0.50, 0.35, 0.15]

# ── Region Distribution ────────────────────────────────────────────────────────
REGIONS = ["NA", "EMEA", "APAC", "LATAM"]
REGION_WEIGHTS = [0.45, 0.25, 0.20, 0.10]

# ── Job Levels ──────────────────────────────────────────────────────────────────
JOB_LEVELS = ["C-Suite", "VP", "Director", "Manager", "Individual Contributor"]
JOB_LEVEL_WEIGHTS = [0.05, 0.10, 0.20, 0.35, 0.30]

# ── Departments ────────────────────────────────────────────────────────────────
DEPARTMENTS = ["Engineering", "Marketing", "Sales", "Product", "Operations", "Finance", "IT"]
DEPT_WEIGHTS = [0.20, 0.18, 0.17, 0.15, 0.12, 0.10, 0.08]

# ── Event Types ────────────────────────────────────────────────────────────────
EVENT_TYPES = [
    "email_open", "email_click", "webinar_register", "webinar_attend",
    "content_download", "page_view", "demo_request", "trial_signup",
    "ad_click", "form_submit"
]
EVENT_WEIGHTS = [0.28, 0.18, 0.08, 0.06, 0.12, 0.14, 0.04, 0.03, 0.05, 0.02]

# ── Engagement Scoring Weights ──────────────────────────────────────────────────
EVENT_SCORES = {
    "email_open": 1,
    "email_click": 3,
    "webinar_register": 3,
    "webinar_attend": 8,
    "content_download": 5,
    "page_view": 1,
    "demo_request": 15,
    "trial_signup": 20,
    "ad_click": 2,
    "form_submit": 5,
}

# ── Channels ───────────────────────────────────────────────────────────────────
CHANNELS = ["email", "web", "paid_social", "organic_social", "search", "display", "partner"]
CHANNEL_WEIGHTS = [0.30, 0.22, 0.15, 0.10, 0.12, 0.07, 0.04]

# ── Lead Statuses ──────────────────────────────────────────────────────────────
LEAD_STATUSES = ["New", "MQL", "SQL", "SAL", "Opportunity", "Customer", "Churned"]
LEAD_STATUS_WEIGHTS = [0.25, 0.20, 0.15, 0.12, 0.10, 0.12, 0.06]

# ── Opportunity Stages ─────────────────────────────────────────────────────────
OPP_STAGES = ["Prospecting", "Qualification", "Proposal", "Negotiation", "Closed_Won", "Closed_Lost"]
OPP_STAGE_WEIGHTS = [0.20, 0.20, 0.18, 0.12, 0.15, 0.15]

# ── Product Lines ──────────────────────────────────────────────────────────────
PRODUCT_LINES = ["Messaging_API", "Business_Suite", "Ads_Platform", "Commerce", "WhatsApp_Business"]
PRODUCT_WEIGHTS = [0.25, 0.22, 0.20, 0.18, 0.15]

# ── Annual Revenue Tiers ───────────────────────────────────────────────────────
REVENUE_TIERS = ["Under_1M", "1M_10M", "10M_100M", "100M_Plus"]
REVENUE_WEIGHTS = [0.35, 0.30, 0.25, 0.10]

# ── Account Sources ────────────────────────────────────────────────────────────
ACCOUNT_SOURCES = ["Inbound", "Outbound", "Partner", "Event", "Organic"]
SOURCE_WEIGHTS = [0.30, 0.25, 0.20, 0.15, 0.10]

# ── Segment Thresholds ─────────────────────────────────────────────────────────
HIGH_INTENT_RECENCY_DAYS = 14
HIGH_INTENT_CONTENT_DEPTH = 0.3
ACCELERATING_VELOCITY_THRESHOLD = 1.5
MULTI_STAKEHOLDER_MIN_CONTACTS = 3
MULTI_STAKEHOLDER_MIN_CHANNELS = 3
RE_ENGAGEMENT_MIN_RECENCY = 30
RE_ENGAGEMENT_MAX_RECENCY = 90
NEW_PROSPECT_AGE_DAYS = 90
AT_RISK_RECENCY_DAYS = 60
AT_RISK_VELOCITY_THRESHOLD = -0.5
NON_RESPONDER_RATE_THRESHOLD = 0.1
NON_RESPONDER_MIN_CAMPAIGNS = 3

# ── DQ Thresholds ──────────────────────────────────────────────────────────────
DQ_MIN_SEGMENT_SIZE = 100
DQ_MAX_SEGMENT_PCT = 0.50
DQ_DATA_FRESHNESS_DAYS = 7

# ── Activation Export ──────────────────────────────────────────────────────────
SEGMENT_EXPIRATION_DAYS = 30

# ── Opportunity Amount Range ───────────────────────────────────────────────────
OPP_AMOUNT_MIN = 5_000
OPP_AMOUNT_MAX = 500_000
