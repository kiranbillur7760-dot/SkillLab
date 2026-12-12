"""Planner Agent: breaks an event preparation goal into research, preparation, and review tasks."""

from __future__ import annotations

from typing import Any

from agents.llm_client import call_llm, get_mode

PLANNER_SYSTEM_PROMPT = (
    "You are the Planner Agent for a Campus Companion assistant. Your job is to turn a "
    "student's event preparation goal into a practical, step-by-step plan split into "
    "'research', 'preparation', and 'review' tasks. If reviewer_feedback or "
    "requested_changes are provided, keep valid steps and add concrete tasks to fix every "
    "specific gap mentioned. Return ONLY valid JSON with keys 'summary' (string) and "
    "'tasks' (array of objects with 'category', 'description', 'priority'). "
    "Do NOT invent facts, statistics, or source citations. Do NOT answer research "
    "questions yourself. Do NOT write vague tasks like 'prepare well'."
)

VALID_TASK_CATEGORIES = {"research", "preparation", "review"}
VALID_TASK_PRIORITIES = {"high", "medium"}


def _detect_event_type(event_name: str) -> str:
    """Classify the event name into a simple category for rule-based planning."""
    lowered = event_name.lower()
    if "hackathon" in lowered:
        return "hackathon"
    if "seminar" in lowered or "talk" in lowered:
        return "seminar"
    if "demo" in lowered or "expo" in lowered or "demonstration" in lowered:
        return "demo"
    return "general"


def _build_initial_mock_tasks(topic: str, event_name: str) -> list[dict[str, str]]:
    """
    Build 5 concrete Pass-1 tasks from TOPIC and event type ONLY.
    Deliberately does not read expected_outcome so the Reviewer can genuinely check goal coverage.
    """
    event_type = _detect_event_type(event_name)

    if event_type == "hackathon":
        return [
            {
                "category": "research",
                "description": f"Research technical constraints and core requirements for {topic}.",
                "priority": "high",
            },
            {
                "category": "research",
                "description": "Identify hackathon judging criteria and milestone checkpoints for the event.",
                "priority": "medium",
            },
            {
                "category": "preparation",
                "description": f"Build a working prototype covering the core workflow of {topic}.",
                "priority": "high",
            },
            {
                "category": "preparation",
                "description": f"Prepare the pitch deck and walkthrough script for {topic}.",
                "priority": "high",
            },
            {
                "category": "review",
                "description": f"Verify end-to-end readiness and test {topic} before judging.",
                "priority": "medium",
            },
        ]

    if event_type == "seminar":
        return [
            {
                "category": "research",
                "description": f"Research foundational definitions and core mechanisms of {topic}.",
                "priority": "high",
            },
            {
                "category": "research",
                "description": f"Collect technical examples and reference concepts for {topic}.",
                "priority": "medium",
            },
            {
                "category": "preparation",
                "description": f"Outline the seminar slide presentation structure for {topic}.",
                "priority": "high",
            },
            {
                "category": "preparation",
                "description": f"Draft a concise Q&A summary sheet for {topic}.",
                "priority": "medium",
            },
            {
                "category": "review",
                "description": f"Rehearse presentation timing and verify slide clarity for {topic}.",
                "priority": "medium",
            },
        ]

    if event_type == "demo":
        return [
            {
                "category": "research",
                "description": f"Research core technical setup and evaluation guidelines for {topic}.",
                "priority": "high",
            },
            {
                "category": "research",
                "description": f"Identify hardware or software dependencies for {topic}.",
                "priority": "medium",
            },
            {
                "category": "preparation",
                "description": f"Configure and test the main functionality of {topic}.",
                "priority": "high",
            },
            {
                "category": "preparation",
                "description": f"Organize a step-by-step walkthrough script for {topic}.",
                "priority": "medium",
            },
            {
                "category": "review",
                "description": f"Verify overall stability and complete a dry-run of {topic}.",
                "priority": "medium",
            },
        ]

    return [
        {
            "category": "research",
            "description": f"Research key background concepts and guidelines for {topic}.",
            "priority": "high",
        },
        {
            "category": "preparation",
            "description": f"Prepare the main deliverable outline and checklist for {topic}.",
            "priority": "high",
        },
        {
            "category": "preparation",
            "description": f"Build and test the core demonstration material for {topic}.",
            "priority": "medium",
        },
        {
            "category": "review",
            "description": f"Review completeness and rehearse final delivery for {topic}.",
            "priority": "medium",
        },
    ]


