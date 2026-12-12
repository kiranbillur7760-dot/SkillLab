"""SQLite database setup, validation, and CRUD helpers for Campus Companion."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Store campus_companion.db in the project root directory by default.
BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "campus_companion.db"

# Fixed project status constants used across DB, Orchestrator, and UI.
PROJECT_STATUS_CREATED = "created"
PROJECT_STATUS_IN_PROGRESS = "in_progress"
PROJECT_STATUS_COMPLETED = "completed"
PROJECT_STATUS_NEEDS_REVISION = "needs_revision"
PROJECT_STATUS_STOPPED_STEP_LIMIT = "stopped_step_limit"
PROJECT_STATUS_FAILED = "failed"

VALID_PROJECT_STATUSES = {
    PROJECT_STATUS_CREATED,
    PROJECT_STATUS_IN_PROGRESS,
    PROJECT_STATUS_COMPLETED,
    PROJECT_STATUS_NEEDS_REVISION,
    PROJECT_STATUS_STOPPED_STEP_LIMIT,
    PROJECT_STATUS_FAILED,
}

# Fixed task status constants used across DB, Agents, Orchestrator, and UI.
TASK_STATUS_PENDING = "pending"
TASK_STATUS_COMPLETED = "completed"
TASK_STATUS_MISSING_INFO = "missing_info"
TASK_STATUS_NEEDS_IMPROVEMENT = "needs_improvement"
TASK_STATUS_FAILED = "failed"

VALID_TASK_STATUSES = {
    TASK_STATUS_PENDING,
    TASK_STATUS_COMPLETED,
    TASK_STATUS_MISSING_INFO,
    TASK_STATUS_NEEDS_IMPROVEMENT,
    TASK_STATUS_FAILED,
}

# Length limits for project creation fields.
FIELD_LIMITS = {
    "student_name": (2, 80, "Student Name"),
    "event_name": (3, 100, "Event Name"),
    "topic": (3, 150, "Topic"),
    "expected_outcome": (10, 500, "Expected Outcome"),
}


def _utc_timestamp() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_whitespace(value: str) -> str:
    """Strip outer whitespace and collapse internal runs of whitespace."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.strip().split())


def get_connection(db_path: str | Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open a SQLite connection with foreign-key enforcement enabled."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    # SQLite disables foreign key checks per connection unless explicitly enabled.
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str | Path = DEFAULT_DB_PATH) -> None:
    """Create the four required tables in campus_companion.db if they do not exist."""
    conn = get_connection(db_path)
    try:
        with conn:
            # 1. projects table (includes expected_outcome needed by Planner & Reviewer)
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    project_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_name TEXT NOT NULL,
                    event_name TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    expected_outcome TEXT NOT NULL,
                    status TEXT NOT NULL
                );
                """
            )

            # 2. agent_tasks table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_tasks (
                    task_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    agent_name TEXT NOT NULL,
                    task_description TEXT NOT NULL,
                    task_status TEXT NOT NULL,
                    output TEXT,
                    FOREIGN KEY (project_id) REFERENCES projects(project_id)
                );
                """
            )

            # 3. agent_messages table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_messages (
                    message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    from_agent TEXT NOT NULL,
                    to_agent TEXT NOT NULL,
                    message_content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(project_id)
                );
                """
            )

            # 4. project_results table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS project_results (
                    result_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    final_plan TEXT NOT NULL,
                    reviewer_feedback TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(project_id)
                );
                """
            )
    finally:
        conn.close()


