"""Plain verification script (no Streamlit) for testing Planner, Researcher, and Reviewer."""

from __future__ import annotations

import json
import os
from typing import Any

# Force mock mode for deterministic offline agent testing.
os.environ["CAMPUS_MODE"] = "mock"

from agents.llm_client import get_mode
from agents.planner import run_planner
from agents.researcher import run_researcher
from agents.reviewer import run_reviewer
from database.db import init_db, list_projects
from seed_data import seed_sample_projects


def _print_json(label: str, data: dict[str, Any]) -> None:
    """Pretty-print an agent's structured JSON response."""
    print(f"\n--- {label} ---")
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _build_draft_plan(plan: dict[str, Any], research: dict[str, Any]) -> dict[str, Any]:
    """Combine Planner tasks and Researcher findings into a draft plan for the Reviewer."""
    return {
        "summary": plan["summary"],
        "tasks": plan["tasks"],
        "research": research,
    }


def main() -> None:
    """Load the 3 seeded projects and verify each agent's behaviour in mock mode."""
    print(f"Running test_agents.py in mode: {get_mode().upper()}")

    init_db()
    projects = sorted(list_projects(), key=lambda p: p["project_id"])
    if len(projects) < 3:
        print("Database has fewer than 3 projects; running seed_sample_projects()...")
        seed_sample_projects()
        projects = sorted(list_projects(), key=lambda p: p["project_id"])

    summary_results: list[str] = []

    for project in projects[:3]:
        pid = project["project_id"]
        student = project["student_name"]
        topic = project["topic"]

        print("\n" + "=" * 72)
        print(f"PROJECT #{pid}: {student} | {project['event_name']} | {topic}")
        print(f"Expected Outcome: {project['expected_outcome']}")
        print("=" * 72)

        # Pass 1: Planner -> Researcher -> Draft -> Reviewer
        plan_1 = run_planner(project)
        _print_json("Pass 1 - Planner Output", plan_1)

        research_tasks_1 = [t for t in plan_1["tasks"] if t["category"] == "research"]
        research_1 = run_researcher(project, research_tasks_1)
        _print_json("Pass 1 - Researcher Output", research_1)

        draft_1 = _build_draft_plan(plan_1, research_1)
        review_1 = run_reviewer(project, draft_1)
        _print_json("Pass 1 - Reviewer Output", review_1)

        # Revision pass when Reviewer requests improvement and research exists (Project 3)
        review_2 = None
        if review_1["verdict"] == "needs_improvement" and research_1["status"] == "found":
            plan_2 = run_planner(
                project,
                reviewer_feedback=review_1["feedback"],
                requested_changes=review_1["requested_changes"],
            )
            _print_json("Pass 2 (Revision) - Planner Output", plan_2)

            research_tasks_2 = [t for t in plan_2["tasks"] if t["category"] == "research"]
            research_2 = run_researcher(project, research_tasks_2)
            _print_json("Pass 2 (Revision) - Researcher Output", research_2)

            draft_2 = _build_draft_plan(plan_2, research_2)
            review_2 = run_reviewer(project, draft_2)
            _print_json("Pass 2 (Revision) - Reviewer Output", review_2)

        # Evaluate against expected scenario criteria
        if student == "Aarav Nair":
            passed = (
                research_1["status"] == "found"
                and review_1["verdict"] == "approved"
            )
            desc = "research found, approved on pass 1"
        elif student == "Priya Sharma":
            passed = (
                research_1["status"] == "missing"
                and review_1["checks"]["has_source_references"] is False
            )
            desc = "research missing, Reviewer reports has_source_references false"
        elif student == "Rohan Kulkarni":
            passed = (
                research_1["status"] == "found"
                and review_1["verdict"] == "needs_improvement"
                and review_2 is not None
                and review_2["verdict"] == "approved"
            )
            desc = "research found, needs_improvement on pass 1, approved on pass 2"
        else:
            passed = False
            desc = "unexpected seeded student"

        status_label = "PASS" if passed else "FAIL"
        line = f"[{status_label}] Project {pid} ({student}): {desc}"
        summary_results.append(line)

    print("\n" + "=" * 72)
    print("TEST SUMMARY")
    print("=" * 72)
    for line in summary_results:
        print(line)


if __name__ == "__main__":
    main()
