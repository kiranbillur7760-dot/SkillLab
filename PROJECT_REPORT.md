# Project Report — Multi-Agent Campus Companion

## 1. Problem Statement

College students preparing for technical events—such as hackathons, technical seminars, and project demonstrations—must understand the event brief, research background material, build an actionable preparation checklist, and verify that their final plan covers every deliverable. While a single general-purpose assistant can answer ad-hoc questions, it often produces ungrounded claims, misses specific deliverables, or hides intermediate reasoning.

The goal of this project is to demonstrate a structured **Multi-Agent Campus Companion** that decomposes event preparation across three specialized Python agent components (**Planner**, **Researcher**, **Reviewer**) coordinated by a central **Orchestrator** with shared state, SQLite persistence (`campus_companion.db`), a grounded local knowledge base, deterministic offline **Mock Mode** support, and an interactive **Streamlit** interface.

---

## 2. Features Implemented

| Feature | Implementation | Key Capabilities |
| :--- | :--- | :--- |
| **F1: Create Campus Preparation Project** | `app.py`, `database/db.py` | Accepts `student_name`, `event_name`, `topic`, and `expected_outcome`; validates length/content and blocks duplicates. |
| **F2: Planner Agent** | `agents/planner.py` | Breaks goals into `research`, `preparation`, and `review` tasks with priorities; revises plans using Reviewer feedback. |
| **F3: Researcher Agent** | `agents/researcher.py` | Queries `knowledge_base/*.json` and optional approved documents; returns `[doc_id]` notes + sources or explicit `missing` status. |
| **F4: Reviewer Agent** | `agents/reviewer.py` | Audits `covers_goal`, `has_actionable_tasks`, and `has_source_references`; returns `approved` or `needs_improvement`. |
| **F5: Orchestrator & Shared State** | `orchestrator.py` | Executes Planner -> Researcher -> Reviewer, logs `agent_tasks` and `agent_messages`, runs bounded revisions, enforces `MAX_STEPS`, and saves `project_results`. |
| **Environment & Mock Switching** | `agents/llm_client.py` | Reads `CAMPUS_MODE`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, and `MAX_STEPS` from env vars; falls back to offline Mock Mode safely. |

---

## 3. Application Architecture / Workflow

The system separates presentation (`app.py`), orchestration (`orchestrator.py`), agent logic (`agents/`), persistence (`database/db.py`), and reference documents (`knowledge_base/`).

```mermaid
flowchart TD
    User["Student / Evaluator (Streamlit UI)"] -->|"Create Project"| DB[("campus_companion.db")]
    User -->|"Run Workflow (max_steps, optional doc)"| Orch["Orchestrator (Shared State)"]
    Orch -->|"Step Check: steps_used < max_steps"| Plan["Planner Agent"]
    Plan -->|"Research / Prep / Review Tasks"| Orch
    Orch -->|"Research Tasks + Topic"| Res["Researcher Agent"]
    KB[("knowledge_base/*.json + Approved Doc")] --> Res
    Res -->|"Notes & Sources (or missing)"| Orch
    Orch -->|"Draft Plan (Tasks + Research)"| Rev["Reviewer Agent"]
    Rev -->|"Verdict: approved"| Save["Combine Final Plan & Save to project_results"]
    Rev -->|"Verdict: needs_improvement (research found)"| Plan
    Rev -->|"Verdict: needs_improvement (research missing)"| StopRev["Stop: status = needs_revision"]
    Orch -->|"steps_used >= max_steps"| StopLim["Stop: status = stopped_step_limit"]
    Save --> DB
    StopRev --> DB
    StopLim --> DB
```

### Step-by-Step Execution Flow

1. **Initialization:** `Orchestrator` loads the project from `projects`, initializes shared state (`steps_used=0`, `pass_number=1`, `max_steps`), clears prior transient run rows if re-running, and sets status to `in_progress`.
2. **Planner Step:** Generates categorized tasks (`research`, `preparation`, `review`), persists them in `agent_tasks`, and logs handoff messages in `agent_messages`.
3. **Researcher Step:** Matches topic tokens against `knowledge_base/*.json` tags/titles (and optional approved user document). Records grounded notes or `missing_info`.
4. **Reviewer Step:** Validates deliverable coverage against `expected_outcome`, action-verb task structure, and presence of source references.
5. **Decision & Revision Loop:**
   - If `approved`: formats the final Markdown plan, writes to `project_results`, and marks project `completed`.
   - If `needs_improvement` and research is `missing`: stops cleanly as `needs_revision` so citations are never fabricated.
   - If `needs_improvement` and research is `found`: passes `reviewer_feedback` and `requested_changes` back to the Planner for a revision pass, bounded by `MAX_STEPS` and a duplicate-feedback stagnation guard.

---

## 4. Database & Knowledge-Base Design

### SQLite Schema (`campus_companion.db`)

All tables enable foreign-key enforcement (`PRAGMA foreign_keys = ON;`) and use parameterized SQL queries.

1. **`projects`**: `project_id` (PK), `student_name`, `event_name`, `topic`, `expected_outcome`, `status`
2. **`agent_tasks`**: `task_id` (PK), `project_id` (FK), `agent_name`, `task_description`, `task_status` (`pending`, `completed`, `missing_info`, `needs_improvement`, `failed`), `output`
3. **`agent_messages`**: `message_id` (PK), `project_id` (FK), `from_agent`, `to_agent`, `message_content`, `created_at` (UTC ISO-8601)
4. **`project_results`**: `result_id` (PK), `project_id` (FK), `final_plan`, `reviewer_feedback`, `created_at`

