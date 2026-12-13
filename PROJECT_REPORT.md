# Project Report: Multi-Agent Campus Companion

## 1. Problem Statement
College students preparing for technical campus events—such as hackathons, technical seminars, and project demonstrations—must break down event goals, collect reliable reference material, build an actionable preparation plan, and verify that nothing critical is overlooked. Rather than using a single unstructured assistant prompt, this system demonstrates modular **multi-agent coordination** where specialized **Planner**, **Researcher**, and **Reviewer** components collaborate through a central **Orchestrator**, persist state and handoff traces in SQLite, and support an offline **Mock Mode** alongside environment-configured live LLM execution.

---

## 2. Features Implemented
1. **Feature 1 — Create Campus Preparation Project:** Streamlit `st.form` accepting fictional student name, event name, topic, and expected outcome with whitespace normalization, length bounds, non-numeric/non-punctuation validation, and duplicate detection.
2. **Feature 2 — Planner Agent (`agents/planner.py`):** Decomposes the topic and event type into categorized `research`, `preparation`, and `review` tasks. During a revision pass, preserves existing tasks and adds concrete tasks for each `requested_changes` item.
3. **Feature 3 — Researcher Agent (`agents/researcher.py`):** Loads `knowledge_base/*.json` and matches strictly against `project["topic"]` (ignoring `event_name`, `student_name`, and generic stopwords) plus optional approved `extra_document` text. Returns cited notes (`doc_id`, `title`, `location`) or an explicit `"missing"` status without inventing sources.
4. **Feature 4 — Reviewer Agent (`agents/reviewer.py`):** Evaluates the combined draft plan across three explicit criteria (`covers_goal`, `has_actionable_tasks`, `has_source_references`), returning `"approved"` or `"needs_improvement"` with actionable `requested_changes`.
5. **Feature 5 — Orchestrator & Shared State (`orchestrator/workflow.py`):** Clears prior run artifacts for idempotent re-runs, tracks shared state (`step_count`, `max_steps`, `revision_count`), logs every handoff in `agent_messages`, saves per-agent outputs in `agent_tasks`, enforces `MAX_STEPS` before every agent call, performs at most one revision loop when research is available, and persists final plans in `project_results`.

---

## 3. Application Architecture & Workflow

```text
User (Streamlit UI: app.py)
   │
   ▼
Orchestrator (orchestrator/workflow.py) ──[Check step_count < MAX_STEPS]
   │
   ├── Step 1 ──► Planner Agent (agents/planner.py)       ──► agent_tasks + agent_messages
   ├── Step 2 ──► Researcher Agent (agents/researcher.py) ──► agent_tasks + agent_messages
   ├── Combine ─► Internal build_draft_plan() (0 steps)
   └── Step 3 ──► Reviewer Agent (agents/reviewer.py)     ──► agent_tasks + agent_messages
                     │
                     ├── approved ────────────────────────────────► projects.status = "completed"
                     ├── research == "missing" (skip loop) ───────► projects.status = "needs_revision"
                     └── needs_improvement & revision_count < 1
                            └── Steps 4–6 (Re-plan → Re-research → Re-review)
                                   ├── approved ──────────────────► "completed"
                                   ├── still needs_improvement ───► "needs_revision"
                                   └── step_count >= MAX_STEPS ───► "stopped_step_limit"
```

---

## 4. Database & Knowledge Base Design

### SQLite Schema (`campus_companion.db`, `PRAGMA foreign_keys = ON`)
1. **`projects`:** `project_id` (PK), `student_name`, `event_name`, `topic`, `expected_outcome`, `status`
   - *Design Note:* Added `expected_outcome` to `projects` because Feature 1 captures it and Feature 4 requires the Reviewer to validate deliverable coverage against it.
2. **`agent_tasks`:** `task_id` (PK), `project_id` (FK), `agent_name`, `task_description`, `task_status`, `output`
3. **`agent_messages`:** `message_id` (PK), `project_id` (FK), `from_agent`, `to_agent`, `message_content`, `created_at`
4. **`project_results`:** `result_id` (PK), `project_id` (FK), `final_plan`, `reviewer_feedback`, `created_at`

### Fixed Status Constants
- **Project statuses:** `created`, `in_progress`, `completed`, `needs_revision`, `stopped_step_limit`, `failed`
- **Task statuses:** `pending`, `completed`, `missing_info`, `needs_improvement`, `failed`

### Local Knowledge Base (`knowledge_base/*.json`)
- `hackathon_guide.json` (`KB-HACK-01`, `KB-HACK-02`)
- `seminar_guide.json` (`KB-SEM-01`, `KB-SEM-02`)
- `demo_guide.json` (`KB-DEMO-01`, `KB-DEMO-02`)
- All entries use clearly labelled `SAMPLE:` fictional college handbook sources and topic-specific tags (stopwords removed; zero overlap with quantum error correction so Test Project 2 reliably exercises the missing-research path).

