"""End-to-end automated unit tests for DB validation, KB matching, agents, and orchestrator."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents.llm_client import get_max_steps, get_mode
from agents.researcher import run_researcher
from database.db import (
    PROJECT_STATUS_COMPLETED,
    PROJECT_STATUS_FAILED,
    PROJECT_STATUS_NEEDS_REVISION,
    PROJECT_STATUS_STOPPED_STEP_LIMIT,
    create_project,
    get_connection,
    get_messages,
    get_project,
    get_result,
    get_tasks_for_project,
    init_db,
    list_projects,
    validate_project_input,
)
from orchestrator.workflow import run_project
from seed_data import seed_sample_projects


class CampusCompanionTests(unittest.TestCase):
    """Covers database schema, validation, KB topic matching, and orchestrator flows."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_campus.db"
        self.env_patch = patch.dict(
            os.environ,
            {"CAMPUS_MODE": "mock", "LLM_API_KEY": "", "MAX_STEPS": "6"},
            clear=False,
        )
        self.env_patch.start()
        init_db(self.db_path)

    def tearDown(self) -> None:
        self.env_patch.stop()
        self.temp_dir.cleanup()

    def test_schema_and_foreign_keys_enabled(self) -> None:
        conn = get_connection(self.db_path)
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table';"
                ).fetchall()
            }
            fk_enabled = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        finally:
            conn.close()

        self.assertEqual(fk_enabled, 1)
        self.assertTrue(
            {"projects", "agent_tasks", "agent_messages", "project_results"}.issubset(
                tables
            )
        )

    def test_input_validation_and_duplicate_check(self) -> None:
        ok, errors, _ = validate_project_input("", "1234", "AI", "short")
        self.assertFalse(ok)
        self.assertGreaterEqual(len(errors), 4)

        pid = create_project(
            "Aarav Mehta",
            "Campus AI Expo",
            "Smart Library Seat Finder",
            "Deliver a working prototype and walkthrough before judging.",
            db_path=self.db_path,
        )
        self.assertEqual(pid, 1)

        with self.assertRaises(ValueError):
            create_project(
                "  aarav   mehta ",
                "campus ai expo",
                "smart library seat finder",
                "Deliver another working prototype and demo.",
                db_path=self.db_path,
            )

    def test_idempotent_seeding(self) -> None:
        added_1, skipped_1 = seed_sample_projects(db_path=self.db_path)
        added_2, skipped_2 = seed_sample_projects(db_path=self.db_path)
        self.assertEqual((added_1, skipped_1), (3, 0))
        self.assertEqual((added_2, skipped_2), (0, 3))
        self.assertEqual(len(list_projects(db_path=self.db_path)), 3)

    def test_env_mode_and_max_steps_validation(self) -> None:
        self.assertEqual(get_mode(), "mock")
        self.assertEqual(get_max_steps(), 6)

        with patch.dict(os.environ, {"MAX_STEPS": "invalid"}):
            self.assertEqual(get_max_steps(), 6)
        with patch.dict(os.environ, {"MAX_STEPS": "-2"}):
            self.assertEqual(get_max_steps(), 6)
        with patch.dict(os.environ, {"MAX_STEPS": "4"}):
            self.assertEqual(get_max_steps(), 4)

    def test_researcher_topic_only_and_extra_document(self) -> None:
        seed_sample_projects(db_path=self.db_path)
        projects = sorted(list_projects(db_path=self.db_path), key=lambda p: p["project_id"])
        p1, p2, p3 = projects[0], projects[1], projects[2]

        r1 = run_researcher(p1, [])
        self.assertEqual(r1["status"], "found")
        self.assertGreaterEqual(len(r1["sources"]), 1)

        # Event name is Technical Seminar, but topic is Quantum Error Correction -> must be missing.
        r2 = run_researcher(p2, [])
        self.assertEqual(r2["status"], "missing")
        self.assertEqual(r2["notes"], [])
        self.assertEqual(r2["sources"], [])

        # Providing an approved document on topic enables grounded retrieval.
        r2_extra = run_researcher(
            p2,
            [],
            extra_document="Surface codes protect quantum qubits using stabilizer measurements.",
        )
        self.assertEqual(r2_extra["status"], "found")
        self.assertEqual(r2_extra["sources"][0]["doc_id"], "USER-DOC-01")

        r3 = run_researcher(p3, [])
        self.assertEqual(r3["status"], "found")

    def test_orchestrator_all_scenarios(self) -> None:
        seed_sample_projects(db_path=self.db_path)
        projects = sorted(list_projects(db_path=self.db_path), key=lambda p: p["project_id"])
        p1, p2, p3 = projects[0], projects[1], projects[2]

        # 1. Successful run (Project 1) + idempotent re-run
        rep1 = run_project(p1["project_id"], db_path=self.db_path)
        self.assertEqual(rep1["final_status"], PROJECT_STATUS_COMPLETED)
        self.assertEqual(rep1["step_count"], 3)
        t_count_1 = len(get_tasks_for_project(p1["project_id"], db_path=self.db_path))
        m_count_1 = len(get_messages(p1["project_id"], db_path=self.db_path))

        rep1_again = run_project(p1["project_id"], db_path=self.db_path)
        self.assertEqual(rep1_again["final_status"], PROJECT_STATUS_COMPLETED)
        self.assertEqual(
            len(get_tasks_for_project(p1["project_id"], db_path=self.db_path)), t_count_1
        )
        self.assertEqual(
            len(get_messages(p1["project_id"], db_path=self.db_path)), m_count_1
        )

        # 2. Missing research (Project 2) skips revision loop
        rep2 = run_project(p2["project_id"], db_path=self.db_path)
        self.assertEqual(rep2["final_status"], PROJECT_STATUS_NEEDS_REVISION)
        self.assertEqual(rep2["step_count"], 3)
        self.assertEqual(rep2["revision_count"], 0)
        res2 = get_result(p2["project_id"], db_path=self.db_path)
        self.assertIsNotNone(res2)
        self.assertIn("Research Gap:", res2["final_plan"])

        # 3. Reviewer requests improvement -> 1 revision -> completed (Project 3)
        rep3 = run_project(p3["project_id"], db_path=self.db_path)
        self.assertEqual(rep3["final_status"], PROJECT_STATUS_COMPLETED)
        self.assertEqual(rep3["step_count"], 6)
        self.assertEqual(rep3["revision_count"], 1)

        # 4. Step limit reached (Project 3 with max_steps=4)
        rep3_limit = run_project(p3["project_id"], max_steps=4, db_path=self.db_path)
        self.assertEqual(rep3_limit["final_status"], PROJECT_STATUS_STOPPED_STEP_LIMIT)
        self.assertEqual(rep3_limit["step_count"], 4)

        # 5. Simulated failure produces clean 'failed' status without traceback
        with patch(
            "orchestrator.workflow.run_researcher",
            side_effect=RuntimeError("Simulated API outage"),
        ):
            rep_fail = run_project(p1["project_id"], db_path=self.db_path)

        self.assertEqual(rep_fail["final_status"], PROJECT_STATUS_FAILED)
        self.assertNotIn("Traceback", rep_fail["message"])
        p1_row = get_project(p1["project_id"], db_path=self.db_path)
        self.assertEqual(p1_row["status"], PROJECT_STATUS_FAILED)


if __name__ == "__main__":
    unittest.main()
