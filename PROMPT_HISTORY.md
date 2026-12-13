# Prompt History — Multi-Agent Campus Companion

This document records the chronological sequence of prompts used during AI-assisted development of the **Multi-Agent Campus Companion** capstone project, following the assessment workflow from requirement analysis through testing and documentation.

---

## Prompt 1 — Requirement Analysis & Project Architecture

> **User Prompt:**
> I am building an Intermediate Capstone project called **Multi-Agent Campus Companion** using Python 3.10+, Streamlit, SQLite, a Python virtual environment, and Git/GitHub.
> Please analyze the requirements and propose a clean modular folder structure separating:
> 1. `database/` for SQLite persistence (`campus_companion.db` with `projects`, `agent_tasks`, `agent_messages`, and `project_results` tables)
> 2. `knowledge_base/` for local JSON reference guides
> 3. `agents/` for the **Planner**, **Researcher**, and **Reviewer** components plus an environment-driven LLM/Mock client
> 4. `orchestrator.py` for coordinating the workflow with shared state and a configurable `MAX_STEPS` limit
> 5. `app.py` for the Streamlit interface
>
> Make sure the app supports both an external OpenAI-compatible API endpoint (via environment variables, never hard-coded) and a clearly labelled deterministic **Mock Mode** fallback so everything runs and tests cleanly offline. List the key edge cases we should handle (missing research, Reviewer requesting revisions, step-limit stops, and invalid inputs).

---

## Prompt 2 — System Prompts & Agent Role Design

