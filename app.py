"""Streamlit website-style UI for the Multi-Agent Campus Companion."""

from __future__ import annotations

import html
import json
import textwrap
from typing import Any

import pandas as pd
import streamlit as st

from agents.llm_client import get_max_steps, get_mode
from agents.researcher import DEFAULT_KB_DIR, _load_kb_entries
from database.db import (
    PROJECT_STATUS_COMPLETED,
    PROJECT_STATUS_CREATED,
    PROJECT_STATUS_FAILED,
    PROJECT_STATUS_IN_PROGRESS,
    PROJECT_STATUS_NEEDS_REVISION,
    PROJECT_STATUS_STOPPED_STEP_LIMIT,
    create_project,
    get_messages,
    get_project,
    get_result,
    get_tasks_for_project,
    init_db,
    list_projects,
    validate_project_input,
)
from orchestrator import run_project_workflow
from seed_data import seed_sample_projects

STATUS_BADGES: dict[str, tuple[str, str, str]] = {
    PROJECT_STATUS_CREATED: ("CREATED", "#eef2ff", "#3730a3"),
    PROJECT_STATUS_IN_PROGRESS: ("IN PROGRESS", "#e0f2fe", "#075985"),
    PROJECT_STATUS_COMPLETED: ("COMPLETED", "#dcfce7", "#166534"),
    PROJECT_STATUS_NEEDS_REVISION: ("NEEDS REVISION", "#fef3c7", "#92400e"),
    PROJECT_STATUS_STOPPED_STEP_LIMIT: ("STOPPED (STEP LIMIT)", "#ffedd5", "#9a3412"),
    PROJECT_STATUS_FAILED: ("FAILED", "#fee2e2", "#991b1b"),
}

EVENT_PRESETS: dict[str, tuple[str, str, str]] = {
    "Custom": ("", "", ""),
    "Hackathon Prototype": (
        "Smart Campus Hackathon",
        "AI Campus Helper Prototype and 3-Minute Pitch",
        "Deliver a working demo prototype and 3-minute pitch deck before judging.",
    ),
    "Technical Seminar": (
        "Technical Seminar",
        "Retrieval-Augmented Generation for Academic Search",
        "Prepare a 15-minute slide presentation and Q&A summary.",
    ),
    "Project Demo / Expo": (
        "Project Demonstration",
        "IoT Water Quality Monitor Demo",
        "Present live sensor readings, architecture diagram, and backup video for evaluators.",
    ),
}

DEMO_STUDENTS: list[dict[str, str]] = [
    {
        "name": "Aarav Nair",
        "student_id": "CS2026-101",
        "department": "Computer Science (Hackathon Track)",
        "tag": "Hackathon Success Path",
    },
    {
        "name": "Priya Sharma",
        "student_id": "EC2026-204",
        "department": "Quantum & ECE (Seminar Track)",
        "tag": "Missing Research Path",
    },
    {
        "name": "Rohan Kulkarni",
        "student_id": "EE2026-318",
        "department": "IoT & Embedded (Demo Track)",
        "tag": "Revision Loop Path",
    },
]

SVG_ICONS: dict[str, str] = {
    "brand": (
        '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M22 10v6M2 10l10-5 10 5-10 5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/></svg>'
    ),
    "planner": (
        '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" '
        'stroke="#4f46e5" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>'
        '<path d="m9 16 2 2 4-4"/></svg>'
    ),
    "researcher": (
        '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" '
        'stroke="#0284c7" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>'
        '<path d="M11 8v6M8 11h6"/></svg>'
    ),
    "reviewer": (
        '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" '
        'stroke="#059669" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10"/><path d="m9 12 2 2 4-4"/></svg>'
    ),
    "orchestrator": (
        '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" '
        'stroke="#7c3aed" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="3"/><path d="M12 3v6M12 15v6M3 12h6M15 12h6"/>'
        '<path d="m5.6 5.6 4.2 4.2M14.2 14.2l4.2 4.2M18.4 5.6l-4.2 4.2M9.8 14.2l-4.2 4.2"/></svg>'
    ),
    "book": (
        '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        'stroke="#0284c7" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>'
    ),
}


