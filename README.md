# Multi-Agent Campus Companion

An intermediate capstone project demonstrating a coordinated multi-agent workflow (**Planner**, **Researcher**, **Reviewer**, and **Orchestrator**) built with **Python 3.10+**, **Streamlit**, and **SQLite** (`campus_companion.db`).

Students preparing for campus technical events (hackathons, technical seminars, project demonstrations) can create a preparation project, execute a controlled multi-agent workflow with shared state, inspect inter-agent message traces, and download a reviewed preparation checklist backed by grounded local knowledge-base references.

---

## Features Implemented

1. **Create Campus Preparation Project (`app.py`, `database/db.py`)**
   - Accepts `student_name`, `event_name`, `topic`, and `expected_outcome`.
   - Validates length, required text (rejects blank/numeric-only values), and blocks duplicate `(student_name, event_name, topic)` records.
2. **Planner Agent (`agents/planner.py`)**
   - Breaks the preparation goal into structured `research`, `preparation`, and `review` tasks with `high`/`medium` priority.
   - Supports revision passes by incorporating Reviewer `requested_changes`.
3. **Researcher Agent (`agents/researcher.py`)**
   - Searches local `knowledge_base/*.json` guides (and optional user-provided approved documents) using topic keywords.
   - Returns concise `[doc_id]`-tagged notes with grounded source metadata (`doc_id`, `title`, `location`), or explicitly reports `status: "missing"` without fabricating citations.
4. **Reviewer Agent (`agents/reviewer.py`)**
   - Validates the draft plan across three criteria:
     - `covers_goal`: all deliverables in `expected_outcome` are covered by tasks.
     - `has_actionable_tasks`: tasks begin with action verbs and avoid vague wording.
     - `has_source_references`: research includes real source references.
   - Returns `approved` or `needs_improvement` with actionable `requested_changes`.
5. **Orchestrator & Shared State (`orchestrator.py`)**
   - Executes **Planner -> Researcher -> Reviewer** sequentially while maintaining a shared state dictionary.
   - Logs all tasks (`agent_tasks`), inter-agent handoffs (`agent_messages`), project status transitions (`projects`), and combined Markdown results (`project_results`).
   - Enforces a configurable `MAX_STEPS` limit (stopping cleanly with `stopped_step_limit`) and handles missing info (`needs_revision`) or runtime errors (`failed`).
6. **Mock Mode & Live LLM Mode (`agents/llm_client.py`)**
   - Reads `CAMPUS_MODE`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, and `MAX_STEPS` from environment variables (`.env` is gitignored).
   - Automatically runs in deterministic **Mock Mode** when `LLM_API_KEY` is not set or `CAMPUS_MODE=mock`.

---

## Project Structure

```text
SkillLab-project/
├── agents/
│   ├── __init__.py
│   ├── llm_client.py          # Env config + OpenAI-compatible HTTP client & Mock switching
│   ├── planner.py             # Planner Agent (task breakdown & revision)
│   ├── researcher.py          # Researcher Agent (local KB & approved doc lookup)
│   └── reviewer.py            # Reviewer Agent (goal, actionability & source checks)
├── database/
│   ├── __init__.py
│   └── db.py                  # SQLite schema, validation, and CRUD helpers
├── knowledge_base/
│   ├── demo_guide.json        # KB-DEMO-01, KB-DEMO-02
│   ├── hackathon_guide.json   # KB-HACK-01, KB-HACK-02
│   └── seminar_guide.json     # KB-SEM-01, KB-SEM-02
├── app.py                     # Streamlit web interface
├── orchestrator.py            # Shared-state coordinator & step-limit enforcement
├── seed_data.py               # Idempotent script seeding 3 fictional test projects
├── test_agents.py             # Offline agent-level verification script
├── test_orchestrator.py       # Unit & integration test suite (unittest)
├── check_db.py                # Quick SQLite table/row inspection script
├── .env.example               # Template environment configuration (no secrets)
├── .gitignore
├── requirements.txt
├── PROMPT_HISTORY.md          # Prompts used during AI-assisted development
└── PROJECT_REPORT.md          # Full capstone report
```

---

## Database Schema (`campus_companion.db`)

1. **`projects`**: `project_id`, `student_name`, `event_name`, `topic`, `expected_outcome`, `status`
2. **`agent_tasks`**: `task_id`, `project_id` (FK), `agent_name`, `task_description`, `task_status`, `output`
3. **`agent_messages`**: `message_id`, `project_id` (FK), `from_agent`, `to_agent`, `message_content`, `created_at`
4. **`project_results`**: `result_id`, `project_id` (FK), `final_plan`, `reviewer_feedback`, `created_at`

---

## Setup & Installation

### 1. Create and Activate Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` (never commit `.env` or API keys):

```bash
cp .env.example .env
```

Default `.env.example` settings run cleanly in Mock Mode when `LLM_API_KEY` is blank:
```ini
CAMPUS_MODE=auto
LLM_API_KEY=
LLM_BASE_URL=
LLM_MODEL=
MAX_STEPS=6
```
To use an instructor-provided OpenAI-compatible endpoint, set `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, and `CAMPUS_MODE=llm` (or `auto`).

### 4. Initialize & Seed Sample Data

```bash
python seed_data.py
```

This creates `campus_companion.db` and seeds 3 fictional test scenarios:
1. **Aarav Nair** (`Smart Campus Hackathon`): Succeeds on Pass 1 with `KB-HACK-01` & `KB-HACK-02` (`completed`, 3 steps).
2. **Priya Sharma** (`Technical Seminar` — *Quantum Error Correction with Surface Codes*): Tests missing local KB info (`needs_revision`, `has_source_references=False`). Can be recovered in the UI by supplying an Approved Input Document.
3. **Rohan Kulkarni** (`Project Demonstration` — *IoT Water Quality Monitor Demo*): Pass 1 Reviewer returns `needs_improvement` for uncovered deliverables (`live sensor readings`, `architecture diagram`, `backup video`), triggering Pass 2 revision -> `approved` (`completed`, 6 steps).

---

## Running Tests & Application

### Run Automated Tests
```bash
python test_orchestrator.py
python test_agents.py
```

### Launch the Streamlit Application
```bash
streamlit run app.py
```
Open the local URL displayed in the terminal (usually `http://localhost:8501`).
