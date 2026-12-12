"""Agents package for the Multi-Agent Campus Companion."""

from agents.llm_client import call_llm, get_max_steps, get_mode
from agents.planner import PLANNER_SYSTEM_PROMPT, run_planner
from agents.researcher import RESEARCHER_SYSTEM_PROMPT, run_researcher
from agents.reviewer import REVIEWER_SYSTEM_PROMPT, run_reviewer

__all__ = [
    "get_mode",
    "get_max_steps",
    "call_llm",
    "PLANNER_SYSTEM_PROMPT",
    "run_planner",
    "RESEARCHER_SYSTEM_PROMPT",
    "run_researcher",
    "REVIEWER_SYSTEM_PROMPT",
    "run_reviewer",
]