def _inject_custom_css() -> None:
    """Apply clean modern website CSS styling across landing and workspace views."""
    st.markdown(
        textwrap.dedent(
            """
            <style>
            @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

            html, body, [class*="css"] {
                font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
            }
            header[data-testid="stHeader"],
            .stAppHeader,
            [data-testid="stToolbar"],
            [data-testid="stDecoration"] {
                display: none !important;
            }
            [data-testid="stMain"],
            .block-container,
            [data-testid="stMainBlockContainer"] {
                padding-top: 0 !important;
                padding-bottom: 3rem;
                max-width: 1240px;
            }
            /* Top Navbar */
            .cc-navbar {
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 1.05rem 1.45rem;
                background: linear-gradient(135deg, #0f172a 0%, #1e1b4b 100%);
                color: #f8fafc;
                border-radius: 0 0 16px 16px;
                margin-top: -1rem;
                margin-bottom: 1.25rem;
                box-shadow: 0 10px 25px -10px rgba(15, 23, 42, 0.45);
            }
            .cc-brand {
                display: flex;
                align-items: center;
                gap: 0.7rem;
                font-weight: 800;
                font-size: 1.15rem;
                letter-spacing: -0.02em;
                color: #ffffff;
            }
            .cc-brand-icon {
                display: inline-flex;
                align-items: center;
                justify-content: center;
                width: 38px;
                height: 38px;
                border-radius: 10px;
                background: linear-gradient(135deg, #6366f1, #06b6d4);
                color: #ffffff;
            }
            .cc-nav-pills {
                display: flex;
                align-items: center;
                gap: 0.6rem;
                flex-wrap: wrap;
            }
            .cc-pill {
                padding: 0.3rem 0.75rem;
                border-radius: 999px;
                font-size: 0.76rem;
                font-weight: 700;
                letter-spacing: 0.02em;
            }
            .cc-pill-mock {
                background: rgba(56, 189, 248, 0.18);
                color: #bae6fd;
                border: 1px solid rgba(56, 189, 248, 0.35);
            }
            .cc-pill-llm {
                background: rgba(52, 211, 153, 0.18);
                color: #a7f3d0;
                border: 1px solid rgba(52, 211, 153, 0.35);
            }
            .cc-pill-user {
                background: rgba(255, 255, 255, 0.12);
                color: #f1f5f9;
                border: 1px solid rgba(255, 255, 255, 0.22);
            }
            /* Hero Banner */
            .cc-hero {
                background: linear-gradient(135deg, #eef2ff 0%, #e0f2fe 55%, #ecfdf5 100%);
                border: 1px solid #cbd5e1;
                border-radius: 20px;
                padding: 2rem 2rem 1.75rem 2rem;
                margin-bottom: 1.25rem;
                color: #0f172a;
            }
            .cc-hero-kicker {
                display: inline-block;
                background: #4f46e5;
                color: #ffffff;
                font-size: 0.72rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.08em;
                padding: 0.28rem 0.7rem;
                border-radius: 999px;
                margin-bottom: 0.75rem;
            }
            .cc-hero h1 {
                margin: 0 0 0.6rem 0;
                font-size: 2.15rem;
                line-height: 1.18;
                font-weight: 800;
                color: #0f172a;
            }
            .cc-hero p {
                margin: 0;
                font-size: 1rem;
                line-height: 1.55;
                color: #334155;
                max-width: 680px;
            }
            .cc-stat-strip {
                display: grid;
                grid-template-columns: repeat(4, minmax(0, 1fr));
                gap: 0.75rem;
                margin-top: 1.35rem;
            }
            .cc-stat-box {
                background: rgba(255, 255, 255, 0.88);
                border: 1px solid #e2e8f0;
                border-radius: 12px;
                padding: 0.7rem 0.9rem;
                color: #0f172a;
            }
            .cc-stat-val {
                font-size: 1.15rem;
                font-weight: 800;
                color: #1e1b4b;
            }
            .cc-stat-lbl {
                font-size: 0.76rem;
                color: #475569;
                font-weight: 600;
            }
            /* Agent & Feature Cards */
            .cc-card {
                background: #ffffff;
                border: 1px solid #e2e8f0;
                border-radius: 16px;
                padding: 1.1rem 1.15rem;
                box-shadow: 0 4px 14px -6px rgba(15, 23, 42, 0.08);
                color: #0f172a;
                margin-bottom: 0.75rem;
            }
            .cc-card-head {
                display: flex;
                align-items: center;
                gap: 0.6rem;
                font-weight: 700;
                font-size: 1rem;
                color: #0f172a;
                margin-bottom: 0.4rem;
            }
            .cc-card-body {
                font-size: 0.88rem;
                color: #475569;
                line-height: 1.48;
            }
            /* KPI Cards */
            .cc-kpi {
                background: #ffffff;
                border: 1px solid #e2e8f0;
                border-radius: 14px;
                padding: 0.85rem 1rem;
                box-shadow: 0 2px 10px -4px rgba(15, 23, 42, 0.06);
                color: #0f172a;
            }
            .cc-kpi-label {
                font-size: 0.76rem;
                font-weight: 600;
                color: #64748b;
                text-transform: uppercase;
                letter-spacing: 0.04em;
            }
            .cc-kpi-value {
                font-size: 1.55rem;
                font-weight: 800;
                color: #0f172a;
                margin-top: 0.15rem;
            }
            /* Pipeline Stepper */
            .cc-pipeline {
                display: grid;
                grid-template-columns: repeat(4, minmax(0, 1fr));
                gap: 0.75rem;
                margin: 0.75rem 0 1.15rem 0;
            }
            .cc-step {
                border-radius: 14px;
                padding: 0.85rem 0.95rem;
                border: 1px solid #e2e8f0;
                background: #f8fafc;
                color: #0f172a;
            }
            .cc-step-done {
                background: #f0fdf4;
                border-color: #86efac;
            }
            .cc-step-warn {
                background: #fffbeb;
                border-color: #fcd34d;
            }
            .cc-step-title {
                font-weight: 700;
                font-size: 0.9rem;
                display: flex;
                align-items: center;
                gap: 0.45rem;
                color: #0f172a;
            }
            .cc-step-sub {
                font-size: 0.78rem;
                color: #475569;
                margin-top: 0.25rem;
            }
            /* Message Timeline Bubbles */
            .cc-msg {
                background: #ffffff;
                border: 1px solid #e2e8f0;
                border-left: 4px solid #6366f1;
                border-radius: 12px;
                padding: 0.75rem 1rem;
                margin-bottom: 0.55rem;
                color: #0f172a;
            }
            .cc-msg-meta {
                display: flex;
                justify-content: space-between;
                align-items: center;
                font-size: 0.78rem;
                color: #475569;
                margin-bottom: 0.25rem;
                font-weight: 600;
            }
            .cc-msg-text {
                font-size: 0.89rem;
                color: #1e293b;
                line-height: 1.45;
            }
            /* Status Pill */
            .cc-status-badge {
                display: inline-block;
                padding: 0.22rem 0.65rem;
                border-radius: 999px;
                font-size: 0.73rem;
                font-weight: 700;
            }
            /* Source Citation Card */
            .cc-source-card {
                background: #f8fafc;
                border: 1px solid #cbd5e1;
                border-radius: 12px;
                padding: 0.75rem 0.9rem;
                margin-bottom: 0.55rem;
                color: #0f172a;
            }
            @media (max-width: 820px) {
                .cc-stat-strip, .cc-pipeline {
                    grid-template-columns: repeat(2, minmax(0, 1fr));
                }
            }
            </style>
            """
        ),
        unsafe_allow_html=True,
    )


