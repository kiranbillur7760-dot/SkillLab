"""Beginner-friendly helper functions shared across Streamlit UI pages."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import streamlit as st

from database.db import get_project, list_projects
from ui.styles import status_badge_html

KB_DIR = Path(__file__).resolve().parent.parent / "knowledge_base"


def load_knowledge_base(kb_dir: Path = KB_DIR) -> list[dict[str, Any]]:
    """Read all local JSON documents from knowledge_base/ for display in Research."""
    documents: list[dict[str, Any]] = []
    if not kb_dir.exists():
        return documents

    for json_file in sorted(kb_dir.glob("*.json")):
        try:
            raw = json.loads(json_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue

        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, dict):
                    documents.append(
                        {
                            "file": json_file.name,
                            "doc_id": str(entry.get("doc_id", "")),
                            "title": str(entry.get("title", "")),
                            "tags": [str(tag) for tag in entry.get("tags", [])],
                            "content": str(entry.get("content", "")),
                            "source": str(entry.get("source", "")),
                        }
                    )
    return documents


def parse_latest_agent_rows(
    tasks: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any] | None], dict[str, dict[str, Any] | None]]:
    """
    Return two dictionaries keyed by agent name ('Planner', 'Researcher', 'Reviewer'):
    1. latest_rows: the most recent database row from agent_tasks
    2. latest_json: the parsed JSON output dict (or None if empty/non-JSON)
    """
    latest_rows: dict[str, dict[str, Any] | None] = {
        "Planner": None,
        "Researcher": None,
        "Reviewer": None,
    }
    latest_json: dict[str, dict[str, Any] | None] = {
        "Planner": None,
        "Researcher": None,
        "Reviewer": None,
    }

    for row in tasks:
        agent_name = str(row.get("agent_name", ""))
        if agent_name not in latest_rows:
            continue
        latest_rows[agent_name] = row

        raw_output = str(row.get("output") or "").strip()
        if not raw_output:
            continue
        try:
            parsed = json.loads(raw_output)
            if isinstance(parsed, dict):
                latest_json[agent_name] = parsed
        except json.JSONDecodeError:
            continue

    return latest_rows, latest_json


def map_agent_display_status(task_row: dict[str, Any] | None) -> tuple[str, str]:
    """
    Convert an agent_tasks row into a clear status tuple: (css_key, label).
    Uses the clear SaaS labels: Idle, Running, Completed, Failed.
    """
    if task_row is None:
        return "idle", "Idle"

    raw_status = str(task_row.get("task_status", "")).lower()
    if raw_status == "pending":
        return "running", "Running"
    if raw_status == "failed":
        return "failed", "Failed"
    if raw_status == "completed":
        return "completed", "Completed"
    if raw_status in {"missing_info", "needs_improvement"}:
        return raw_status, f"Completed ({raw_status.replace('_', ' ')})"
    return "idle", "Idle"


def summarize_agent_output(agent_name: str, task_row: dict[str, Any] | None) -> str:
    """Create a short one-line plain-English summary of an agent's latest output."""
    if task_row is None:
        return f"No {agent_name} task has been executed for this project yet."

    raw_status = str(task_row.get("task_status", ""))
    raw_output = str(task_row.get("output") or "").strip()

    if raw_status == "failed":
        return raw_output or f"{agent_name} failed during execution."
    if not raw_output:
        return "No output saved."

    try:
        parsed = json.loads(raw_output)
    except json.JSONDecodeError:
        return raw_output[:160]

    if agent_name == "Planner":
        task_count = len(parsed.get("tasks", []))
        return f"Created {task_count} task(s). {parsed.get('summary', '')}".strip()
    if agent_name == "Researcher":
        if parsed.get("status") == "found":
            notes_count = len(parsed.get("notes", []))
            sources_count = len(parsed.get("sources", []))
            return f"Found {notes_count} note(s) from {sources_count} source reference(s)."
        return str(parsed.get("missing_reason", "No matching sources found."))
    if agent_name == "Reviewer":
        verdict = str(parsed.get("verdict", "needs_improvement")).replace("_", " ").title()
        return f"Verdict: {verdict}. {parsed.get('feedback', '')}".strip()

    return raw_output[:160]


def format_project_option(project: dict[str, Any]) -> str:
    """Format a project dictionary for dropdown selectboxes."""
    return (
        f"#{project['project_id']} | {project['student_name']} | "
        f"{project['event_name']} | {project['topic']} [{project['status']}]"
    )


def select_active_project(
    label: str = "Active Project", key: str = "global_project_select"
) -> dict[str, Any] | None:
    """
    Render a project selector synced with st.session_state['selected_project_id'].
    Returns the selected project dictionary or None if the database is empty.
    """
    projects = list_projects()
    if not projects:
        return None

    project_ids = [p["project_id"] for p in projects]
    current_id = st.session_state.get("selected_project_id")
    if current_id not in project_ids:
        current_id = project_ids[0]
        st.session_state["selected_project_id"] = current_id

    # Keep each page's widget key synced with the shared selected_project_id.
    st.session_state[key] = current_id
    options = {p["project_id"]: format_project_option(p) for p in projects}

    def _sync_selected_project() -> None:
        st.session_state["selected_project_id"] = st.session_state[key]

    chosen_id = st.selectbox(
        label,
        options=project_ids,
        format_func=lambda pid: options[pid],
        key=key,
        on_change=_sync_selected_project,
    )
    st.session_state["selected_project_id"] = chosen_id
    return get_project(chosen_id)


