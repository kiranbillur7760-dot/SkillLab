# Multi-Agent Campus Companion

A beginner-friendly **Python, Streamlit, and SQLite** application that helps college students prepare for technical campus events (such as hackathons, technical seminars, and project demonstrations). Instead of using a single prompt, it divides the work among three specialized agents—**Planner**, **Researcher**, and **Reviewer**—coordinated by an **Orchestrator**.

---

## 1. How the Three Agents Work

1. **Planner Agent (`agents/planner.py`)**
   - **Job:** Reads the project's `topic` and `event_name` and creates an ordered checklist of `research`, `preparation`, and `review` tasks.
   - **Revision behavior:** If the Reviewer asks for improvements, the Planner keeps valid tasks and adds concrete new tasks for every requested fix.
2. **Researcher Agent (`agents/researcher.py`)**
   - **Job:** Searches the JSON files inside `knowledge_base/` (plus any optional approved document text) using the **project topic only**.
   - **Guardrail:** If no matching document is found, it returns `status = "missing"` with empty notes and sources instead of inventing fake citations.
3. **Reviewer Agent (`agents/reviewer.py`)**
   - **Job:** Checks the combined draft plan against three rules:
     1. Does it cover every deliverable in `expected_outcome`?
     2. Does every task start with a clear action verb?
     3. Does the research include real source references?
   - **Output:** Returns `"approved"` or `"needs_improvement"` along with specific `requested_changes`.

---

## 2. How the Orchestrator Coordinates Them

The Orchestrator (`orchestrator/workflow.py`) manages shared state and executes the workflow in order:

```text
1. Clear old tasks/messages/results for this project (so re-runs never duplicate rows)
2. Step 1 -> Run Planner      (saves tasks to agent_tasks + logs handoffs to agent_messages)
3. Step 2 -> Run Researcher   (searches knowledge_base/ + logs findings or missing status)
4. Combine Draft Plan         (merges Planner tasks + Researcher notes/sources)
5. Step 3 -> Run Reviewer     (checks goal coverage, action verbs, and citations)
     ├── Approved             -> Save final result & mark project "completed"
     ├── Research Missing     -> Skip revision loop & mark project "needs_revision"
     └── Needs Improvement    -> Run 1 revision loop (Steps 4–6: Planner -> Researcher -> Reviewer)
```

Before every agent step, the Orchestrator checks `step_count < MAX_STEPS` (default `6`). If the limit is reached (for example when `MAX_STEPS=4` during a revision), it halts cleanly and marks the project `stopped_step_limit`.

---

## 3. How the Database Works (`campus_companion.db`)

All data is stored locally in SQLite using `PRAGMA foreign_keys = ON` and parameterized SQL queries (`database/db.py`):

| Table | Purpose | Key Columns |
| :--- | :--- | :--- |
| `projects` | Stores student event goals | `project_id`, `student_name`, `event_name`, `topic`, `expected_outcome`, `status` |
| `agent_tasks` | Stores each agent execution & JSON output | `task_id`, `project_id`, `agent_name`, `task_description`, `task_status`, `output` |
| `agent_messages` | Logs every handoff between Orchestrator and agents | `message_id`, `project_id`, `from_agent`, `to_agent`, `message_content`, `created_at` |
| `project_results` | Stores the final combined plan and feedback | `result_id`, `project_id`, `final_plan`, `reviewer_feedback`, `created_at` |

---

## 4. Folder & File Guide

### Folders
- **`agents/`** — Contains the LLM/Mock switcher and the three agent modules.
- **`orchestrator/`** — Controls the step-by-step workflow loop, shared state, and error handling.
- **`database/`** — Creates the SQLite database, validates form inputs, and provides CRUD helper functions.
- **`knowledge_base/`** — Holds local sample JSON study guides (`hackathon_guide.json`, `seminar_guide.json`, `demo_guide.json`).
- **`ui/`** — Contains the modular, pure-Python Streamlit interface (`styles.py`, `helpers.py`, and the 8 pages in `ui/pages/`).
- **`tests/`** — Automated `unittest` tests using temporary SQLite databases.

### Python Files
- **`app.py`** — Main Streamlit entrypoint: initializes SQLite, renders the sidebar navigation, and loads the selected page.
- **`seed_data.py`** — Idempotent script that inserts 3 fictional sample projects (`Aarav Nair`, `Priya Sharma`, `Rohan Kulkarni`).
- **`database/db.py`** — SQLite schema creation (`init_db`), input validation (`validate_project_input`), duplicate check, and read/write helpers.
- **`agents/llm_client.py`** — Reads `.env` variables (`CAMPUS_MODE`, `LLM_API_KEY`, `MAX_STEPS`) and switches cleanly between Mock Mode and Live LLM Mode.
- **`agents/planner.py` / `researcher.py` / `reviewer.py`** — Individual agent implementations (`run_planner`, `run_researcher`, `run_reviewer`).
- **`orchestrator/workflow.py`** — Main `run_project(project_id, max_steps=None, extra_document=None)` coordinator.
- **`ui/styles.py`** — Dark SaaS CSS styling and `status_badge_html()` helper.
- **`ui/helpers.py`** — Small shared UI helpers (JSON parsing, status formatting, KB loading, project dropdown).
- **`ui/pages/*.py`** — One readable Python file per page: `command_centre.py`, `projects.py`, `agent_workspace.py`, `workflow_runs.py`, `research.py`, `review_results.py`, `database_explorer.py`, and `settings.py`.
- **`test_agents.py` / `test_orchestrator.py`** — Standalone verification scripts for the agents and orchestrator.

---

## 5. How to Run the Application

### Step 1: Activate your virtual environment & install requirements
```powershell
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Step 2: (Optional) Configure environment variables
Copy `.env.example` to `.env`. Leave `LLM_API_KEY` empty to run in **Mock Mode** (no API key needed):
```powershell
Copy-Item .env.example .env
```

### Step 3: Seed the 3 sample projects
```powershell
python seed_data.py
```

### Step 4: Start the Streamlit app
```powershell
streamlit run app.py
```

---

## 6. Practical Examples & Testing

### Sample Scenarios Included (`seed_data.py`)
1. **Project #1 (`Aarav Nair` — Smart Campus Hackathon):** Matches `hackathon_guide.json`, passes Reviewer on Pass 1 (`completed` in 3 steps).
2. **Project #2 (`Priya Sharma` — Technical Seminar on Quantum Error Correction):** No local KB match -> Researcher returns `missing`, Orchestrator skips revision loop (`needs_revision` in 3 steps).
3. **Project #3 (`Rohan Kulkarni` — IoT Water Quality Monitor Demo):** Missing deliverables (`sensor readings`, `architecture diagram`, `backup video`) caught on Pass 1 -> Planner adds them on Pass 2 -> approved (`completed` in 6 steps). Set `Max Steps = 4` in **Workflow Runs** to observe `stopped_step_limit`.

### Test Commands
```powershell
# Run the automated unittest suite (6 tests)
python -m unittest discover -s tests -v

# Run standalone agent verification
python test_agents.py

# Run standalone orchestrator verification + Project 3 trace
python test_orchestrator.py
```
