"""Reviewer Agent: validates goal coverage, task actionability, and source citations."""

from __future__ import annotations

import math
import re
from typing import Any

from agents.llm_client import call_llm, get_mode

REVIEWER_SYSTEM_PROMPT = (
    "You are the Reviewer Agent for a Campus Companion assistant. Evaluate the supplied "
    "'draft_plan' against three strict criteria: (1) it directly covers all key "
    "deliverables in the student's 'expected_outcome', (2) every task starts with an "
    "action verb and is specific and actionable, and (3) research notes include real "
    "source references. If any criterion fails, set 'verdict' to 'needs_improvement' and "
    "list concrete fixes in 'requested_changes'. Return ONLY valid JSON with keys "
    "'verdict' ('approved' or 'needs_improvement'), 'checks' (object with booleans "
    "'covers_goal', 'has_actionable_tasks', 'has_source_references'), 'feedback' "
    "(string), and 'requested_changes' (array of strings). Do NOT rewrite the full plan."
)

# Grammar words and generic delivery verbs ignored when extracting deliverable keywords.
DELIVERABLE_STOPWORDS = {
    "a",
    "an",
    "and",
    "after",
    "before",
    "build",
    "create",
    "deliver",
    "demo",
    "for",
    "in",
    "into",
    "make",
    "of",
    "on",
    "or",
    "prepare",
    "present",
    "project",
    "system",
    "the",
    "to",
    "with",
    "working",
    "3-minute",
}

ACTION_VERBS = {
    "build",
    "check",
    "collect",
    "complete",
    "configure",
    "create",
    "deliver",
    "design",
    "draft",
    "gather",
    "identify",
    "implement",
    "organize",
    "outline",
    "practice",
    "prepare",
    "present",
    "record",
    "rehearse",
    "research",
    "review",
    "run",
    "test",
    "verify",
    "write",
}

VAGUE_PHRASES = ("prepare well", "do stuff", "work hard", "study well", "be ready")


def _extract_deliverables(expected_outcome: str) -> list[str]:
    """Split expected_outcome on commas and 'and' into individual deliverable phrases."""
    cleaned = expected_outcome.strip().rstrip(".")
    parts = re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", cleaned, flags=re.IGNORECASE)
    return [part.strip() for part in parts if part.strip()]


def _keywords_for_text(text: str) -> set[str]:
    """Extract lowercase alphanumeric/hyphen keywords ignoring deliverable stopwords."""
    tokens = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())
    return {
        tok
        for tok in tokens
        if len(tok) > 1 and tok not in DELIVERABLE_STOPWORDS
    }


