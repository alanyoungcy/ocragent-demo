"""Parse / extract helpers for the API (and CLI reuse)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.agents.nodes import save_node
from src.agents.state import ExtractionState
from src.backends.factory import get_document_backend
from src.config import Settings
from src.schemas import generic_schema


def run_parse(
  document_path: Path,
  settings: Settings,
  on_page: Any | None = None,
) -> dict[str, Any]:
  """Parse a document into Markdown via the configured provider.

  ``on_page`` (optional) is called after each page with
  ``{page, page_count, markdown, grounded_markdown, regions}``.
  """
  settings.ensure_dirs()
  backend = get_document_backend(settings)

  if backend.provider == "deepseek":
    result = backend.parse(document_path, on_page=on_page)
  else:
    result = backend.parse(document_path)
    if on_page and not result.get("error"):
      regions = result.get("regions") or []
      on_page(
        {
          "page": 1,
          "page_count": 1,
          "markdown": result.get("markdown") or "",
          "grounded_markdown": result.get("grounded_markdown") or "",
          "regions": regions,
        }
      )

  metadata = result.get("parse_metadata") or {}
  if "provider" not in metadata:
    metadata = {**metadata, "provider": backend.provider}
  return {
    "source": document_path.name,
    "markdown": result.get("markdown", ""),
    "grounded_markdown": result.get("grounded_markdown", ""),
    "parse_metadata": metadata,
    "regions": result.get("regions") or [],
    "provider": backend.provider,
    "error": result.get("error", ""),
  }


def run_extract_from_markdown(
  document_path: Path,
  markdown: str,
  settings: Settings,
  schema: dict | None = None,
  parse_metadata: dict | None = None,
  *,
  persist: bool = True,
) -> dict[str, Any]:
  """Extract + validate from already-parsed Markdown via the configured provider."""
  settings.ensure_dirs()
  backend = get_document_backend(settings)
  extraction_schema = schema or generic_schema()
  extracted = backend.extract(markdown=markdown, schema=extraction_schema)

  state: ExtractionState = {
    "document_path": str(document_path),
    "markdown": markdown,
    "parse_metadata": parse_metadata or {},
    "extraction_schema": extraction_schema,
    "extracted_fields": extracted.get("extracted_fields") or {},
    "validation_notes": extracted.get("validation_notes") or "",
    "error": extracted.get("error") or "",
  }
  if persist:
    state.update(save_node(state, output_dir=settings.output_dir))

  return {
    "source": document_path.name,
    "extracted_fields": state.get("extracted_fields", {}),
    "validation_notes": state.get("validation_notes", ""),
    "parse_metadata": state.get("parse_metadata", {}),
    "output_path": state.get("output_path", ""),
    "error": state.get("error", ""),
  }


def run_full_extraction(
  document_path: Path,
  settings: Settings,
  schema: dict | None = None,
) -> dict[str, Any]:
  """Parse then extract (full pipeline)."""
  parsed = run_parse(document_path, settings)
  if parsed.get("error"):
    return parsed
  return run_extract_from_markdown(
    document_path,
    markdown=parsed["markdown"],
    settings=settings,
    schema=schema,
    parse_metadata=parsed.get("parse_metadata"),
  )


def load_schema_file(path: Path) -> dict:
  return json.loads(path.read_text(encoding="utf-8"))