def _status_badge_html(status: str) -> str:
    """Return a color-coded HTML pill badge for a project status."""
    label, bg, fg = STATUS_BADGES.get(
        status, (status.upper(), "#f1f5f9", "#334155")
    )
    return (
        f'<span class="cc-status-badge" style="background:{bg};color:{fg};">'
        f"{html.escape(label)}</span>"
    )


def _status_label(status: str) -> str:
    """Format a project status code into a plain-text label."""
    return STATUS_BADGES.get(status, (status.upper(), "", ""))[0]


def _render_navbar(mode: str, student_user: dict[str, str] | None) -> None:
    """Render the website top bar with brand icon, mode pill, and user badge."""
    mode_class = "cc-pill-mock" if mode == "mock" else "cc-pill-llm"
    mode_text = "Mock Mode (Offline)" if mode == "mock" else "Live LLM Mode"

    user_pill = ""
    if student_user:
        name = html.escape(student_user["name"])
        dept = html.escape(student_user.get("department", "Campus Student"))
        user_pill = f'<span class="cc-pill cc-pill-user">👤 {name} · {dept}</span>'

    st.markdown(
        f'<div class="cc-navbar">'
        f'<div class="cc-brand">'
        f'<span class="cc-brand-icon">{SVG_ICONS["brand"]}</span>'
        f'<span>Campus Companion AI</span>'
        f"</div>"
        f'<div class="cc-nav-pills">'
        f"{user_pill}"
        f'<span class="cc-pill {mode_class}">● {mode_text}</span>'
        f"</div>"
        f"</div>",
        unsafe_allow_html=True,
    )


def _login_student(name: str, student_id: str, department: str) -> None:
    """Persist student session profile and ensure sample projects are available."""
    st.session_state["student_user"] = {
        "name": name.strip(),
        "student_id": student_id.strip() or "CAMPUS-2026",
        "department": department.strip() or "Engineering",
    }