def validate_project_input(
    student_name: str,
    event_name: str,
    topic: str,
    expected_outcome: str,
) -> tuple[bool, list[str], dict[str, str]]:
    """
    Validate and clean project form inputs.

    Returns:
        (is_valid, error_messages, cleaned_fields)
    """
    raw_fields = {
        "student_name": student_name,
        "event_name": event_name,
        "topic": topic,
        "expected_outcome": expected_outcome,
    }
    cleaned: dict[str, str] = {}
    errors: list[str] = []

    for field_key, (min_len, max_len, label) in FIELD_LIMITS.items():
        value = _normalize_whitespace(raw_fields[field_key])
        cleaned[field_key] = value

        if not value:
            errors.append(f"{label} is required and cannot be blank.")
            continue

        if len(value) < min_len:
            errors.append(
                f"{label} must be at least {min_len} characters long (currently {len(value)})."
            )
        elif len(value) > max_len:
            errors.append(
                f"{label} must be at most {max_len} characters long (currently {len(value)})."
            )

        # Reject inputs made only of digits, spaces, or punctuation.
        if not any(ch.isalpha() for ch in value):
            errors.append(
                f"{label} must include descriptive text (cannot be only numbers or punctuation)."
            )

    return (len(errors) == 0, errors, cleaned)


