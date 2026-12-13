"""Automated unit & integration tests for DB, Agents, and Orchestrator."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Force deterministic offline Mock Mode for tests.
os.environ["CAMPUS_MODE"] = "mock"

from database.db import (
    PROJECT_STATUS_COMPLETED,
    PROJECT_STATUS_FAILED,
    PROJECT_STATUS_NEEDS_REVISION,
    PROJECT_STATUS_STOPPED_STEP_LIMIT,
    TASK_STATUS_MISSING_INFO,
    TASK_STATUS_NEEDS_IMPROVEMENT,
    create_project,
    get_messages,
    get_project,
    get_result,
    get_tasks_for_project,
    init_db,
    validate_project_input,
)
from orchestrator import run_project_workflow
from seed_data import seed_sample_projects


class TestCampusCompanionWorkflow(unittest.TestCase):
    """End-to-end verification of DB schema, validation, agents, and Orchestrator."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_campus_companion.db"
        seed_sample_projects(db_path=self.db_path)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_database_tables_exist(self) -> None:
        """All 4 required tables must be created in SQLite."""
        init_db(db_path=self.db_path)
        conn = sqlite3.connect(str(self.db_path))
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table';"
                ).fetchall()
            }
        finally:
            conn.close()

        self.assertTrue(
            {"projects", "agent_tasks", "agent_messages", "project_results"}.issubset(
                tables
            )
        )

    def test_input_validation_and_duplicate_blocking(self) -> None:
        """Blank, numeric-only, short, and duplicate project inputs must be rejected."""
        valid, errors, _ = validate_project_input("", "1234", "AI", "short")
        self.assertFalse(valid)
        self.assertGreaterEqual(len(errors), 3)

        with self.assertRaises(ValueError):
            create_project(
                "Aarav Nair",
                "Smart Campus Hackathon",
                "AI Attendance System Prototype and 3-Minute Pitch",
                "Deliver a working demo prototype and 3-minute pitch deck before judging.",
                db_path=self.db_path,
            )

    def test_project_1_successful_run(self) -> None:
        """Project 1 (Aarav Nair) completes in 1 pass (3 steps) with sources and approval."""
        state = run_project_workflow(project_id=1, db_path=self.db_path)
        self.assertEqual(state["final_status"], PROJECT_STATUS_COMPLETED)
        self.assertEqual(state["steps_used"], 3)
        self.assertEqual(state["review"]["verdict"], "approved")
        self.assertEqual(state["research"]["status"], "found")

        project = get_project(1, db_path=self.db_path)
        self.assertEqual(project["status"], PROJECT_STATUS_COMPLETED)

        tasks = get_tasks_for_project(1, db_path=self.db_path)
        messages = get_messages(1, db_path=self.db_path)
        result = get_result(1, db_path=self.db_path)

        self.assertGreaterEqual(len(tasks), 7)
        self.assertGreaterEqual(len(messages), 7)
        self.assertIsNotNone(result)
        self.assertIn("KB-HACK-01", result["final_plan"])
        self.assertIn("Approved", result["reviewer_feedback"])

    def test_project_2_missing_research_and_recovery(self) -> None:
        """Project 2 (Priya Sharma) stops as needs_revision when KB is missing, then passes with approved doc."""
        state_missing = run_project_workflow(project_id=2, db_path=self.db_path)
        self.assertEqual(state_missing["final_status"], PROJECT_STATUS_NEEDS_REVISION)
        self.assertEqual(state_missing["research"]["status"], "missing")
        self.assertFalse(state_missing["review"]["checks"]["has_source_references"])

        tasks = get_tasks_for_project(2, db_path=self.db_path)
        research_tasks = [t for t in tasks if t["agent_name"] == "Researcher"]
        self.assertEqual(research_tasks[-1]["task_status"], TASK_STATUS_MISSING_INFO)

        # Supply an approved input document -> Researcher finds USER-DOC-01 -> Approved
        approved_doc = (
            "Surface codes encode logical qubits in a 2D lattice using stabilizer "
            "measurements for quantum error correction. Prepare clear lattice diagrams "
            "and highlight threshold error rates during the seminar."
        )
        state_recovered = run_project_workflow(
            project_id=2, extra_document=approved_doc, db_path=self.db_path
        )
        self.assertEqual(state_recovered["final_status"], PROJECT_STATUS_COMPLETED)
        self.assertEqual(state_recovered["research"]["status"], "found")
        self.assertEqual(state_recovered["research"]["sources"][0]["doc_id"], "USER-DOC-01")
        self.assertEqual(state_recovered["review"]["verdict"], "approved")

    def test_project_3_revision_loop_approved_pass_2(self) -> None:
        """Project 3 (Rohan Kulkarni) triggers Reviewer revision on Pass 1 and passes on Pass 2 (6 steps)."""
        state = run_project_workflow(project_id=3, max_steps=6, db_path=self.db_path)
        self.assertEqual(state["final_status"], PROJECT_STATUS_COMPLETED)
        self.assertEqual(state["pass_number"], 2)
        self.assertEqual(state["steps_used"], 6)
        self.assertEqual(state["review"]["verdict"], "approved")

        tasks = get_tasks_for_project(3, db_path=self.db_path)
        reviewer_tasks = [t for t in tasks if t["agent_name"] == "Reviewer"]
        self.assertEqual(len(reviewer_tasks), 2)
        self.assertEqual(reviewer_tasks[0]["task_status"], TASK_STATUS_NEEDS_IMPROVEMENT)
        self.assertEqual(reviewer_tasks[1]["task_status"], "completed")

        result = get_result(3, db_path=self.db_path)
        self.assertIsNotNone(result)
        self.assertIn("backup video", result["final_plan"].lower())

    def test_step_limit_stops_cleanly(self) -> None:
        """Setting max_steps=2 or max_steps=4 stops cleanly with stopped_step_limit."""
        state_2 = run_project_workflow(project_id=1, max_steps=2, db_path=self.db_path)
        self.assertEqual(state_2["final_status"], PROJECT_STATUS_STOPPED_STEP_LIMIT)
        self.assertEqual(state_2["steps_used"], 2)
        self.assertIsNone(state_2["review"])

        state_4 = run_project_workflow(project_id=3, max_steps=4, db_path=self.db_path)
        self.assertEqual(state_4["final_status"], PROJECT_STATUS_STOPPED_STEP_LIMIT)
        self.assertEqual(state_4["steps_used"], 4)

    def test_failure_handling(self) -> None:
        """Exceptions during agent execution must mark the project failed and log clearly."""
        with self.assertRaises(ValueError):
            run_project_workflow(project_id=9999, db_path=self.db_path)

        with patch("orchestrator.run_planner", side_effect=RuntimeError("Simulated API outage")):
            state = run_project_workflow(project_id=1, db_path=self.db_path)
        self.assertEqual(state["final_status"], PROJECT_STATUS_FAILED)
        self.assertIn("Simulated API outage", state["error"])
        project = get_project(1, db_path=self.db_path)
        self.assertEqual(project["status"], PROJECT_STATUS_FAILED)


if __name__ == "__main__":
    unittest.main(verbosity=2)
