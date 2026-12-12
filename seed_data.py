"""Idempotent seed script to initialize campus_companion.db with 3 sample projects."""

from pathlib import Path

from database.db import (
    DEFAULT_DB_PATH,
    create_project,
    find_duplicate_project,
    init_db,
)

# Fictional sample projects covering the 3 required test scenarios.
SAMPLE_PROJECTS = [
    {
        "student_name": "Aarav Nair",
        "event_name": "Smart Campus Hackathon",
        "topic": "AI Attendance System Prototype and 3-Minute Pitch",
        "expected_outcome": (
            "Deliver a working demo prototype and 3-minute pitch deck before judging."
        ),
    },
    {
        "student_name": "Priya Sharma",
        "event_name": "Technical Seminar",
        "topic": "Quantum Error Correction with Surface Codes",
        "expected_outcome": (
            "Prepare a 15-minute slide presentation and Q&A summary."
        ),
    },
    {
        "student_name": "Rohan Kulkarni",
        "event_name": "Project Demonstration",
        "topic": "IoT Water Quality Monitor Demo",
        "expected_outcome": (
            "Present live sensor readings, architecture diagram, and backup video for evaluators."
        ),
    },
]


def seed_sample_projects(db_path: str | Path = DEFAULT_DB_PATH) -> tuple[int, int]:
    """
    Initialize the database and insert sample projects if they do not already exist.

    Returns:
        (added_count, skipped_count)
    """
    init_db(db_path=db_path)

    added_count = 0
    skipped_count = 0

    for item in SAMPLE_PROJECTS:
        existing = find_duplicate_project(
            item["student_name"],
            item["event_name"],
            item["topic"],
            db_path=db_path,
        )
        if existing is not None:
            skipped_count += 1
            print(
                f"[SKIP] Already exists (project_id={existing['project_id']}): "
                f"{item['student_name']} - {item['topic']}"
            )
            continue

        project_id = create_project(
            student_name=item["student_name"],
            event_name=item["event_name"],
            topic=item["topic"],
            expected_outcome=item["expected_outcome"],
            db_path=db_path,
        )
        added_count += 1
        print(
            f"[ADD]  Created (project_id={project_id}): "
            f"{item['student_name']} - {item['topic']}"
        )

    print(f"Seeding summary: {added_count} added, {skipped_count} skipped.")
    return added_count, skipped_count


if __name__ == "__main__":
    seed_sample_projects()
