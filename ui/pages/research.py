"""Page 5: Research — Researcher findings, source citations, and local KB browser."""

from __future__ import annotations

import html
import streamlit as st

from database.db import get_tasks_for_project
from ui.helpers import (
    load_knowledge_base,
    parse_latest_agent_rows,
    select_active_project,
)
from ui.styles import render_page_header, status_badge_html


def render() -> None:
    """Render the Research workspace showing grounded findings and local KB documents."""
    render_page_header(
        "Research",
        "Explore Researcher outputs, source citations, and local knowledge base documents.",
    )

    project = select_active_project("Select Project", key="research_project_select")

    if project is not None:
        with st.container(border=True):
            c1, c2 = st.columns([3.5, 1])
            c1.markdown(f"**Related Project #{project['project_id']} — {project['topic']}**")
            c1.caption(f"{project['student_name']} · {project['event_name']}")
            c2.markdown(status_badge_html(project["status"]), unsafe_allow_html=True)

            tasks = get_tasks_for_project(project["project_id"])
            _, latest_json = parse_latest_agent_rows(tasks)
            researcher_out = latest_json.get("Researcher")

            st.divider()
            st.markdown("**Researcher Findings & Source References**")
            if researcher_out is None:
                st.info("No Researcher output saved yet for this project. Run the workflow first.")
            elif researcher_out.get("status") == "missing" or not researcher_out.get("sources"):
                reason = researcher_out.get(
                    "missing_reason",
                    "No matching documents found in the local knowledge base.",
                )
                st.warning(f"Research Gap: {reason}")
                if st.button("Provide Approved Document in Workflow Runs", key="res_go_wf"):
                    st.session_state["active_page"] = "Workflow Runs"
                    st.rerun()
            else:
                left_col, right_col = st.columns(2)
                with left_col:
                    st.markdown("**Findings**")
                    for idx, note in enumerate(researcher_out.get("notes", []), start=1):
                        st.write(f"{idx}. {note}")
                with right_col:
                    st.markdown("**Source References**")
                    src_cards = []
                    for src in researcher_out.get("sources", []):
                        src_cards.append(
                            '<div class="saas-card" style="margin-bottom:8px;">'
                            f'<div class="saas-card-title">[{html.escape(str(src.get("doc_id", "KB")))}] {html.escape(str(src.get("title", "Untitled")))}</div>'
                            f'<div class="saas-card-sub">{html.escape(str(src.get("location", "Local KB")))}</div>'
                            "</div>"
                        )
                    st.markdown("".join(src_cards), unsafe_allow_html=True)

    st.write("")
    kb_docs = load_knowledge_base()
    with st.container(border=True):
        filter_col1, filter_col2 = st.columns([2.5, 1])
        query = filter_col1.text_input(
            "Filter Knowledge Base",
            placeholder="Search by keyword, tag, or doc_id...",
            key="kb_search_input",
        ).strip().lower()
        filter_col2.metric("Local KB Documents", len(kb_docs))

        matched_docs = [
            doc
            for doc in kb_docs
            if not query
            or query in f"{doc['doc_id']} {doc['title']} {' '.join(doc['tags'])} {doc['content']}".lower()
        ]

        if not matched_docs:
            st.info("No knowledge base entries match your filter.")
        else:
            for doc in matched_docs:
                with st.expander(f"[{doc['doc_id']}] {doc['title']} ({doc['file']})", expanded=False):
                    st.write(doc["content"])
                    st.caption(f"Tags: {', '.join(doc['tags'])}")
                    st.caption(f"Source: {doc['source']}")