def _check_covers_goal(
    expected_outcome: str, tasks: list[dict[str, Any]]
) -> tuple[bool, list[str]]:
    """
    Verify that each deliverable in expected_outcome has its main keywords represented
    in at least one task description.
    """
    deliverables = _extract_deliverables(expected_outcome)
    if not deliverables:
        return False, ["Specify a clear expected outcome with concrete deliverables."]

    task_token_sets = [
        set(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", str(t.get("description", "")).lower()))
        for t in tasks
    ]
    combined_task_tokens: set[str] = set().union(*task_token_sets) if task_token_sets else set()

    uncovered: list[str] = []
    for deliverable in deliverables:
        keywords = _keywords_for_text(deliverable)
        if not keywords:
            continue

        matched_count = len(keywords & combined_task_tokens)
        # Require all keywords for 1-word deliverables, or at least 60% for multi-word deliverables.
        required_matches = 1 if len(keywords) == 1 else math.ceil(0.6 * len(keywords))
        if matched_count < required_matches:
            uncovered.append(
                f"Add a concrete task to cover deliverable: '{deliverable}'."
            )

    return (len(uncovered) == 0), uncovered


def _check_actionable_tasks(tasks: list[dict[str, Any]]) -> tuple[bool, list[str]]:
    """Verify every task starts with an action verb and is specific (not vague)."""
    if not tasks:
        return False, ["Add at least one actionable task to the plan."]

    issues: list[str] = []
    for idx, task in enumerate(tasks, start=1):
        desc = str(task.get("description", "")).strip()
        if len(desc) < 15:
            issues.append(f"Expand task #{idx} into a specific, measurable step.")
            continue

        first_word = re.findall(r"[a-z]+", desc.lower())
        if not first_word or first_word[0] not in ACTION_VERBS:
            issues.append(
                f"Rewrite task #{idx} ('{desc}') to start with a clear action verb."
            )
            continue

        lowered = desc.lower()
        if any(phrase in lowered for phrase in VAGUE_PHRASES):
            issues.append(f"Replace vague wording in task #{idx} ('{desc}').")

    return (len(issues) == 0), issues


def _check_source_references(research: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify the Researcher output includes at least one grounded source reference."""
    status = str(research.get("status", "")).strip().lower()
    sources = research.get("sources", [])
    if status == "found" and isinstance(sources, list) and len(sources) > 0:
        return True, []

    return False, [
        "Include valid source references from the local knowledge base or an approved input document."
    ]


def run_reviewer(
    project: dict[str, Any],
    draft_plan: dict[str, Any],
) -> dict[str, Any]:
    """
    Evaluate the combined draft plan against goal coverage, actionability, and citations.

    draft_plan expects keys:
    - 'tasks': list of Planner task dicts
    - 'research': Researcher output dict
    """
    expected_outcome = str(project.get("expected_outcome", "")).strip()
    tasks = draft_plan.get("tasks", [])
    research = draft_plan.get("research", {})

    mode = get_mode()
    if mode == "llm":
        payload = {
            "event_name": project.get("event_name", ""),
            "topic": project.get("topic", ""),
            "expected_outcome": expected_outcome,
            "draft_plan": draft_plan,
        }
        raw = call_llm(REVIEWER_SYSTEM_PROMPT, payload)
        verdict = str(raw.get("verdict", "needs_improvement")).strip().lower()
        if verdict not in {"approved", "needs_improvement"}:
            verdict = "needs_improvement"
        checks = raw.get("checks", {})
        return {
            "verdict": verdict,
            "checks": {
                "covers_goal": bool(checks.get("covers_goal", False)),
                "has_actionable_tasks": bool(checks.get("has_actionable_tasks", False)),
                "has_source_references": bool(checks.get("has_source_references", False)),
            },
            "feedback": str(raw.get("feedback", "")).strip(),
            "requested_changes": [
                str(c).strip() for c in raw.get("requested_changes", []) if str(c).strip()
            ],
        }

    # Rule-based Mock Mode (real checks on outcome, tasks, and sources)
    covers_goal, goal_issues = _check_covers_goal(expected_outcome, tasks)
    has_actionable_tasks, task_issues = _check_actionable_tasks(tasks)
    has_source_references, source_issues = _check_source_references(research)

    requested_changes = goal_issues + task_issues + source_issues
    all_passed = covers_goal and has_actionable_tasks and has_source_references

    if all_passed:
        verdict = "approved"
        feedback = (
            "Approved: all expected outcome deliverables are covered by actionable tasks "
            "and backed by valid source references."
        )
    else:
        verdict = "needs_improvement"
        failed_parts = []
        if not covers_goal:
            failed_parts.append("missing deliverable coverage")
        if not has_actionable_tasks:
            failed_parts.append("non-actionable tasks")
        if not has_source_references:
            failed_parts.append("missing source references")
        feedback = (
            "Needs improvement due to " + ", ".join(failed_parts) + ". "
            + " ".join(requested_changes)
        )

    return {
        "verdict": verdict,
        "checks": {
            "covers_goal": covers_goal,
            "has_actionable_tasks": has_actionable_tasks,
            "has_source_references": has_source_references,
        },
        "feedback": feedback,
        "requested_changes": requested_changes,
    }
