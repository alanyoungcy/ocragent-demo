"""Shared document path helpers (provider-agnostic)."""

from __future__ import annotations

from pathlib import Path

SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".tif", ".webp"}


def list_supported_documents(raw_dir: Path) -> list[Path]:
  """Return supported document paths from the raw folder."""
  if not raw_dir.exists():
    return []
  return sorted(
    path
    for path in raw_dir.iterdir()
    if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
  )
