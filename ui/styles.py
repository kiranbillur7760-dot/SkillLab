"""Professional dark-first SaaS design system and CSS styling for Streamlit."""

from __future__ import annotations

import html
import streamlit as st


def inject_saas_css() -> None:
    """Inject clean dark SaaS styling (Linear / Vercel / Supabase aesthetic)."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

        /* Hide default Streamlit chrome */
        #MainMenu, footer, [data-testid="stAppDeployButton"], .stDeployButton {
            display: none !important;
        }

        :root {
            --bg-app: #0B0D12;
            --bg-sidebar: #0F1219;
            --bg-card: #141821;
            --bg-elevated: #1A202C;
            --bg-input: #0D1017;
            --border: #252C38;
            --border-hover: #353F52;
            --text-primary: #F3F5F8;
            --text-secondary: #929BAA;
            --text-muted: #667085;
            --accent: #4F6BFF;
            --accent-hover: #3E59E6;
            --success: #22C55E;
            --warning: #F59E0B;
            --error: #EF4444;
        }

        html, body, [data-testid="stAppViewContainer"] {
            background-color: var(--bg-app);
            color: var(--text-primary);
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        }

        [data-testid="stHeader"] {
            background-color: rgba(11, 13, 18, 0.92);
            border-bottom: 1px solid var(--border);
        }

        .block-container {
            max-width: 1320px;
            padding: 1.5rem 2.25rem 3rem 2.25rem;
        }

        /* Sidebar */
        [data-testid="stSidebar"] {
            background-color: var(--bg-sidebar);
            border-right: 1px solid var(--border);
        }
        [data-testid="stSidebar"] > div:first-child {
            padding-top: 1.15rem;
        }
        [data-testid="stSidebar"] .stButton > button {
            justify-content: flex-start !important;
            text-align: left !important;
            border-radius: 7px !important;
            padding: 0.52rem 0.85rem !important;
            font-size: 0.88rem !important;
            font-weight: 500 !important;
            margin-bottom: 2px !important;
        }
        [data-testid="stSidebar"] .stButton > button[kind="secondary"] {
            background-color: transparent !important;
            border: 1px solid transparent !important;
            color: var(--text-secondary) !important;
        }
        [data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {
            background-color: var(--bg-elevated) !important;
            color: var(--text-primary) !important;
            border-color: var(--border) !important;
        }
        [data-testid="stSidebar"] .stButton > button[kind="primary"] {
            background-color: rgba(79, 107, 255, 0.16) !important;
            border: 1px solid rgba(79, 107, 255, 0.42) !important;
            color: #F3F5F8 !important;
        }

        /* Bordered Streamlit containers */
        [data-testid="stVerticalBlockBorderWrapper"] {
            background-color: var(--bg-card) !important;
            border: 1px solid var(--border) !important;
            border-radius: 10px !important;
            padding: 1.15rem 1.25rem !important;
        }

        /* Inputs, Selects, Textareas */
        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stNumberInput"] input,
        [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
            background-color: var(--bg-input) !important;
            color: var(--text-primary) !important;
            border: 1px solid var(--border) !important;
            border-radius: 7px !important;
        }
        [data-testid="stTextInput"] input:focus,
        [data-testid="stTextArea"] textarea:focus,
        [data-testid="stNumberInput"] input:focus,
        [data-testid="stSelectbox"] div[data-baseweb="select"] > div:focus-within {
            border-color: var(--accent) !important;
            box-shadow: 0 0 0 2px rgba(79, 107, 255, 0.2) !important;
        }

        /* Primary & Secondary Buttons */
        .block-container .stButton > button[kind="primary"],
        [data-testid="stFormSubmitButton"] > button {
            background-color: var(--accent) !important;
            border: 1px solid var(--accent) !important;
            color: #FFFFFF !important;
            border-radius: 7px !important;
            font-weight: 500 !important;
            padding: 0.48rem 1rem !important;
        }
        .block-container .stButton > button[kind="primary"]:hover,
        [data-testid="stFormSubmitButton"] > button:hover {
            background-color: var(--accent-hover) !important;
            border-color: var(--accent-hover) !important;
        }
        .block-container .stButton > button[kind="secondary"] {
            background-color: var(--bg-elevated) !important;
            border: 1px solid var(--border) !important;
            color: var(--text-primary) !important;
            border-radius: 7px !important;
            font-weight: 500 !important;
        }
        .block-container .stButton > button[kind="secondary"]:hover {
            border-color: var(--border-hover) !important;
            background-color: #222938 !important;
        }

        /* Tabs: override default Streamlit red underline with Indigo */
        [data-testid="stTabs"] [data-baseweb="tab-list"] {
            gap: 1.25rem;
            border-bottom: 1px solid var(--border);
        }
        [data-testid="stTabs"] [data-baseweb="tab"] {
            color: var(--text-secondary);
            font-weight: 500;
            padding-bottom: 0.65rem;
        }
        [data-testid="stTabs"] [aria-selected="true"] {
            color: var(--text-primary) !important;
        }
        [data-testid="stTabs"] [data-baseweb="tab-highlight"] {
            background-color: var(--accent) !important;
        }

        /* Metrics */
        [data-testid="stMetric"] {
            background-color: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 10px;
            padding: 14px 16px;
        }
        [data-testid="stMetricLabel"] p {
            color: var(--text-secondary);
            font-size: 0.8rem;
            font-weight: 500;
        }
        [data-testid="stMetricValue"] {
            color: var(--text-primary);
            font-weight: 600;
        }

        /* Custom SaaS HTML layout classes for crisp, aligned grids */
        .saas-topbar {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 12px;
            padding-bottom: 0.9rem;
            margin-bottom: 1.25rem;
            border-bottom: 1px solid var(--border);
        }
        .saas-breadcrumb {
            color: var(--text-secondary);
            font-size: 0.85rem;
        }
        .saas-breadcrumb strong {
            color: var(--text-primary);
            font-weight: 600;
        }
        .saas-page-title {
            font-size: 1.45rem;
            font-weight: 600;
            letter-spacing: -0.015em;
            color: var(--text-primary);
            margin: 0 0 2px 0;
        }
        .saas-page-sub {
            font-size: 0.88rem;
            color: var(--text-secondary);
            margin: 0 0 1.1rem 0;
        }

        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 14px;
            margin-bottom: 1.1rem;
        }
        .kpi-box {
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 10px;
            padding: 16px 18px;
        }
        .kpi-label {
            font-size: 0.78rem;
            font-weight: 500;
            color: var(--text-secondary);
        }
        .kpi-val {
            font-size: 1.7rem;
            font-weight: 600;
            letter-spacing: -0.02em;
            color: var(--text-primary);
            margin: 4px 0 2px 0;
        }
        .kpi-foot {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.72rem;
            color: var(--text-muted);
        }

        .saas-card-grid-3 {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 14px;
        }
        .saas-card {
            background: var(--bg-elevated);
            border: 1px solid var(--border);
            border-radius: 9px;
            padding: 15px 16px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            gap: 8px;
        }
        .saas-card-head {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
        }
        .saas-card-title {
            font-weight: 600;
            font-size: 0.95rem;
            color: var(--text-primary);
        }
        .saas-card-sub {
            font-size: 0.79rem;
            color: var(--text-secondary);
        }
        .saas-card-body {
            font-size: 0.82rem;
            color: var(--text-primary);
            line-height: 1.45;
        }

        .stepper-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 14px;
        }
        .step-box {
            background: var(--bg-elevated);
            border: 1px solid var(--border);
            border-top: 3px solid var(--border-hover);
            border-radius: 8px;
            padding: 14px 16px;
        }
        .step-box.completed { border-top-color: var(--success); }
        .step-box.warning { border-top-color: var(--warning); }
        .step-box.failed { border-top-color: var(--error); }
        .step-box.running { border-top-color: var(--accent); }

        .timeline-item {
            display: flex;
            gap: 12px;
            padding: 10px 0;
            border-bottom: 1px solid var(--border);
        }
        .timeline-item:last-child { border-bottom: none; }
        .timeline-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: var(--accent);
            margin-top: 6px;
            flex-shrink: 0;
        }

        .status-badge {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.72rem;
            font-weight: 500;
            padding: 2px 9px;
            border-radius: 999px;
            border: 1px solid var(--border);
            background-color: var(--bg-app);
            color: var(--text-secondary);
            white-space: nowrap;
        }
        .badge-success {
            color: #22C55E;
            background-color: rgba(34, 197, 94, 0.12);
            border-color: rgba(34, 197, 94, 0.34);
        }
        .badge-warning {
            color: #F59E0B;
            background-color: rgba(245, 158, 11, 0.12);
            border-color: rgba(245, 158, 11, 0.34);
        }
        .badge-error {
            color: #EF4444;
            background-color: rgba(239, 68, 68, 0.12);
            border-color: rgba(239, 68, 68, 0.34);
        }
        .badge-accent {
            color: #7C93FF;
            background-color: rgba(79, 107, 255, 0.14);
            border-color: rgba(79, 107, 255, 0.36);
        }

        .sb-brand {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 0 4px 14px 4px;
            margin-bottom: 10px;
            border-bottom: 1px solid var(--border);
        }
        .sb-logo {
            width: 30px;
            height: 30px;
            border-radius: 7px;
            background: var(--accent);
            color: #FFFFFF;
            font-weight: 700;
            font-size: 0.8rem;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }
        .sb-title {
            font-weight: 600;
            font-size: 0.92rem;
            color: var(--text-primary);
            line-height: 1.2;
        }
        .sb-sub {
            font-size: 0.74rem;
            color: var(--text-secondary);
        }

        code, pre {
            font-family: 'JetBrains Mono', monospace !important;
        }

        @media (max-width: 960px) {
            .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
            .saas-card-grid-3, .stepper-grid { grid-template-columns: 1fr; }
            .block-container { padding: 1.2rem 1rem 2rem 1rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def status_badge_html(status: str, label: str | None = None) -> str:
    """Return a clean HTML status pill for project or agent statuses."""
    normalized = str(status or "created").strip().lower()
    if normalized in {"completed", "approved", "found", "passed"}:
        tone = "badge-success"
    elif normalized in {"needs_revision", "needs_improvement", "missing_info", "stopped_step_limit", "missing"}:
        tone = "badge-warning"
    elif normalized in {"failed"}:
        tone = "badge-error"
    elif normalized in {"in_progress", "pending", "running"}:
        tone = "badge-accent"
    else:
        tone = ""

    display_text = label or normalized.replace("_", " ").title()
    return f'<span class="status-badge {tone}">{html.escape(display_text)}</span>'


def render_page_header(title: str, subtitle: str) -> None:
    """Render a consistent SaaS page title and subtitle."""
    st.markdown(
        f'<h1 class="saas-page-title">{html.escape(title)}</h1>'
        f'<p class="saas-page-sub">{html.escape(subtitle)}</p>',
        unsafe_allow_html=True,
    )