def _render_landing_page(mode: str, projects: list[dict[str, Any]]) -> None:
    """Render the public website landing page with easy student login."""
    _render_navbar(mode, None)

    col_hero, col_login = st.columns([1.35, 1], gap="large")

    with col_hero:
        st.markdown(
            textwrap.dedent(
                f"""
                <div class="cc-hero">
                    <span class="cc-hero-kicker">Multi-Agent Academic Assistant</span>
                    <h1>Prepare Smarter for Hackathons, Seminars &amp; Project Demos</h1>
                    <p>
                        Turn any campus event brief into an actionable, source-backed preparation plan.
                        Four coordinated Python agents plan your milestones, retrieve grounded study guides,
                        audit deliverables, and log every decision in SQLite.
                    </p>
                    <div class="cc-stat-strip">
                        <div class="cc-stat-box">
                            <div class="cc-stat-val">4 Agents</div>
                            <div class="cc-stat-lbl">Coordinated Workflow</div>
                        </div>
                        <div class="cc-stat-box">
                            <div class="cc-stat-val">6 Guides</div>
                            <div class="cc-stat-lbl">Grounded Local KB</div>
                        </div>
                        <div class="cc-stat-box">
                            <div class="cc-stat-val">{len(projects)} Saved</div>
                            <div class="cc-stat-lbl">SQLite Projects</div>
                        </div>
                        <div class="cc-stat-box">
                            <div class="cc-stat-val">100%</div>
                            <div class="cc-stat-lbl">Offline Testable</div>
                        </div>
                    </div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

        a1, a2 = st.columns(2)
        with a1:
            st.markdown(
                f'<div class="cc-card"><div class="cc-card-head">{SVG_ICONS["planner"]} '
                f"<span>Planner Agent</span></div>"
                f'<div class="cc-card-body">Splits your event goal into prioritized '
                f"<b>research</b>, <b>preparation</b>, and <b>review</b> tasks.</div></div>",
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="cc-card"><div class="cc-card-head">{SVG_ICONS["reviewer"]} '
                f"<span>Reviewer Agent</span></div>"
                f'<div class="cc-card-body">Audits goal coverage, action verbs, and '
                f"grounded citations before approving your final plan.</div></div>",
                unsafe_allow_html=True,
            )
        with a2:
            st.markdown(
                f'<div class="cc-card"><div class="cc-card-head">{SVG_ICONS["researcher"]} '
                f"<span>Researcher Agent</span></div>"
                f'<div class="cc-card-body">Extracts concise notes with <b>doc_id</b> '
                f"citations from local guides or approved input documents.</div></div>",
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="cc-card"><div class="cc-card-head">{SVG_ICONS["orchestrator"]} '
                f"<span>Orchestrator Engine</span></div>"
                f'<div class="cc-card-body">Coordinates shared state, revision loops, '
                f"step-limit safety, and SQLite audit traces.</div></div>",
                unsafe_allow_html=True,
            )

    with col_login:
        st.markdown(
            '<div class="cc-card">'
            '<div class="cc-card-head">🎓 <span>Student Portal Sign In</span></div>'
            '<div class="cc-card-body">Sign in with your campus profile or pick a 1-click '
            "demo student account to open the Multi-Agent Studio.</div>"
            "</div>",
            unsafe_allow_html=True,
        )

        tab_signin, tab_demo = st.tabs(["🔑 Student Sign In", "⚡ 1-Click Demo Login"])

        with tab_signin:
            with st.form("student_login_form", clear_on_submit=False):
                login_name = st.text_input(
                    "Student Full Name",
                    placeholder="e.g., Meera Patel",
                    max_chars=80,
                )
                login_id = st.text_input(
                    "Student ID / Roll Number",
                    placeholder="e.g., CS2026-042",
                    max_chars=30,
                )
                login_dept = st.selectbox(
                    "Department / Track",
                    options=[
                        "Computer Science & Engineering",
                        "Artificial Intelligence & Data Science",
                        "Electronics & Communication",
                        "Electrical & IoT Systems",
                        "Mechanical / Interdisciplinary",
                    ],
                )
                login_submit = st.form_submit_button(
                    "Enter Campus Workspace →",
                    type="primary",
                    width="stretch",
                )

            if login_submit:
                cleaned_name = " ".join(login_name.strip().split())
                if len(cleaned_name) < 2 or not any(c.isalpha() for c in cleaned_name):
                    st.error("Please enter a valid student name (at least 2 letters).")
                else:
                    _login_student(cleaned_name, login_id, login_dept)
                    st.rerun()

        with tab_demo:
            st.caption(
                "Jump straight into one of the pre-configured sample student profiles:"
            )
            if not projects:
                st.info("Sample projects will also be seeded automatically on login.")
            for idx, demo in enumerate(DEMO_STUDENTS):
                if st.button(
                    f"Continue as {demo['name']} ({demo['tag']})",
                    key=f"demo_login_{idx}",
                    width="stretch",
                ):
                    if not projects:
                        seed_sample_projects()
                    _login_student(
                        demo["name"], demo["student_id"], demo["department"]
                    )
                    # Auto-select matching seeded project if present
                    refreshed = list_projects()
                    for proj in refreshed:
                        if proj["student_name"].lower() == demo["name"].lower():
                            st.session_state["selected_project_id"] = proj["project_id"]
                            break
                    st.rerun()

        st.caption(
            "Note: This academic capstone uses lightweight session sign-in with fictional "
            "student data and stores no passwords."
        )


def _parse_research_output(tasks: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Extract the latest Researcher output from persisted agent_tasks rows."""
    researcher_rows = [t for t in tasks if t["agent_name"] == "Researcher"]
    if not researcher_rows:
        return None
    latest = researcher_rows[-1]
    if latest["task_status"] == "missing_info":
        return {
            "status": "missing",
            "notes": [],
            "sources": [],
            "missing_reason": latest["output"],
        }
    try:
        parsed = json.loads(latest["output"] or "{}")
        return {
            "status": "found",
            "notes": parsed.get("notes", []),
            "sources": parsed.get("sources", []),
            "missing_reason": "",
        }
    except json.JSONDecodeError:
        return {
            "status": "found",
            "notes": [latest["output"]] if latest["output"] else [],
            "sources": [],
            "missing_reason": "",
        }


def _parse_reviewer_latest(tasks: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Extract the latest Reviewer output row from agent_tasks."""
    reviewer_rows = [t for t in tasks if t["agent_name"] == "Reviewer"]
    return reviewer_rows[-1] if reviewer_rows else None


def _render_status_alert(status: str) -> None:
    """Display an appropriate Streamlit alert box for the current project status."""
    label = _status_label(status)
    if status == PROJECT_STATUS_COMPLETED:
        st.success(f"Project Status: **{label}** — Plan approved and saved.")
    elif status == PROJECT_STATUS_NEEDS_REVISION:
        st.warning(
            f"Project Status: **{label}** — Missing research or unresolved review feedback."
        )
    elif status == PROJECT_STATUS_STOPPED_STEP_LIMIT:
        st.warning(
            f"Project Status: **{label}** — Execution stopped at the configured max step limit."
        )
    elif status == PROJECT_STATUS_FAILED:
        st.error(f"Project Status: **{label}** — Workflow encountered an execution error.")
    else:
        st.info(f"Project Status: **{label}** — Ready to run the Multi-Agent Orchestrator.")


def _render_pipeline_strip(
    tasks: list[dict[str, Any]], project_status: str
) -> None:
    """Render a 4-stage visual pipeline indicator for Planner -> Researcher -> Reviewer -> Final Plan."""
    has_planner = any(t["agent_name"] == "Planner" for t in tasks)
    res_data = _parse_research_output(tasks)
    rev_row = _parse_reviewer_latest(tasks)

    p_cls = "cc-step cc-step-done" if has_planner else "cc-step"
    p_sub = "Tasks planned" if has_planner else "Waiting to run"

    if res_data is None:
        r_cls, r_sub = "cc-step", "Waiting to run"
    elif res_data["status"] == "found":
        r_cls, r_sub = "cc-step cc-step-done", f"{len(res_data['sources'])} source(s) matched"
    else:
        r_cls, r_sub = "cc-step cc-step-warn", "Missing local KB info"

    if rev_row is None:
        v_cls, v_sub = "cc-step", "Waiting to run"
    elif rev_row["task_status"] == "completed":
        v_cls, v_sub = "cc-step cc-step-done", "Approved"
    else:
        v_cls, v_sub = "cc-step cc-step-warn", "Needs improvement"

    if project_status == PROJECT_STATUS_COMPLETED:
        f_cls, f_sub = "cc-step cc-step-done", "Saved & ready to export"
    elif project_status in {
        PROJECT_STATUS_NEEDS_REVISION,
        PROJECT_STATUS_STOPPED_STEP_LIMIT,
        PROJECT_STATUS_FAILED,
    }:
        f_cls, f_sub = "cc-step cc-step-warn", _status_label(project_status)
    else:
        f_cls, f_sub = "cc-step", "Pending completion"

    st.markdown(
        f'<div class="cc-pipeline">'
        f'<div class="{p_cls}"><div class="cc-step-title">{SVG_ICONS["planner"]} 1. Planner</div>'
        f'<div class="cc-step-sub">{html.escape(p_sub)}</div></div>'
        f'<div class="{r_cls}"><div class="cc-step-title">{SVG_ICONS["researcher"]} 2. Researcher</div>'
        f'<div class="cc-step-sub">{html.escape(r_sub)}</div></div>'
        f'<div class="{v_cls}"><div class="cc-step-title">{SVG_ICONS["reviewer"]} 3. Reviewer</div>'
        f'<div class="cc-step-sub">{html.escape(v_sub)}</div></div>'
        f'<div class="{f_cls}"><div class="cc-step-title">{SVG_ICONS["orchestrator"]} 4. Final Plan</div>'
        f'<div class="cc-step-sub">{html.escape(f_sub)}</div></div>'
        f"</div>",
        unsafe_allow_html=True,
    )


def _render_workspace(
    student_user: dict[str, str], mode: str, default_max_steps: int
) -> None:
    """Render the authenticated student workspace."""
    _render_navbar(mode, student_user)

    projects = list_projects()
    if "selected_project_id" not in st.session_state:
        st.session_state["selected_project_id"] = (
            projects[0]["project_id"] if projects else None
        )

    # Sidebar controls
    with st.sidebar:
        st.markdown(f"### 👋 Hi, {student_user['name']}")
        st.caption(
            f"ID: `{student_user['student_id']}` · {student_user['department']}"
        )
        if st.button("🚪 Sign Out / Switch Student", width="stretch"):
            st.session_state.pop("student_user", None)
            st.rerun()

        st.divider()
        st.subheader("⚙️ Orchestrator Settings")
        max_steps_override = st.number_input(
            "Max Orchestrator Steps (MAX_STEPS)",
            min_value=1,
            max_value=15,
            value=default_max_steps,
            step=1,
            help="Stops the Orchestrator cleanly if execution exceeds this many agent steps.",
        )

        st.divider()
        st.subheader("🧪 Sample Test Data")
        st.caption(
            "Seed 3 fictional projects (Hackathon success, Seminar missing KB, IoT Demo revision loop)."
        )
        if st.button("📥 Load / Seed 3 Sample Projects", width="stretch"):
            added, skipped = seed_sample_projects()
            st.success(f"Seeded {added} new project(s), skipped {skipped} existing.")
            projects = list_projects()
            if projects and st.session_state["selected_project_id"] is None:
                st.session_state["selected_project_id"] = projects[0]["project_id"]
            st.rerun()

    # KPI Row
    projects = list_projects()
    kb_entries = _load_kb_entries(DEFAULT_KB_DIR)
    completed_count = sum(
        1 for p in projects if p["status"] == PROJECT_STATUS_COMPLETED
    )
    revision_count = sum(
        1 for p in projects if p["status"] == PROJECT_STATUS_NEEDS_REVISION
    )
    my_count = sum(
        1
        for p in projects
        if p["student_name"].strip().lower() == student_user["name"].lower()
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f'<div class="cc-kpi"><div class="cc-kpi-label">Total Projects</div>'
        f'<div class="cc-kpi-value">📁 {len(projects)}</div></div>',
        unsafe_allow_html=True,
    )
    k2.markdown(
        f'<div class="cc-kpi"><div class="cc-kpi-label">My Projects</div>'
        f'<div class="cc-kpi-value">👤 {my_count}</div></div>',
        unsafe_allow_html=True,
    )
    k3.markdown(
        f'<div class="cc-kpi"><div class="cc-kpi-label">Completed Plans</div>'
        f'<div class="cc-kpi-value">✅ {completed_count}</div></div>',
        unsafe_allow_html=True,
    )
    k4.markdown(
        f'<div class="cc-kpi"><div class="cc-kpi-label">KB Guides · Revision</div>'
        f'<div class="cc-kpi-value">📚 {len(kb_entries)} · ⚠️ {revision_count}</div></div>',
        unsafe_allow_html=True,
    )
    st.write("")

    tab_projects, tab_workflow, tab_trace, tab_kb = st.tabs(
        [
            "🏠 1. Projects & Setup",
            "⚡ 2. Multi-Agent Studio",
            "🔍 3. Trace & Final Plan",
            "📚 4. Knowledge Base & Insights",
        ]
    )

    # ------------------------------------------------------------------
    # TAB 1: Projects & Setup
    # ------------------------------------------------------------------
    with tab_projects:
        col_form, col_list = st.columns([1, 1.3], gap="large")

        with col_form:
            st.subheader("✨ Create Campus Preparation Project")
            preset_choice = st.selectbox(
                "Quick Event Template (optional)",
                options=list(EVENT_PRESETS.keys()),
                help="Auto-fill sample fields for a Hackathon, Seminar, or Demo.",
            )
            preset_event, preset_topic, preset_outcome = EVENT_PRESETS[preset_choice]

            with st.form("create_project_form", clear_on_submit=False):
                student_name = st.text_input(
                    "Student Name",
                    value=student_user["name"],
                    placeholder="e.g., Meera Patel",
                    max_chars=80,
                )
                event_name = st.text_input(
                    "Event Name",
                    value=preset_event,
                    placeholder="e.g., Smart Campus Hackathon / Technical Seminar",
                    max_chars=100,
                )
                topic = st.text_input(
                    "Topic",
                    value=preset_topic,
                    placeholder="e.g., AI Attendance System Prototype",
                    max_chars=150,
                )
                expected_outcome = st.text_area(
                    "Expected Outcome",
                    value=preset_outcome,
                    placeholder="e.g., Deliver a working demo prototype and 3-minute pitch deck before judging.",
                    max_chars=500,
                    height=100,
                )
                submitted = st.form_submit_button(
                    "Create Project", type="primary", width="stretch"
                )

            if submitted:
                is_valid, errors, _ = validate_project_input(
                    student_name, event_name, topic, expected_outcome
                )
                if not is_valid:
                    for err in errors:
                        st.error(err)
                else:
                    try:
                        new_id = create_project(
                            student_name, event_name, topic, expected_outcome
                        )
                        st.session_state["selected_project_id"] = new_id
                        st.success(
                            f"Project #{new_id} created for **{student_name.strip()}**! "
                            "Open **2. Multi-Agent Studio** to run the workflow."
                        )
                        projects = list_projects()
                    except ValueError as exc:
                        st.error(str(exc))

        with col_list:
            st.subheader("📋 Saved Projects in `campus_companion.db`")
            filter_mode = st.radio(
                "Filter View",
                options=["All Projects", "My Projects Only"],
                horizontal=True,
                label_visibility="collapsed",
            )
            displayed_projects = (
                [
                    p
                    for p in projects
                    if p["student_name"].strip().lower()
                    == student_user["name"].lower()
                ]
                if filter_mode == "My Projects Only"
                else projects
            )

            if not displayed_projects:
                st.info(
                    "No matching projects found. Create a project on the left or click "
                    "**📥 Load / Seed 3 Sample Projects** in the sidebar."
                )
            else:
                project_options = {
                    p["project_id"]: (
                        f"#{p['project_id']} — {p['student_name']} | "
                        f"{p['event_name']}: {p['topic']} [{_status_label(p['status'])}]"
                    )
                    for p in displayed_projects
                }
                option_ids = list(project_options.keys())
                current_id = st.session_state.get("selected_project_id")
                default_idx = option_ids.index(current_id) if current_id in option_ids else 0

                chosen_id = st.selectbox(
                    "Active Project for Studio & Trace",
                    options=option_ids,
                    index=default_idx,
                    format_func=lambda pid: project_options[pid],
                )
                st.session_state["selected_project_id"] = chosen_id

                for proj in displayed_projects[:8]:
                    is_active = proj["project_id"] == chosen_id
                    border_style = "2px solid #4f46e5" if is_active else "1px solid #e2e8f0"
                    st.markdown(
                        f'<div class="cc-card" style="border:{border_style};padding:0.85rem 1rem;">'
                        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">'
                        f'<strong>#{proj["project_id"]} · {html.escape(proj["topic"])}</strong>'
                        f'{_status_badge_html(proj["status"])}</div>'
                        f'<div class="cc-card-body" style="margin-top:0.3rem;">'
                        f'👤 {html.escape(proj["student_name"])} &nbsp;|&nbsp; '
                        f'🎯 {html.escape(proj["event_name"])}<br/>'
                        f'<span>Goal: {html.escape(proj["expected_outcome"])}</span>'
                        f"</div></div>",
                        unsafe_allow_html=True,
                    )

    active_project_id = st.session_state.get("selected_project_id")
    active_project = get_project(active_project_id) if active_project_id else None

    # ------------------------------------------------------------------
    # TAB 2: Multi-Agent Studio
    # ------------------------------------------------------------------
    with tab_workflow:
        if active_project is None:
            st.info("Select or create a project in **1. Projects & Setup** first.")
        else:
            st.markdown(
                f'<div class="cc-card">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;">'
                f'<div class="cc-card-head" style="margin-bottom:0;">⚡ Project #{active_project["project_id"]}: '
                f'{html.escape(active_project["topic"])}</div>'
                f'{_status_badge_html(active_project["status"])}</div>'
                f'<div class="cc-card-body" style="margin-top:0.45rem;">'
                f'<b>Student:</b> {html.escape(active_project["student_name"])} &nbsp;·&nbsp; '
                f'<b>Event:</b> {html.escape(active_project["event_name"])} &nbsp;·&nbsp; '
                f'<b>Mode:</b> <code>{mode.upper()}</code><br/>'
                f'<b>Expected Outcome:</b> {html.escape(active_project["expected_outcome"])}'
                f"</div></div>",
                unsafe_allow_html=True,
            )

            tasks = get_tasks_for_project(active_project["project_id"])
            _render_pipeline_strip(tasks, active_project["status"])

            with st.expander("📄 Optional: Supply Approved Input Document (for Researcher)"):
                st.caption(
                    "If the local knowledge base lacks documents for this topic, paste or upload "
                    "approved reference notes below and re-run."
                )
                uploaded_doc = st.file_uploader(
                    "Upload approved .txt or .md document",
                    type=["txt", "md"],
                    key=f"uploader_{active_project['project_id']}",
                )
                pasted_doc = st.text_area(
                    "Or paste approved reference text",
                    height=110,
                    placeholder="Paste concise approved study notes or reference excerpts...",
                    key=f"extra_doc_{active_project['project_id']}",
                )
                extra_doc_text = pasted_doc.strip()
                if uploaded_doc is not None:
                    file_text = uploaded_doc.read().decode("utf-8", errors="replace").strip()
                    extra_doc_text = (
                        f"{file_text}\n{extra_doc_text}".strip()
                        if extra_doc_text
                        else file_text
                    )

            run_clicked = st.button(
                "Run Multi-Agent Companion",
                type="primary",
                width="stretch",
            )

            if run_clicked:
                with st.spinner("Orchestrating Planner → Researcher → Reviewer..."):
                    workflow_state = run_project_workflow(
                        project_id=active_project["project_id"],
                        extra_document=extra_doc_text or None,
                        max_steps=int(max_steps_override),
                    )
                st.session_state["last_workflow_state"] = workflow_state
                active_project = get_project(active_project["project_id"])
                tasks = get_tasks_for_project(active_project["project_id"])
                _render_status_alert(active_project["status"])
                if workflow_state.get("step_trace"):
                    st.markdown("**Execution Step Summary:**")
                    st.dataframe(
                        pd.DataFrame(workflow_state["step_trace"]),
                        width="stretch",
                        hide_index=True,
                    )
            else:
                _render_status_alert(active_project["status"])

            st.divider()
            if not tasks:
                st.info("Click **Run Multi-Agent Companion** above to generate tasks, notes, and review.")
            else:
                # 1. Planner Breakdown + Interactive Preparation Checklist
                st.subheader("🗓️ Planner Agent — Interactive Preparation Checklist")
                planner_tasks = [t for t in tasks if t["agent_name"] == "Planner"]
                if planner_tasks:
                    checked_count = 0
                    for idx, task_row in enumerate(planner_tasks):
                        ck_key = f"chk_{active_project['project_id']}_{task_row['task_id']}"
                        if st.checkbox(
                            f"{task_row['task_description']}",
                            key=ck_key,
                        ):
                            checked_count += 1
                    st.progress(
                        checked_count / len(planner_tasks),
                        text=f"Student Readiness Progress: {checked_count}/{len(planner_tasks)} tasks checked off",
                    )

                    with st.expander("View Raw Planner Task Table (`agent_tasks`)"):
                        st.dataframe(
                            pd.DataFrame(planner_tasks)[
                                ["task_id", "task_description", "task_status", "output"]
                            ],
                            width="stretch",
                            hide_index=True,
                        )
                else:
                    st.caption("No Planner tasks recorded yet.")

                col_res, col_rev = st.columns(2, gap="large")

                # 2. Researcher Output
                with col_res:
                    st.subheader("🔎 Researcher Agent — Grounded Notes")
                    research_data = _parse_research_output(tasks)
                    if research_data is None:
                        st.caption("Researcher has not run yet.")
                    elif research_data["status"] == "missing":
                        st.warning(research_data["missing_reason"])
                    else:
                        for note in research_data["notes"]:
                            st.markdown(f"- {note}")
                        if research_data["sources"]:
                            st.markdown("**Grounded Source References:**")
                            for src in research_data["sources"]:
                                st.markdown(
                                    f'<div class="cc-source-card">'
                                    f'<strong>{SVG_ICONS["book"]} {html.escape(src.get("doc_id", ""))}</strong> — '
                                    f'{html.escape(src.get("title", ""))}<br/>'
                                    f'<span style="font-size:0.8rem;color:#475569;">'
                                    f'Source: {html.escape(src.get("location", ""))}</span>'
                                    f"</div>",
                                    unsafe_allow_html=True,
                                )

                # 3. Reviewer Output
                with col_rev:
                    st.subheader("🛡️ Reviewer Agent — Quality Scorecard")
                    last_state = st.session_state.get("last_workflow_state")
                    state_matches = (
                        isinstance(last_state, dict)
                        and last_state.get("project", {}).get("project_id")
                        == active_project["project_id"]
                        and last_state.get("review")
                    )
                    if state_matches:
                        review = last_state["review"]
                        checks = review.get("checks", {})
                        c1, c2, c3 = st.columns(3)
                        c1.metric(
                            "Covers Goal", "Yes ✅" if checks.get("covers_goal") else "No ❌"
                        )
                        c2.metric(
                            "Actionable",
                            "Yes ✅" if checks.get("has_actionable_tasks") else "No ❌",
                        )
                        c3.metric(
                            "Sources",
                            "Yes ✅" if checks.get("has_source_references") else "No ❌",
                        )
                        if review.get("verdict") == "approved":
                            st.success(review.get("feedback", ""))
                        else:
                            st.warning(review.get("feedback", ""))
                    else:
                        reviewer_row = _parse_reviewer_latest(tasks)
                        if reviewer_row is None:
                            st.caption("Reviewer has not run yet.")
                        elif reviewer_row["task_status"] == "completed":
                            st.success(reviewer_row["output"])
                        else:
                            st.warning(reviewer_row["output"])

    # ------------------------------------------------------------------
    # TAB 3: Trace & Final Plan
    # ------------------------------------------------------------------
    with tab_trace:
        if active_project is None:
            st.info("Select a project in **1. Projects & Setup** to inspect its trace.")
        else:
            pid = active_project["project_id"]
            messages = get_messages(pid)
            tasks = get_tasks_for_project(pid)
            result = get_result(pid)

            col_trace, col_plan = st.columns([1, 1.15], gap="large")

            with col_trace:
                st.subheader(f"💬 Orchestrator Message Trace (#{pid})")
                if not messages:
                    st.info("No agent messages recorded yet. Run the workflow in Tab 2.")
                else:
                    agent_colors = {
                        "Orchestrator": "#7c3aed",
                        "Planner": "#4f46e5",
                        "Researcher": "#0284c7",
                        "Reviewer": "#059669",
                    }
                    for msg in messages:
                        accent = agent_colors.get(msg["from_agent"], "#6366f1")
                        st.markdown(
                            f'<div class="cc-msg" style="border-left-color:{accent};">'
                            f'<div class="cc-msg-meta">'
                            f'<span>#{msg["message_id"]} · {html.escape(msg["from_agent"])} → '
                            f'{html.escape(msg["to_agent"])}</span>'
                            f'<span>{html.escape(msg["created_at"])}</span>'
                            f"</div>"
                            f'<div class="cc-msg-text">{html.escape(msg["message_content"])}</div>'
                            f"</div>",
                            unsafe_allow_html=True,
                        )

                    with st.expander("View Raw `agent_messages` & `agent_tasks` Tables"):
                        st.dataframe(
                            pd.DataFrame(messages), width="stretch", hide_index=True
                        )
                        if tasks:
                            st.dataframe(
                                pd.DataFrame(tasks), width="stretch", hide_index=True
                            )

            with col_plan:
                st.subheader("📄 Final Combined Preparation Plan")
                if result is None:
                    st.info("No saved result yet. Run the workflow in Tab 2.")
                else:
                    st.caption(f"Saved At: `{result['created_at']}`")
                    st.info(f"**Reviewer Feedback:** {result['reviewer_feedback']}")
                    st.markdown(result["final_plan"])

                    dl1, dl2 = st.columns(2)
                    dl1.download_button(
                        label="⬇️ Download Plan (.md)",
                        data=result["final_plan"],
                        file_name=f"campus_companion_project_{pid}.md",
                        mime="text/markdown",
                        width="stretch",
                    )
                    export_payload = json.dumps(
                        {
                            "project": active_project,
                            "result": result,
                            "tasks": tasks,
                            "messages": messages,
                        },
                        indent=2,
                        ensure_ascii=False,
                    )
                    dl2.download_button(
                        label="⬇️ Export Full Trace (.json)",
                        data=export_payload,
                        file_name=f"campus_companion_project_{pid}_trace.json",
                        mime="application/json",
                        width="stretch",
                    )

    # ------------------------------------------------------------------
    # TAB 4: Knowledge Base & Insights
    # ------------------------------------------------------------------
    with tab_kb:
        st.subheader("📚 Local Knowledge Base Explorer (`knowledge_base/*.json`)")
        kb_search = st.text_input(
            "Search Knowledge Base by keyword, tag, or doc_id",
            placeholder="e.g., hackathon, iot, pitch, seminar, KB-DEMO-01",
        ).strip().lower()

        filtered_kb = [
            e
            for e in kb_entries
            if not kb_search
            or kb_search in str(e.get("doc_id", "")).lower()
            or kb_search in str(e.get("title", "")).lower()
            or kb_search in str(e.get("content", "")).lower()
            or any(kb_search in str(t).lower() for t in e.get("tags", []))
        ]

        if not filtered_kb:
            st.warning("No matching knowledge base documents found.")
        else:
            kb_cols = st.columns(2, gap="medium")
            for idx, entry in enumerate(filtered_kb):
                tags_html = " ".join(
                    f'<span class="cc-status-badge" style="background:#e0f2fe;color:#075985;margin-right:4px;">'
                    f"#{html.escape(str(t))}</span>"
                    for t in entry.get("tags", [])
                )
                with kb_cols[idx % 2]:
                    st.markdown(
                        f'<div class="cc-card">'
                        f'<div class="cc-card-head">{SVG_ICONS["book"]} '
                        f'<span>{html.escape(entry.get("doc_id", ""))} — '
                        f'{html.escape(entry.get("title", ""))}</span></div>'
                        f'<div class="cc-card-body">{html.escape(entry.get("content", ""))}'
                        f'<div style="margin-top:0.55rem;">{tags_html}</div>'
                        f'<div style="margin-top:0.45rem;font-size:0.78rem;color:#64748b;">'
                        f'Source: {html.escape(entry.get("source", ""))}</div>'
                        f"</div></div>",
                        unsafe_allow_html=True,
                    )

        st.divider()
        st.subheader("📊 Campus Projects Status Overview & Database Snapshot")
        if projects:
            status_counts = (
                pd.Series([_status_label(p["status"]) for p in projects])
                .value_counts()
                .rename_axis("Status")
                .reset_index(name="Projects")
            )
            c_chart, c_table = st.columns([1, 1.5], gap="large")
            with c_chart:
                st.bar_chart(status_counts.set_index("Status"))
            with c_table:
                st.dataframe(
                    pd.DataFrame(projects), width="stretch", hide_index=True
                )
        else:
            st.caption("No rows in `projects` table.")


def main() -> None:
    """Entrypoint: render landing login page or authenticated workspace."""
    st.set_page_config(
        page_title="Campus Companion AI — Multi-Agent Workspace",
        page_icon="🎓",
        layout="wide",
    )
    _inject_custom_css()
    init_db()

    mode = get_mode()
    default_max_steps = get_max_steps()
    projects = list_projects()

    student_user = st.session_state.get("student_user")
    if not student_user:
        _render_landing_page(mode=mode, projects=projects)
    else:
        _render_workspace(
            student_user=student_user,
            mode=mode,
            default_max_steps=default_max_steps,
        )


if __name__ == "__main__":
    main()