---

## 5. Prompts Used (Development & Agent Prompts)

### Development Prompt History
1. **Step 1 — Requirement Analysis:** Extracted functional requirements (Features 1–5), agent I/O contracts, 4 SQLite tables, constraints, test scenarios, and schema ambiguities (`expected_outcome`).
2. **Step 2 — Prompt & Solution Design:** Designed JSON agent prompts, Orchestrator step limits (`MAX_STEPS=6`), bounded 1-revision loop, fixed status enums, topic-only KB matching, and validation rules.
3. **Step 3 — Database & Knowledge Base:** Implemented `database/db.py`, `knowledge_base/*.json`, idempotent `seed_data.py`, `requirements.txt`, and `.env.example`.
4. **Step 4 — Agents, Orchestrator & Streamlit UI:** Built `agents/` (`llm_client.py`, `planner.py`, `researcher.py`, `reviewer.py`), `orchestrator/workflow.py`, `app.py`, and the modular `ui/` SaaS interface (`ui/styles.py`, `ui/helpers.py`, `ui/pages/`).
5. **Step 5 & 6 — Testing & Documentation:** Built `tests/test_workflows.py`, `README.md`, and `PROJECT_REPORT.md`.

### Core Agent System Prompts
- **Planner (`PLANNER_SYSTEM_PROMPT`):** Breaks goals into `research`, `preparation`, and `review` JSON tasks; forbidden from inventing facts or citations.
- **Researcher (`RESEARCHER_SYSTEM_PROMPT`):** Summarizes only supplied KB documents with explicit source IDs; returns `status="missing"` with empty lists when unmatched.
- **Reviewer (`REVIEWER_SYSTEM_PROMPT`):** Checks `covers_goal`, `has_actionable_tasks`, and `has_source_references`; returns `verdict` and `requested_changes` without rewriting the full plan.

---

## 6. Testing Performed

| Test Suite / Script | Command | Observed Result |
| :--- | :--- | :--- |
| Automated Unit Suite | `python -m unittest discover -s tests -v` | 6/6 tests passed (`OK` in 0.623s) covering schema/FKs, validation & duplicates, idempotent seeding, `MAX_STEPS` env validation, topic-only KB + `extra_document`, and all orchestrator scenarios |
| Standalone Agent Check | `python test_agents.py` | `[PASS]` for all 3 seeded projects in Mock Mode |
| Standalone Orchestrator Check | `python test_orchestrator.py` | `[PASS]` for all 6 checks (Project 1 3-step pass, idempotent re-run, Project 2 missing research 3-step `needs_revision`, Project 3 `max_steps=4` `stopped_step_limit`, Project 3 6-step revision approval, simulated exception `failed` with no traceback) |
| UI Syntax Check | `python -c "import ast; ast.parse(open('app.py').read())"` | Exited with code `0` |

---

## 7. Screenshot Evidence Checklist
Before final submission, capture and attach screenshots in your report/slides showing:
- [ ] **Projects & Validation:** New project creation success on the `Projects` page + empty-field validation `st.error` messages.
- [ ] **Project 1 (`completed`):** `Workflow Runs` showing `completed` badge, `3 / 6` steps, Planner Tasks, Researcher Notes with `KB-HACK-01`/`KB-HACK-02`, and Reviewer `Passed` badges.
- [ ] **Project 2 (Missing Research):** `Workflow Runs` & `Research` showing `needs_revision`, `Research Gap:` warning, and Reviewer `Failed` badge on `Includes source references`.
- [ ] **Project 3 (`MAX_STEPS=4` & Full 6-Step Trace):** Step-limit banner (`stopped_step_limit`) and `Database Explorer` / `Workflow Runs` showing `agent_tasks`, full 12-message `agent_messages` trace, and `project_results`.

---

## 8. Limitations & Future Improvements
- **Keyword-based KB retrieval:** Local mock/retrieval scoring uses exact token overlap; adding lightweight stemming or embedding search would improve recall on synonyms.
- **Document file upload:** `Workflow Runs` exposes `Approved Extra Document (Optional)` as a text input for pasted notes, and a `st.file_uploader` for `.txt`/`.md` files could be added alongside it in a future iteration.
- **Single-revision cap:** Limiting revisions to 1 prevents infinite loops, though complex goals in live LLM mode may occasionally benefit from configurable `MAX_REVISIONS`.

---

## 9. Learning Outcomes
- Designing clean separation of concerns between specialized AI agent roles (`Planner`, `Researcher`, `Reviewer`) and deterministic workflow control (`Orchestrator`).
- Enforcing guardrails in AI applications: structured JSON schemas, source grounding without hallucination, pre-step execution caps (`MAX_STEPS`), and exception-safe UI reporting.
- Managing relational state in SQLite (`PRAGMA foreign_keys = ON`, parameterized queries, idempotent seeding) alongside environment-based secret management (`.env` excluded via `.gitignore`).