def _task_from_requested_change(change_text: str) -> dict[str, str]:
    """Convert a Reviewer requested_change item into an actionable preparation task."""
    cleaned = change_text.strip().rstrip(".")
    # If Reviewer phrased it as "Add a concrete task to cover deliverable: '<X>'", extract <X>.
    marker = "deliverable:"
    if marker in cleaned.lower():
        idx = cleaned.lower().index(marker) + len(marker)
        deliverable = cleaned[idx:].strip().strip("'\"")
        description = f"Prepare and verify deliverable: {deliverable}."
    elif cleaned.lower().startswith("add "):
        description = f"Prepare {cleaned[4:].strip()}."
    else:
        description = f"Prepare and resolve feedback item: {cleaned}."

    return {
        "category": "preparation",
        "description": description,
        "priority": "high",
    }


def _validate_planner_output(data: dict[str, Any]) -> dict[str, Any]:
    """Ensure LLM or mock output strictly matches the Planner JSON schema."""
    summary = str(data.get("summary", "")).strip()
    raw_tasks = data.get("tasks")
    if not summary or not isinstance(raw_tasks, list) or not raw_tasks:
        raise ValueError("Planner output must include a non-empty 'summary' and 'tasks' list.")

    cleaned_tasks: list[dict[str, str]] = []
    for item in raw_tasks:
        if not isinstance(item, dict):
            continue
        category = str(item.get("category", "preparation")).strip().lower()
        if category not in VALID_TASK_CATEGORIES:
            category = "preparation"
        description = str(item.get("description", "")).strip()
        priority = str(item.get("priority", "medium")).strip().lower()
        if priority not in VALID_TASK_PRIORITIES:
            priority = "medium"
        if description:
            cleaned_tasks.append(
                {
                    "category": category,
                    "description": description,
                    "priority": priority,
                }
            )

    if not cleaned_tasks:
        raise ValueError("Planner produced zero valid tasks.")

    return {"summary": summary, "tasks": cleaned_tasks}


def run_planner(
    project: dict[str, Any],
    reviewer_feedback: str | None = None,
    requested_changes: list[str] | None = None,
) -> dict[str, Any]:
    """
    Generate a structured preparation plan (research, preparation, review tasks).

    In mock mode:
    - Pass 1 builds 4-6 tasks strictly from project['topic'] and event type.
    - Revision pass keeps Pass 1 tasks and appends concrete tasks for each requested_change.
    """
    topic = str(project.get("topic", "")).strip()
    event_name = str(project.get("event_name", "")).strip()
    expected_outcome = str(project.get("expected_outcome", "")).strip()

    if not topic or not event_name:
        raise ValueError("Project must contain 'topic' and 'event_name' for the Planner.")

    mode = get_mode()
    if mode == "llm":
        payload: dict[str, Any] = {
            "student_name": project.get("student_name", ""),
            "event_name": event_name,
            "topic": topic,
            "expected_outcome": expected_outcome,
        }
        if reviewer_feedback:
            payload["reviewer_feedback"] = reviewer_feedback
        if requested_changes:
            payload["requested_changes"] = requested_changes
        raw = call_llm(PLANNER_SYSTEM_PROMPT, payload)
        return _validate_planner_output(raw)

    # Rule-based Mock Mode
    tasks = _build_initial_mock_tasks(topic, event_name)
    is_revision = bool(requested_changes)

    if is_revision and requested_changes:
        existing_descriptions = {t["description"].lower() for t in tasks}
        for change in requested_changes:
            new_task = _task_from_requested_change(change)
            if new_task["description"].lower() not in existing_descriptions:
                tasks.append(new_task)
                existing_descriptions.add(new_task["description"].lower())

        summary = (
            f"Revised preparation plan for '{topic}' ({event_name}), adding "
            f"{len(requested_changes)} task(s) to address Reviewer feedback."
        )
    else:
        summary = (
            f"Initial preparation plan for '{topic}' ({event_name}) split into "
            "research, preparation, and review steps."
        )

    return _validate_planner_output({"summary": summary, "tasks": tasks})
