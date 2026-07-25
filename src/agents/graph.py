"""LangGraph workflow for agentic document extraction."""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph

from src.agents.nodes import save_node
from src.agents.pipeline import (
  run_extract_from_markdown,
  run_full_extraction,
  run_parse,
)
from src.agents.state import ExtractionState
from src.backends.factory import get_document_backend
from src.config import Settings
from src.schemas import generic_schema


def build_extraction_graph(settings: Settings):
  """Build parse → extract → save using the configured document backend."""
  backend = get_document_backend(settings)

  def parse_step(state: ExtractionState) -> dict[str, Any]:
    path = Path(state["document_path"])
    result = backend.parse(path)
    return {
      "markdown": result.get("markdown", ""),
      "parse_metadata": result.get("parse_metadata", {}),
      "regions": result.get("regions") or [],
      "error": result.get("error", ""),
    }

  def extract_step(state: ExtractionState) -> dict[str, Any]:
    schema = state.get("extraction_schema") or generic_schema()
    result = backend.extract(markdown=state.get("markdown") or "", schema=schema)
    return {
      "extracted_fields": result.get("extracted_fields") or {},
      "validation_notes": result.get("validation_notes") or "",
      "error": result.get("error", ""),
    }

  graph = StateGraph(ExtractionState)
  graph.add_node("parse", parse_step)
  graph.add_node("extract", extract_step)
  graph.add_node("save", partial(save_node, output_dir=settings.output_dir))
  graph.add_edge(START, "parse")
  graph.add_edge("parse", "extract")
  graph.add_edge("extract", "save")
  graph.add_edge("save", END)
  return graph.compile()


def run_extraction(
  document_path: Path,
  settings: Settings,
  schema: dict | None = None,
) -> dict:
  """Run the full extraction pipeline on a single document."""
  return run_full_extraction(document_path, settings, schema=schema)


__all__ = [
  "build_extraction_graph",
  "run_extraction",
  "run_extract_from_markdown",
  "run_full_extraction",
  "run_parse",
]