### Local Knowledge Base (`knowledge_base/*.json`)

- `hackathon_guide.json`: `KB-HACK-01` (Rapid Prototype Scoping), `KB-HACK-02` (3-Minute Hackathon Pitch Structure)
- `seminar_guide.json`: `KB-SEM-01` (15-Minute Seminar Deck Structure), `KB-SEM-02` (Handling Seminar Q&A)
- `demo_guide.json`: `KB-DEMO-01` (Live Hardware/IoT Demo Checklist), `KB-DEMO-02` (Architecture Diagrams & Walkthroughs)

---

## 5. Screenshots

> Captured from the running Streamlit application (`streamlit run app.py`) in Mock Mode:

1. **Application Running & Project Creation + Saved Projects (`01_create_project.png`)** — Shows the Streamlit UI running, Mode banner, input form, validation, and seeded sample projects.
2. **Knowledge Base & Database Records Loaded (`02_knowledge_base_db.png`)** — Shows all 6 JSON KB guides loaded and the SQLite `projects` snapshot.
3. **Planner Task Breakdown & Researcher Output with Sources (`03_workflow_planner_researcher_reviewer.png`)** — Shows Pass 1/Pass 2 task breakdown, grounded `[KB-DEMO-01]` notes/sources, and Reviewer check metrics.
4. **Orchestrator Trace & Final Combined Plan (`04_trace_and_final_plan.png`)** — Shows chronological `agent_messages` trace, Reviewer feedback, and downloadable Markdown plan.
5. **Missing Research / Validation & Step-Limit Flow (`05_missing_research_and_validation.png`)** — Shows Project 2 (`needs_revision` due to missing KB research + Reviewer `Sources: No`) and input validation feedback.

---

## 6. Prompts Used

All development prompts are maintained in [`PROMPT_HISTORY.md`](PROMPT_HISTORY.md), covering:
- **Prompt 1:** Requirement Analysis & Modular Architecture
- **Prompt 2:** System Prompts & Agent Contract Design
- **Prompt 3:** SQLite Schema, Knowledge Base & Seed Data Design
- **Prompt 4:** Orchestrator & Shared-State Workflow Generation
- **Prompt 5:** Streamlit UI Generation
- **Prompt 6:** Automated Testing, Debugging & `.gitignore` Refinement
- **Prompt 7:** Documentation & Final Report Generation

---

## 7. Testing Performed

Two automated test scripts were executed in deterministic Mock Mode (`CAMPUS_MODE=mock`):

1. **`test_orchestrator.py` (7 `unittest` test cases — all passed):**
   - `test_database_tables_exist`: Verified creation of all 4 tables in SQLite.
   - `test_input_validation_and_duplicate_blocking`: Verified rejection of blank, short, numeric-only, and duplicate project inputs.
   - `test_project_1_successful_run`: Verified Aarav Nair's hackathon project completes in 3 steps (`completed`) with `KB-HACK-01` & `KB-HACK-02` sources and Reviewer approval.
   - `test_project_2_missing_research_and_recovery`: Verified Priya Sharma's seminar stops cleanly as `needs_revision` (`has_source_references=False`, `missing_info`), and passes (`completed`, `USER-DOC-01`) when an approved document is provided.
   - `test_project_3_revision_loop_approved_pass_2`: Verified Rohan Kulkarni's IoT demo triggers `needs_improvement` on Pass 1, revises in Pass 2, and is `approved` (`completed`) in 6 steps.
   - `test_step_limit_stops_cleanly`: Verified `max_steps=2` and `max_steps=4` terminate cleanly with `stopped_step_limit`.
   - `test_failure_handling`: Verified invalid `project_id` raises `ValueError` and simulated agent errors transition the project to `failed` with logged diagnostics.
2. **`test_agents.py` (3 agent pipeline scenarios — all passed):**
   - Verified standalone Planner, Researcher, and Reviewer JSON contracts across all 3 sample projects.

---

## 8. Limitations and Improvements

### Current Limitations
- **Keyword-based Mock Retrieval:** In Mock Mode, the Researcher matches tokens against `tags` and `title` fields rather than semantic embeddings, so synonyms not listed in `tags` may miss matches.
- **Heuristic Deliverable Coverage:** In Mock Mode, the Reviewer verifies deliverable coverage via keyword overlap (`expected_outcome` split on commas/`and`), which is less nuanced than semantic evaluation.
- **Single-User Local SQLite:** SQLite fits single-user/classroom demos well but is not intended for high-concurrency multi-user production hosting.

### Future Improvements
- Add lightweight TF-IDF or vector-embedding retrieval over chunked PDF/Markdown course handouts.
- Support asynchronous execution or streaming step updates in the Streamlit UI when running against external LLMs.
- Add user authentication and multi-workspace isolation if deployed on a shared campus server.

---

## 9. Learning Outcomes

- Designed clean separation of concerns between **Planner**, **Researcher**, **Reviewer**, **Orchestrator**, **Database**, and **UI** layers.
- Implemented strict anti-hallucination guardrails so the Researcher never fabricates citations when local sources are missing.
- Built bounded agent feedback loops with shared state, explicit `MAX_STEPS` safety limits, and persistent audit trails (`agent_tasks`, `agent_messages`, `project_results`).
- Practiced environment-based configuration (`python-dotenv`), offline deterministic testability (`CAMPUS_MODE=mock`), and defensive SQLite validation.
