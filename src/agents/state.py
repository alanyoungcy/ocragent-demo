"""LangGraph agent state definitions."""

from __future__ import annotations

from typing import Any, TypedDict


class ExtractionState(TypedDict, total=False):
  """Shared state passed between LangGraph nodes."""

  document_path: str
  markdown: str
  parse_metadata: dict[str, Any]
  regions: list[dict[str, Any]]
  extraction_schema: dict[str, Any]
  extracted_fields: dict[str, Any]
  validation_notes: str
  output_path: str
  error: str