> **User Prompt:**
> Design the system prompts, JSON output contracts, and rule-based mock logic for the three specialized agents in `agents/`:
> 1. **Planner Agent (`agents/planner.py`)**: Breaks a student's event preparation goal into concrete `research`, `preparation`, and `review` tasks with `high`/`medium` priority. On Pass 1, generate initial tasks from `topic` and `event_name` without fabricating facts or citations; on a revision pass, accept `reviewer_feedback` and `requested_changes` and append targeted tasks to fix every reported gap.
> 2. **Researcher Agent (`agents/researcher.py`)**: Searches only the local `knowledge_base/*.json` files (plus an optional user-provided approved document) against the project `topic`, returning concise `[doc_id]`-tagged notes and grounded source references (`doc_id`, `title`, `location`). Add a strict guardrail so that if no matching document is found, it returns `status: "missing"` with empty `notes`/`sources` and a clear `missing_reason` instead of fabricating citations.
> 3. **Reviewer Agent (`agents/reviewer.py`)**: Checks three criteria on the combined `draft_plan` — (a) `covers_goal` against `expected_outcome` deliverables, (b) `has_actionable_tasks` (tasks start with action verbs and avoid vague wording), and (c) `has_source_references` — returning `verdict` (`approved` or `needs_improvement`), `feedback`, and `requested_changes`.
> 4. **Environment Client (`agents/llm_client.py`)**: Read `CAMPUS_MODE` (`auto`, `mock`, `llm`), `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, and `MAX_STEPS` via `python-dotenv` without exposing secrets.

---

## Prompt 3 — Database Schema, Knowledge Base & Sample Seed Data

> **User Prompt:**
> Create the SQLite database layer in `database/db.py`, the local knowledge base files in `knowledge_base/`, and an idempotent `seed_data.py` script:
> - Initialize `campus_companion.db` with `PRAGMA foreign_keys = ON` and the four required tables: `projects` (including `expected_outcome` and `status`), `agent_tasks`, `agent_messages`, and `project_results`.
> - Add `validate_project_input` (rejecting blank, too-short/too-long, and numeric-only values) and `find_duplicate_project` so duplicate `(student_name, event_name, topic)` entries are blocked gracefully.
> - Create three fictional local JSON knowledge-base guides (`hackathon_guide.json`, `seminar_guide.json`, `demo_guide.json`) covering hackathon prototyping/pitches, technical seminars, and IoT hardware demos.
> - In `seed_data.py`, insert 3 fictional sample projects designed to exercise all required test paths:
>   1. **Aarav Nair** — *Smart Campus Hackathon* ("AI Attendance System Prototype and 3-Minute Pitch") -> should find KB sources and get approved on Pass 1.
>   2. **Priya Sharma** — *Technical Seminar* ("Quantum Error Correction with Surface Codes") -> intentionally missing from KB to test missing-research handling and Reviewer flagging missing sources.
>   3. **Rohan Kulkarni** — *Project Demonstration* ("IoT Water Quality Monitor Demo") -> should find `KB-DEMO-01`, get `needs_improvement` on Pass 1 for uncovered deliverables (live sensor readings, architecture diagram, backup video), and get `approved` after a revision pass.

---

## Prompt 4 — Orchestrator & Shared-State Workflow Generation

> **User Prompt:**
> Implement `orchestrator.py` with `run_project_workflow(project_id, extra_document=None, max_steps=None, ...)` to coordinate **Planner -> Researcher -> Reviewer** in sequence using a shared state dictionary:
> - Record every planned task and agent execution outcome in `agent_tasks` (using `completed`, `missing_info`, `needs_improvement`, `failed`).
> - Log every inter-agent handoff (`Orchestrator -> Planner`, `Planner -> Orchestrator`, `Orchestrator -> Researcher`, `Researcher -> Orchestrator`, `Orchestrator -> Reviewer`, `Reviewer -> Orchestrator`, and `Orchestrator -> User`) in `agent_messages`.
> - Trigger a revision loop (`pass_number += 1`) when the Reviewer returns `needs_improvement` AND research was found, passing `reviewer_feedback` and `requested_changes` back to the Planner.
> - If research is `missing`, stop cleanly with project status `needs_revision` rather than looping infinitely.
> - Enforce `max_steps` before every agent call; if reached, stop cleanly with status `stopped_step_limit` and save the partial trace.
> - Catch unexpected runtime errors cleanly, update status to `failed`, and combine the final plan + reviewer feedback into `project_results`.

---

## Prompt 5 — Website-Style Streamlit UI, Landing Page & Interactive Features

> **User Prompt:**
> Redesign `app.py` so it looks like a polished modern web application rather than a plain form, with SVG/UI icons, cards, and extra student-friendly features:
> - **Landing Page & Easy Student Login**: Add a hero landing page showcasing the 4 agents (Planner, Researcher, Reviewer, Orchestrator) alongside a **Student Portal Sign In** card (supporting both custom student profile entry with Name/ID/Department and **1-Click Demo Login** for the 3 sample students). Include a top navigation bar with the active mode pill and a **Sign Out / Switch Student** button.
> - **Dashboard KPIs & Quick Event Templates**: Show live KPI cards (`Total Projects`, `My Projects`, `Completed Plans`, `KB Guides · Revision`) and quick event-type presets (`Hackathon Prototype`, `Technical Seminar`, `Project Demo / Expo`) in **1. Projects & Setup**, plus `All Projects` vs `My Projects Only` filtering.
> - **2. Multi-Agent Studio**: Add a 4-stage visual pipeline stepper (`1. Planner` → `2. Researcher` → `3. Reviewer` → `4. Final Plan`), optional **Approved Input Document** paste/upload area, an **Interactive Preparation Checklist** with a Student Readiness progress bar, grounded source citation cards, and a Reviewer Quality Scorecard.
> - **3. Trace & Final Plan**: Render color-coded inter-agent message timeline bubbles (`agent_messages`), the final Markdown plan, and `.md` / `.json` export buttons.
> - **4. Knowledge Base & Insights**: Add live keyword/tag search across `knowledge_base/*.json` cards and a project status bar chart alongside the SQLite snapshot.

---

## Prompt 6 — Testing, Debugging & Refinement

> **User Prompt:**
> Write automated tests in `test_agents.py` and `test_orchestrator.py` (using `unittest` and isolated temporary SQLite databases) to verify:
> 1. All 4 SQLite tables are created and input validation / duplicate blocking work properly.
> 2. Project 1 completes in 3 steps (`completed`) with grounded KB sources.
> 3. Project 2 stops cleanly with `needs_revision` when KB docs are missing, and succeeds (`completed` with `USER-DOC-01`) when an approved input document is provided.
> 4. Project 3 triggers `needs_improvement` on Pass 1, revises in Pass 2, and completes (`approved`) in 6 steps.
> 5. Setting `max_steps=2` or `max_steps=4` stops cleanly with `stopped_step_limit`.
> 6. Simulated agent failures set `failed` status and record an error message without crashing.
>
> Run both test suites, inspect any edge cases in deliverable keyword matching or step counting, and update `.gitignore` so `.venv/`, `.env`, and `*.db` are excluded before committing.

---

## Prompt 7 — Documentation & Submission Packaging

> **User Prompt:**
> Generate `README.md` (with setup instructions, environment configuration, architecture summary, and run commands) and `PROJECT_REPORT.md` covering all assessment sections: Problem Statement, Features Implemented, Application Architecture / Workflow, Database & Knowledge-Base Design, Screenshots, Prompts Used, Testing Performed, Limitations and Improvements, and Learning Outcomes.
