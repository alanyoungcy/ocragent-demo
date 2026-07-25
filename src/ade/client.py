"""Thin wrapper around the Landing AI ADE Python SDK."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from landingai_ade import LandingAIADE
from pydantic import BaseModel

from src.ade.regions import serialize_metadata, serialize_regions
from src.documents import SUPPORTED_EXTENSIONS, list_supported_documents

# Re-export for callers that still import from here
__all__ = ["ADEClient", "SUPPORTED_EXTENSIONS", "list_supported_documents"]


class ADEClient:
  """Parse and extract documents via Landing AI ADE v2 API."""

  def __init__(self, api_key: str) -> None:
    self._client = LandingAIADE(apikey=api_key)

  def parse_document(self, document_path: Path) -> dict[str, Any]:
    """Parse a local document into layout-aware Markdown + grounded regions."""
    with document_path.open("rb") as document:
      response = self._client.v2.parse(
        document=document,
        options={"inline_markdown": True},
      )

    markdown = response.markdown or ""
    # Prefer structure markdown if top-level is empty
    if not markdown and response.structure is not None:
      markdown = getattr(response.structure, "markdown", None) or ""

    regions = serialize_regions(response.structure, markdown)
    metadata = serialize_metadata(response.metadata)
    if isinstance(metadata, dict):
      metadata = {**metadata, "provider": "ade"}
    else:
      metadata = {"provider": "ade"}

    structure = None
    if response.structure is not None and hasattr(response.structure, "model_dump"):
      structure = response.structure.model_dump(exclude_none=True)

    return {
      "markdown": markdown,
      "metadata": metadata,
      "regions": regions,
      "structure": structure,
      "chunks": getattr(response, "chunks", None),
    }

  def extract_fields(
    self,
    markdown: str,
    schema: dict[str, Any] | type[BaseModel] | str,
  ) -> dict[str, Any]:
    """Extract structured fields from parsed Markdown using a JSON schema."""
    if isinstance(schema, dict):
      schema = json.dumps(schema)

    response = self._client.v2.extract(markdown=markdown, schema=schema)
    extraction = getattr(response, "extraction", response)
    if hasattr(extraction, "model_dump"):
      return extraction.model_dump()
    if isinstance(extraction, dict):
      return extraction
    return {"result": extraction}

  @staticmethod
  def list_documents(raw_dir: Path) -> list[Path]:
    """Deprecated alias — use src.documents.list_supported_documents."""
    return list_supported_documents(raw_dir)