def render_kpi_grid(cards: list[tuple[str, str | int, str]]) -> None:
    """
    Render 4 equal-height SaaS KPI cards in a responsive CSS grid.
    Each card tuple is (label, value, footnote).
    """
    boxes = []
    for label, value, footnote in cards:
        boxes.append(
            '<div class="kpi-box">'
            f'<div class="kpi-label">{html.escape(str(label))}</div>'
            f'<div class="kpi-val">{html.escape(str(value))}</div>'
            f'<div class="kpi-foot">{html.escape(str(footnote))}</div>'
            "</div>"
        )
    st.markdown(f'<div class="kpi-grid">{"".join(boxes)}</div>', unsafe_allow_html=True)


def render_segmented_breakdown(items: list[tuple[str, int, str]], empty_text: str) -> None:
    """
    Render a clean horizontal breakdown bar and aligned legend from real counts.
    Each item tuple is (label, count, hex_color).
    """
    total = sum(count for _, count, _ in items)
    if total == 0:
        st.info(empty_text)
        return

    bar_parts = []
    legend_rows = []
    for label, count, color in items:
        if count > 0:
            pct = (count / total) * 100
            bar_parts.append(
                f'<div title="{html.escape(label)}: {count}" '
                f'style="width:{pct:.1f}%;background:{color};height:100%;"></div>'
            )
        legend_rows.append(
            '<div style="display:flex;justify-content:space-between;align-items:center;'
            'padding:5px 0;border-bottom:1px solid #202632;font-size:0.84rem;">'
            f'<span style="display:flex;align-items:center;gap:8px;color:#929BAA;">'
            f'<span style="width:9px;height:9px;border-radius:2px;background:{color};display:inline-block;"></span>'
            f'{html.escape(label)}</span>'
            f'<span style="font-family:JetBrains Mono,monospace;color:#F3F5F8;">{count}</span>'
            "</div>"
        )

    st.markdown(
        '<div style="display:flex;height:9px;border-radius:999px;overflow:hidden;'
        'background:#0D1017;margin-bottom:12px;">'
        + "".join(bar_parts)
        + "</div>"
        + "".join(legend_rows),
        unsafe_allow_html=True,
    )


def render_agent_cards_html(
    latest_rows: dict[str, dict[str, Any] | None],
    descriptions: dict[str, str],
) -> None:
    """Render 3 equal-height agent cards in CSS grid (no ragged Streamlit column heights)."""
    cards = []
    for agent_name in ("Planner", "Researcher", "Reviewer"):
        row = latest_rows[agent_name]
        css_key, status_label = map_agent_display_status(row)
        summary = summarize_agent_output(agent_name, row)
        if len(summary) > 120:
            summary = summary[:117] + "..."
        cards.append(
            '<div class="saas-card">'
            "<div>"
            '<div class="saas-card-head">'
            f'<span class="saas-card-title">{html.escape(agent_name)}</span>'
            + status_badge_html(css_key, status_label)
            + "</div>"
            f'<div class="saas-card-sub" style="margin-top:4px;">{html.escape(descriptions[agent_name])}</div>'
            "</div>"
            f'<div class="saas-card-body">{html.escape(summary)}</div>'
            "</div>"
        )
    st.markdown(f'<div class="saas-card-grid-3">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_workflow_stepper_html(latest_rows: dict[str, dict[str, Any] | None]) -> None:
    """Render the horizontal 3-stage Planner -> Researcher -> Reviewer stepper cleanly."""
    steps = []
    for idx, agent_name in enumerate(("Planner", "Researcher", "Reviewer"), start=1):
        row = latest_rows[agent_name]
        css_key, status_label = map_agent_display_status(row)
        summary = summarize_agent_output(agent_name, row)

        tone_cls = ""
        if css_key == "completed":
            tone_cls = "completed"
        elif css_key in {"needs_improvement", "missing_info"}:
            tone_cls = "warning"
        elif css_key == "failed":
            tone_cls = "failed"
        elif css_key == "running":
            tone_cls = "running"

        steps.append(
            f'<div class="step-box {tone_cls}">'
            '<div class="saas-card-head" style="margin-bottom:6px;">'
            f'<span style="font-family:JetBrains Mono,monospace;font-size:0.74rem;color:#929BAA;">STAGE 0{idx}</span>'
            + status_badge_html(css_key, status_label)
            + "</div>"
            f'<div class="saas-card-title" style="margin-bottom:4px;">{html.escape(agent_name)}</div>'
            f'<div class="saas-card-body" style="color:#929BAA;">{html.escape(summary)}</div>'
            "</div>"
        )
    st.markdown(f'<div class="stepper-grid">{"".join(steps)}</div>', unsafe_allow_html=True)
