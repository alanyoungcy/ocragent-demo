"""LangGraph node implementations for the extraction pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from src.ade.client import ADEClient
from src.agents.state import ExtractionState
from src.schemas import generic_schema


def parse_node(state: ExtractionState, ade_client: ADEClient) -> dict[str, Any]:
  """Deprecated ADE-only node. Prefer ``src.agents.pipeline.run_parse``."""
  document_path = Path(state["document_path"])
  result = ade_client.parse_document(document_path)
  metadata = result.get("metadata")
  return {
    "markdown": result["markdown"],
    "parse_metadata": metadata if isinstance(metadata, dict) else {},
    "regions": result.get("regions") or [],
    "error": "",
  }


def extract_node(state: ExtractionState, ade_client: ADEClient) -> dict[str, Any]:
  """Deprecated ADE-only node. Prefer ``src.agents.pipeline.run_extract_from_markdown``."""
  schema = state.get("extraction_schema") or generic_schema()
  fields = ade_client.extract_fields(markdown=state["markdown"], schema=schema)
  return {"extracted_fields": fields, "error": ""}


def validate_node(state: ExtractionState, llm: ChatOpenAI) -> dict[str, Any]:
  """Use the LLM to sanity-check extracted fields against the source Markdown."""
  messages = [
    SystemMessage(
      content=(
        "You are a document extraction validator. "
        "Review the extracted JSON against the source Markdown. "
        "Note any missing fields, inconsistencies, or low-confidence values. "
        "Be concise."
      )
    ),
    HumanMessage(
      content=(
        f"## Extracted fields\n```json\n{json.dumps(state['extracted_fields'], indent=2)}\n```\n\n"
        f"## Source Markdown (truncated)\n{state['markdown'][:8000]}"
      )
    ),
  ]
  response = llm.invoke(messages)
  return {"validation_notes": response.content}


def save_node(state: ExtractionState, output_dir: Path) -> dict[str, Any]:
  """Persist extraction results to the output folder."""
  document_path = Path(state["document_path"])
  stem = document_path.stem
  output_path = output_dir / f"{stem}_extraction.json"

  payload = {
    "source": document_path.name,
    "extracted_fields": state.get("extracted_fields", {}),
    "validation_notes": state.get("validation_notes", ""),
    "parse_metadata": state.get("parse_metadata", {}),
    "regions": state.get("regions") or [],
  }
  output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
  return {"output_path": str(output_path)}
