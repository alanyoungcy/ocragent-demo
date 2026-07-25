"""LangChain tools wrapping the configured document backend."""

from __future__ import annotations

import json
from pathlib import Path

from langchain_core.tools import tool

from src.backends.base import DocumentBackend
from src.documents import SUPPORTED_EXTENSIONS, list_supported_documents
from src.schemas import generic_schema


def build_document_tools(backend: DocumentBackend, raw_dir: Path) -> list:
  """Create LangChain tools bound to a document backend."""

  @tool
  def list_raw_documents() -> list[str]:
    """List document filenames available in the raw input folder."""
    paths = list_supported_documents(raw_dir)
    return [path.name for path in paths]

  @tool
  def parse_document(filename: str) -> dict:
    """Parse a document from the raw folder into Markdown via the configured OCR provider."""
    path = raw_dir / filename
    if not path.exists():
      return {"error": f"File not found: {filename}"}
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
      return {"error": f"Unsupported file type: {path.suffix}"}
    return backend.parse(path)

  @tool
  def extract_document_fields(markdown: str, schema_json: str | None = None) -> dict:
    """Extract structured fields from parsed Markdown using a JSON schema."""
    schema = json.loads(schema_json) if schema_json else generic_schema()
    return backend.extract(markdown=markdown, schema=schema)

  return [list_raw_documents, parse_document, extract_document_fields]