def find_duplicate_project(
    student_name: str,
    event_name: str,
    topic: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict[str, Any] | None:
    """
    Check whether a project with the same normalized (student_name, event_name, topic)
    already exists. Uses parameterized queries only.
    """
    norm_student = _normalize_whitespace(student_name).lower()
    norm_event = _normalize_whitespace(event_name).lower()
    norm_topic = _normalize_whitespace(topic).lower()

    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT project_id, student_name, event_name, topic, expected_outcome, status
            FROM projects
            WHERE LOWER(TRIM(student_name)) = ?
              AND LOWER(TRIM(event_name)) = ?
              AND LOWER(TRIM(topic)) = ?
            LIMIT 1;
            """,
            (norm_student, norm_event, norm_topic),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_project(
    student_name: str,
    event_name: str,
    topic: str,
    expected_outcome: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> int:
    """Validate inputs, block duplicates, and insert a new project row."""
    is_valid, errors, cleaned = validate_project_input(
        student_name, event_name, topic, expected_outcome
    )
    if not is_valid:
        raise ValueError(" | ".join(errors))

    existing = find_duplicate_project(
        cleaned["student_name"],
        cleaned["event_name"],
        cleaned["topic"],
        db_path=db_path,
    )
    if existing is not None:
        raise ValueError(
            f"Duplicate project: a project for '{cleaned['student_name']}' "
            f"({cleaned['event_name']} - {cleaned['topic']}) already exists "
            f"(project_id={existing['project_id']})."
        )

    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.execute(
                """
                INSERT INTO projects (
                    student_name, event_name, topic, expected_outcome, status
                )
                VALUES (?, ?, ?, ?, ?);
                """,
                (
                    cleaned["student_name"],
                    cleaned["event_name"],
                    cleaned["topic"],
                    cleaned["expected_outcome"],
                    PROJECT_STATUS_CREATED,
                ),
            )
            return int(cursor.lastrowid)
    finally:
        conn.close()


def get_project(
    project_id: int, db_path: str | Path = DEFAULT_DB_PATH
) -> dict[str, Any] | None:
    """Fetch a single project by project_id."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT project_id, student_name, event_name, topic, expected_outcome, status
            FROM projects
            WHERE project_id = ?;
            """,
            (project_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_projects(db_path: str | Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    """Return all projects ordered newest-first."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT project_id, student_name, event_name, topic, expected_outcome, status
            FROM projects
            ORDER BY project_id DESC;
            """
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def update_project_status(
    project_id: int, status: str, db_path: str | Path = DEFAULT_DB_PATH
) -> bool:
    """Update a project's status using only the fixed allowed status values."""
    if status not in VALID_PROJECT_STATUSES:
        raise ValueError(
            f"Invalid project status '{status}'. Allowed: {sorted(VALID_PROJECT_STATUSES)}"
        )

    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.execute(
                """
                UPDATE projects
                SET status = ?
                WHERE project_id = ?;
                """,
                (status, project_id),
            )
            return cursor.rowcount > 0
    finally:
        conn.close()


def add_task(
    project_id: int,
    agent_name: str,
    task_description: str,
    task_status: str = TASK_STATUS_PENDING,
    output: str = "",
    db_path: str | Path = DEFAULT_DB_PATH,
) -> int:
    """Insert a task row for an agent under a project."""
    if task_status not in VALID_TASK_STATUSES:
        raise ValueError(
            f"Invalid task status '{task_status}'. Allowed: {sorted(VALID_TASK_STATUSES)}"
        )

    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.execute(
                """
                INSERT INTO agent_tasks (
                    project_id, agent_name, task_description, task_status, output
                )
                VALUES (?, ?, ?, ?, ?);
                """,
                (project_id, agent_name.strip(), task_description.strip(), task_status, output),
            )
            return int(cursor.lastrowid)
    finally:
        conn.close()


def update_task(
    task_id: int,
    task_status: str,
    output: str = "",
    db_path: str | Path = DEFAULT_DB_PATH,
) -> bool:
    """Update an existing task's status and output."""
    if task_status not in VALID_TASK_STATUSES:
        raise ValueError(
            f"Invalid task status '{task_status}'. Allowed: {sorted(VALID_TASK_STATUSES)}"
        )

    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.execute(
                """
                UPDATE agent_tasks
                SET task_status = ?, output = ?
                WHERE task_id = ?;
                """,
                (task_status, output, task_id),
            )
            return cursor.rowcount > 0
    finally:
        conn.close()


def get_tasks_for_project(
    project_id: int, db_path: str | Path = DEFAULT_DB_PATH
) -> list[dict[str, Any]]:
    """Return all tasks for a given project in creation order."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT task_id, project_id, agent_name, task_description, task_status, output
            FROM agent_tasks
            WHERE project_id = ?
            ORDER BY task_id ASC;
            """,
            (project_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def add_message(
    project_id: int,
    from_agent: str,
    to_agent: str,
    message_content: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> int:
    """Record an inter-agent handoff or status message in agent_messages."""
    created_at = _utc_timestamp()
    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.execute(
                """
                INSERT INTO agent_messages (
                    project_id, from_agent, to_agent, message_content, created_at
                )
                VALUES (?, ?, ?, ?, ?);
                """,
                (
                    project_id,
                    from_agent.strip(),
                    to_agent.strip(),
                    message_content.strip(),
                    created_at,
                ),
            )
            return int(cursor.lastrowid)
    finally:
        conn.close()


def get_messages(
    project_id: int, db_path: str | Path = DEFAULT_DB_PATH
) -> list[dict[str, Any]]:
    """Fetch all logged messages for a project in chronological order."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT message_id, project_id, from_agent, to_agent, message_content, created_at
            FROM agent_messages
            WHERE project_id = ?
            ORDER BY message_id ASC;
            """,
            (project_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def save_result(
    project_id: int,
    final_plan: str,
    reviewer_feedback: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> int:
    """Store the combined final plan and reviewer feedback in project_results."""
    created_at = _utc_timestamp()
    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.execute(
                """
                INSERT INTO project_results (
                    project_id, final_plan, reviewer_feedback, created_at
                )
                VALUES (?, ?, ?, ?);
                """,
                (project_id, final_plan, reviewer_feedback, created_at),
            )
            return int(cursor.lastrowid)
    finally:
        conn.close()


def get_result(
    project_id: int, db_path: str | Path = DEFAULT_DB_PATH
) -> dict[str, Any] | None:
    """Fetch the most recent saved result for a project."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT result_id, project_id, final_plan, reviewer_feedback, created_at
            FROM project_results
            WHERE project_id = ?
            ORDER BY result_id DESC
            LIMIT 1;
            """,
            (project_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def clear_project_run_data(
    project_id: int, db_path: str | Path = DEFAULT_DB_PATH
) -> None:
    """Delete previous tasks, messages, and results for one project before re-running."""
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                "DELETE FROM agent_tasks WHERE project_id = ?;",
                (project_id,),
            )
            conn.execute(
                "DELETE FROM agent_messages WHERE project_id = ?;",
                (project_id,),
            )
            conn.execute(
                "DELETE FROM project_results WHERE project_id = ?;",
                (project_id,),
            )
    finally:
        conn.close()
