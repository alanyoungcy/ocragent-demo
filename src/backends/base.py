"""Shared document backend protocol."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol


class DocumentBackend(Protocol):
  """Parse a document and extract structured fields."""

  provider: str

  def parse(self, path: Path) -> dict[str, Any]:
    """Return markdown, parse_metadata, regions."""
    ...

  def extract(self, markdown: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Return extracted_fields and validation_notes."""
    ...
