"""Normalize ADE v2 parse structure into UI-friendly region boxes."""

from __future__ import annotations

from typing import Any


def _to_dict(obj: Any) -> Any:
  if obj is None:
    return None
  if hasattr(obj, "model_dump"):
    return obj.model_dump(exclude_none=False)
  if isinstance(obj, dict):
    return obj
  return obj


def _box_dict(box: Any) -> dict[str, float] | None:
  data = _to_dict(box)
  if not isinstance(data, dict):
    return None
  keys = ("xmin", "ymin", "xmax", "ymax")
  if not all(data.get(k) is not None for k in keys):
    return None
  return {k: float(data[k]) for k in keys}


def _preview_from_range(markdown: str, grounding: dict | None) -> str:
  if not markdown or not grounding:
    return ""
  rng = grounding.get("range") or {}
  start = rng.get("start")
  end = rng.get("end")
  if start is None or end is None:
    return ""
  try:
    return markdown[int(start) : int(end)].strip()[:180]
  except (TypeError, ValueError):
    return ""


def serialize_regions(structure: Any, markdown: str = "") -> list[dict[str, Any]]:
  """Flatten document structure into drawable regions (page + normalized box)."""
  root = _to_dict(structure)
  if not isinstance(root, dict):
    return []

  regions: list[dict[str, Any]] = []
  pages = root.get("children") or []

  for page_node in pages:
    if not isinstance(page_node, dict):
      continue
    page_grounding = page_node.get("grounding") or {}
    default_page = page_grounding.get("page") or page_node.get("page") or 1
    for element in page_node.get("children") or []:
      _collect_element(element, default_page, markdown, regions, skip_cells=True)

  return regions


def _collect_element(
  element: Any,
  default_page: int,
  markdown: str,
  regions: list[dict[str, Any]],
  *,
  skip_cells: bool,
) -> None:
  data = _to_dict(element)
  if not isinstance(data, dict):
    return

  el_type = str(data.get("type") or "unknown")
  if skip_cells and el_type == "table_cell":
    return

  grounding = data.get("grounding") or {}
  box = _box_dict(grounding.get("box"))
  page = grounding.get("page") or default_page

  if box:
    preview = data.get("markdown") or _preview_from_range(markdown, grounding)
    preview = preview.strip()[:180] if isinstance(preview, str) else ""
    regions.append(
      {
        "id": str(data.get("id") or f"{el_type}-{len(regions)}"),
        "type": el_type,
        "page": int(page) if page is not None else 1,
        "box": box,
        "preview": preview,
      }
    )

  for child in data.get("children") or []:
    _collect_element(child, default_page, markdown, regions, skip_cells=skip_cells)


def serialize_metadata(metadata: Any) -> dict[str, Any]:
  data = _to_dict(metadata)
  return data if isinstance(data, dict) else {}
