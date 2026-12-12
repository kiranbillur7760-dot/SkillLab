"""Researcher Agent: retrieves grounded notes and source references from the local KB."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from agents.llm_client import call_llm, get_mode

RESEARCHER_SYSTEM_PROMPT = (
    "You are the Researcher Agent for a Campus Companion assistant. Your job is to "
    "summarize ONLY the provided local knowledge base documents to support the student's "
    "topic and research tasks. Every note must be backed by a source reference from the "
    "supplied documents. If no relevant documents are provided or found, set 'status' to "
    "'missing', leave 'notes' and 'sources' empty, and explain what is missing in "
    "'missing_reason'. Return ONLY valid JSON with keys 'status', 'notes', 'sources', "
    "and 'missing_reason'. Do NOT fabricate facts, URLs, book titles, or source IDs."
)

DEFAULT_KB_DIR = Path(__file__).resolve().parent.parent / "knowledge_base"

# Common words and generic event nouns ignored so unrelated KB entries never match.
RESEARCH_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "based",
    "by",
    "demo",
    "event",
    "for",
    "from",
    "guide",
    "in",
    "into",
    "is",
    "it",
    "minute",
    "minutes",
    "of",
    "on",
    "or",
    "project",
    "system",
    "the",
    "to",
    "using",
    "with",
    "3-minute",
}


def _tokenize_topic(text: str) -> set[str]:
    """Lowercase text, split into alphanumeric/hyphen tokens, and remove stopwords."""
    raw_tokens = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())
    return {
        tok
        for tok in raw_tokens
        if len(tok) > 1 and tok not in RESEARCH_STOPWORDS
    }


def _load_kb_entries(kb_dir: Path = DEFAULT_KB_DIR) -> list[dict[str, Any]]:
    """Load all JSON knowledge-base files from the knowledge_base/ directory."""
    entries: list[dict[str, Any]] = []
    if not kb_dir.exists():
        return entries

    for json_file in sorted(kb_dir.glob("*.json")):
        with json_file.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict):
                    entries.append(entry)
    return entries


def _score_entry_against_topic(
    entry: dict[str, Any], topic_tokens: set[str]
) -> int:
    """
    Score a KB entry using ONLY its tags and title against the project topic tokens.
    Generic stopwords are excluded so incidental words cannot create false matches.
    """
    tag_tokens: set[str] = set()
    for tag in entry.get("tags", []):
        tag_tokens.update(_tokenize_topic(str(tag)))

    title_tokens = _tokenize_topic(str(entry.get("title", "")))
    searchable_tokens = tag_tokens | title_tokens
    return len(topic_tokens & searchable_tokens)


def _search_extra_document(
    extra_document: str | None, topic_tokens: set[str]
) -> dict[str, Any] | None:
    """
    Search optional user-provided approved input text against topic tokens.
    Returns a synthetic KB entry if relevant content is found, else None.
    """
    if not extra_document or not extra_document.strip():
        return None

    doc_text = extra_document.strip()
    doc_tokens = _tokenize_topic(doc_text)
    if not (topic_tokens & doc_tokens):
        return None

    lines = [line.strip() for line in doc_text.splitlines() if line.strip()]
    matched_lines = [
        line for line in lines if (_tokenize_topic(line) & topic_tokens)
    ]
    excerpt_lines = matched_lines[:3] if matched_lines else lines[:3]

    return {
        "doc_id": "USER-DOC-01",
        "title": "Approved Input Document",
        "content": " ".join(excerpt_lines),
        "source": "User-Provided Approved Input Document",
    }


def _extract_concise_note(entry: dict[str, Any]) -> str:
    """Summarize a matched KB entry concisely with its doc_id tag."""
    doc_id = str(entry.get("doc_id", "KB")).strip()
    content = str(entry.get("content", "")).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", content) if s.strip()]
    snippet = " ".join(sentences[:2]) if sentences else content
    return f"[{doc_id}] {snippet}"


def run_researcher(
    project: dict[str, Any],
    research_tasks: list[dict[str, Any]] | None = None,
    extra_document: str | None = None,
    kb_dir: Path = DEFAULT_KB_DIR,
) -> dict[str, Any]:
    """
    Search local knowledge_base/*.json (and optional extra_document) using project['topic'] ONLY.

    Never searches on event_name or student_name, and never fabricates notes or sources
    when no matching documents are found.
    """
    topic = str(project.get("topic", "")).strip()
    if not topic:
        raise ValueError("Project must contain 'topic' for the Researcher.")

    topic_tokens = _tokenize_topic(topic)
    kb_entries = _load_kb_entries(kb_dir=kb_dir)

    scored_matches: list[tuple[int, dict[str, Any]]] = []
    if topic_tokens:
        for entry in kb_entries:
            score = _score_entry_against_topic(entry, topic_tokens)
            if score > 0:
                scored_matches.append((score, entry))

    scored_matches.sort(key=lambda pair: pair[0], reverse=True)
    matched_entries = [pair[1] for pair in scored_matches]

    extra_entry = _search_extra_document(extra_document, topic_tokens)
    if extra_entry is not None:
        matched_entries.append(extra_entry)

    # Hard guardrail: if nothing matched, return "missing" in BOTH mock and LLM modes
    # so the LLM can never hallucinate facts or fake citations.
    if not matched_entries:
        return {
            "status": "missing",
            "notes": [],
            "sources": [],
            "missing_reason": (
                f"No matching documents found in the local knowledge base for topic '{topic}'."
            ),
        }

    mode = get_mode()
    if mode == "llm":
        payload = {
            "topic": topic,
            "research_tasks": research_tasks or [],
            "matched_documents": [
                {
                    "doc_id": e.get("doc_id", ""),
                    "title": e.get("title", ""),
                    "content": e.get("content", ""),
                    "source": e.get("source", ""),
                }
                for e in matched_entries
            ],
        }
        raw = call_llm(RESEARCHER_SYSTEM_PROMPT, payload)
        status = str(raw.get("status", "found")).strip().lower()
        if status != "missing":
            status = "found"
        notes = [str(n).strip() for n in raw.get("notes", []) if str(n).strip()]
        sources = raw.get("sources", [])
        if status == "found" and (not notes or not sources):
            raise ValueError("LLM Researcher must return notes and sources when status is 'found'.")
        return {
            "status": status,
            "notes": notes,
            "sources": sources if isinstance(sources, list) else [],
            "missing_reason": str(raw.get("missing_reason", "")).strip(),
        }

    # Rule-based Mock Mode: build concise notes directly from matched KB entries.
    notes = [_extract_concise_note(entry) for entry in matched_entries]
    sources = [
        {
            "doc_id": str(entry.get("doc_id", "")),
            "title": str(entry.get("title", "")),
            "location": str(entry.get("source", "")),
        }
        for entry in matched_entries
    ]

    return {
        "status": "found",
        "notes": notes,
        "sources": sources,
        "missing_reason": "",
    }
