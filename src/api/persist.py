"""Persist / load parse & extract sidecars under output/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def sidecar_paths(output_dir: Path, stem: str) -> dict[str, Path]:
  return {
    "parse": output_dir / f"{stem}_parse.md",
    "grounded": output_dir / f"{stem}_grounded.mmd",
    "regions": output_dir / f"{stem}_regions.json",
    "meta": output_dir / f"{stem}_parse_meta.json",
    "extraction": output_dir / f"{stem}_extraction.json",
  }


def write_parse_sidecars(
  output_dir: Path,
  stem: str,
  *,
  markdown: str,
  grounded_markdown: str = "",
  regions: list[dict[str, Any]] | None = None,
  parse_metadata: dict[str, Any] | None = None,
) -> None:
  output_dir.mkdir(parents=True, exist_ok=True)
  paths = sidecar_paths(output_dir, stem)
  paths["parse"].write_text(markdown or "", encoding="utf-8")
  if grounded_markdown:
    paths["grounded"].write_text(grounded_markdown, encoding="utf-8")
  paths["regions"].write_text(
    json.dumps(regions or [], indent=2),
    encoding="utf-8",
  )
  if parse_metadata is not None:
    paths["meta"].write_text(
      json.dumps(parse_metadata, indent=2),
      encoding="utf-8",
    )


def load_parse_sidecars(output_dir: Path, stem: str) -> dict[str, Any]:
  paths = sidecar_paths(output_dir, stem)
  out: dict[str, Any] = {
    "markdown": "",
    "grounded_markdown": "",
    "regions": [],
    "parse_metadata": {},
  }
  if paths["parse"].exists():
    out["markdown"] = paths["parse"].read_text(encoding="utf-8")
  if paths["grounded"].exists():
    out["grounded_markdown"] = paths["grounded"].read_text(encoding="utf-8")
  if paths["regions"].exists():
    try:
      loaded = json.loads(paths["regions"].read_text(encoding="utf-8"))
      if isinstance(loaded, list):
        out["regions"] = loaded
    except json.JSONDecodeError:
      pass
  if paths["meta"].exists():
    try:
      meta = json.loads(paths["meta"].read_text(encoding="utf-8"))
      if isinstance(meta, dict):
        out["parse_metadata"] = meta
    except json.JSONDecodeError:
      pass
  return out


def load_extraction_sidecar(output_dir: Path, stem: str) -> dict[str, Any]:
  path = sidecar_paths(output_dir, stem)["extraction"]
  if not path.exists():
    return {}
  try:
    payload = json.loads(path.read_text(encoding="utf-8"))
  except json.JSONDecodeError:
    return {}
  return payload if isinstance(payload, dict) else {}
