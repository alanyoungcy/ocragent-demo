"""LangGraph agent for schema extraction + validation (ADE-independent)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from src.config import PROJECT_ROOT, Settings, create_chat_openai

DEFAULT_EXTRACT_PROMPT = PROJECT_ROOT / "prompts" / "extract_system.txt"
DEFAULT_VALIDATE_PROMPT = PROJECT_ROOT / "prompts" / "validate_system.txt"
MAX_REFINE_LOOPS = 1


class LlmExtractionState(TypedDict, total=False):
  markdown: str
  extraction_schema: dict[str, Any]
  extracted_fields: dict[str, Any]
  validation_notes: str
  validation_status: Literal["ok", "needs_fix"]
  refine_count: int
  error: str


def _load_prompt(path: Path | None, default: Path) -> str:
  target = path if path and Path(path).exists() else default
  return Path(target).read_text(encoding="utf-8").strip()


def _parse_json_content(text: str) -> dict[str, Any]:
  raw = text.strip()
  if raw.startswith("```"):
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
  try:
    data = json.loads(raw)
  except json.JSONDecodeError:
    match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if not match:
      raise
    data = json.loads(match.group(0))
  if not isinstance(data, dict):
    raise ValueError("Extraction result must be a JSON object")
  return data


def _validation_status(notes: str) -> Literal["ok", "needs_fix"]:
  first = (notes or "").strip().splitlines()[0].upper() if notes else ""
  if first.startswith("NEEDS_FIX"):
    return "needs_fix"
  if first.startswith("OK"):
    return "ok"
  # Heuristic fallback
  lowered = notes.lower()
  if any(token in lowered for token in ("missing", "inconsist", "incorrect", "error")):
    return "needs_fix"
  return "ok"


def build_llm_extraction_graph(settings: Settings):
  """Build extract → validate → (optional refine) graph."""
  llm = create_chat_openai(settings, for_agent=True)
  extract_system = _load_prompt(
    settings.agent_extract_prompt_path, DEFAULT_EXTRACT_PROMPT
  )
  validate_system = _load_prompt(
    settings.agent_validate_prompt_path, DEFAULT_VALIDATE_PROMPT
  )

  def extract_node(state: LlmExtractionState) -> dict[str, Any]:
    schema = state.get("extraction_schema") or {}
    markdown = state.get("markdown") or ""
    messages = [
      SystemMessage(content=extract_system),
      HumanMessage(
        content=(
          "## JSON Schema\n"
          f"```json\n{json.dumps(schema, indent=2)}\n```\n\n"
          "## Document Markdown\n"
          f"{markdown[:20000]}"
        )
      ),
    ]
    response = llm.invoke(messages)
    content = response.content if isinstance(response.content, str) else str(response.content)
    fields = _parse_json_content(content)
    return {
      "extracted_fields": fields,
      "refine_count": state.get("refine_count", 0),
      "error": "",
    }

  def validate_node(state: LlmExtractionState) -> dict[str, Any]:
    messages = [
      SystemMessage(content=validate_system),
      HumanMessage(
        content=(
          f"## Extracted fields\n```json\n{json.dumps(state.get('extracted_fields', {}), indent=2)}\n```\n\n"
          f"## Source Markdown (truncated)\n{(state.get('markdown') or '')[:8000]}"
        )
      ),
    ]
    response = llm.invoke(messages)
    notes = response.content if isinstance(response.content, str) else str(response.content)
    return {
      "validation_notes": notes,
      "validation_status": _validation_status(notes),
    }

  def refine_node(state: LlmExtractionState) -> dict[str, Any]:
    schema = state.get("extraction_schema") or {}
    messages = [
      SystemMessage(
        content=(
          extract_system
          + "\n\nA previous extraction failed validation. "
          "Repair the JSON using the validation notes. Return ONLY corrected JSON."
        )
      ),
      HumanMessage(
        content=(
          f"## Validation notes\n{state.get('validation_notes', '')}\n\n"
          f"## Previous JSON\n```json\n{json.dumps(state.get('extracted_fields', {}), indent=2)}\n```\n\n"
          f"## JSON Schema\n```json\n{json.dumps(schema, indent=2)}\n```\n\n"
          f"## Document Markdown\n{(state.get('markdown') or '')[:16000]}"
        )
      ),
    ]
    response = llm.invoke(messages)
    content = response.content if isinstance(response.content, str) else str(response.content)
    fields = _parse_json_content(content)
    return {
      "extracted_fields": fields,
      "refine_count": int(state.get("refine_count", 0)) + 1,
      "error": "",
    }

  def route_after_validate(state: LlmExtractionState) -> str:
    if state.get("validation_status") == "needs_fix" and int(
      state.get("refine_count", 0)
    ) < MAX_REFINE_LOOPS:
      return "refine"
    return "end"

  graph = StateGraph(LlmExtractionState)
  graph.add_node("extract", extract_node)
  graph.add_node("validate", validate_node)
  graph.add_node("refine", refine_node)
  graph.add_edge(START, "extract")
  graph.add_edge("extract", "validate")
  graph.add_conditional_edges(
    "validate",
    route_after_validate,
    {"refine": "refine", "end": END},
  )
  graph.add_edge("refine", "validate")
  return graph.compile()


def run_llm_extraction(
  settings: Settings,
  *,
  markdown: str,
  schema: dict[str, Any],
) -> dict[str, Any]:
  """Run the LLM extraction agent and return fields + validation notes."""
  graph = build_llm_extraction_graph(settings)
  result = graph.invoke(
    {
      "markdown": markdown,
      "extraction_schema": schema,
      "refine_count": 0,
    }
  )
  return {
    "extracted_fields": result.get("extracted_fields") or {},
    "validation_notes": result.get("validation_notes") or "",
    "validation_status": result.get("validation_status") or "ok",
    "error": result.get("error") or "",
  }
