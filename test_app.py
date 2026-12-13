"""Streamlit AppTest verification for landing page, login, and workspace."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

os.environ["CAMPUS_MODE"] = "mock"

from streamlit.testing.v1 import AppTest

from database.db import DEFAULT_DB_PATH


class TestStreamlitApp(unittest.TestCase):
    """Smoke-test landing page, student login, validation, and workflow execution."""

    def setUp(self) -> None:
        self.backup_dir = tempfile.TemporaryDirectory()
        self.db_file = Path(DEFAULT_DB_PATH)
        self.backup_file = Path(self.backup_dir.name) / "backup.db"
        self.had_db = self.db_file.exists()
        if self.had_db:
            shutil.copy2(self.db_file, self.backup_file)

    def tearDown(self) -> None:
        if self.had_db and self.backup_file.exists():
            shutil.copy2(self.backup_file, self.db_file)
        elif not self.had_db and self.db_file.exists():
            self.db_file.unlink()
        self.backup_dir.cleanup()

    def test_landing_login_and_workflow(self) -> None:
        """Verify landing page login, project form validation, workflow run, and sign out."""
        at = AppTest.from_file("app.py", default_timeout=15)
        at.run()
        self.assertFalse(at.exception, msg=f"Landing page raised exception: {at.exception}")

        # 1. Landing page should reject blank student login name
        login_buttons = [b for b in at.button if "Enter Campus Workspace" in b.label]
        self.assertEqual(len(login_buttons), 1)
        login_buttons[0].click().run()
        self.assertFalse(at.exception)
        self.assertGreaterEqual(len(at.error), 1)

        # 2. Use 1-Click Demo Login for Aarav Nair
        demo_buttons = [b for b in at.button if "Continue as Aarav Nair" in b.label]
        self.assertEqual(len(demo_buttons), 1)
        demo_buttons[0].click().run()
        self.assertFalse(at.exception, msg=f"Demo login raised exception: {at.exception}")
        self.assertIn("student_user", at.session_state)

        # 3. Inside workspace: trigger empty Create Project form validation
        create_buttons = [b for b in at.button if b.label == "Create Project"]
        self.assertEqual(len(create_buttons), 1)
        create_buttons[0].click().run()
        self.assertFalse(at.exception)
        self.assertGreaterEqual(len(at.error), 1)

        # 4. Run Multi-Agent Companion on active project
        run_buttons = [b for b in at.button if b.label == "Run Multi-Agent Companion"]
        self.assertEqual(len(run_buttons), 1)
        run_buttons[0].click().run()
        self.assertFalse(at.exception, msg=f"Workflow run raised exception: {at.exception}")
        self.assertGreaterEqual(len(at.progress), 1)

        # 5. Sign out returns cleanly to landing page
        signout_buttons = [b for b in at.button if "Sign Out" in b.label]
        self.assertEqual(len(signout_buttons), 1)
        signout_buttons[0].click().run()
        self.assertFalse(at.exception)
        self.assertNotIn("student_user", at.session_state)


if __name__ == "__main__":
    unittest.main(verbosity=2)
