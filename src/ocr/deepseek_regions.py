"""Parse DeepSeek-OCR grounding tags into ADE-compatible region boxes."""

from __future__ import annotations

import ast
import re
from typing import Any

# DeepSeek emits: <|ref|>title<|/ref|><|det|>[[x1,y1,x2,y2]]<|/det|>
# Coordinates are on a 0–999 grid (see modeling_deepseekocr.draw_bounding_boxes).
GROUNDING_RE = re.compile(
  r"<\|ref\|>(.*?)<\|/ref\|><\|det\|>(.*?)<\|/det\|>",
  re.DOTALL,
)
PAGE_MARKER_RE = re.compile(r"<!--\s*page\s+(\d+)\s*-->", re.IGNORECASE)


def strip_deepseek_grounding(markdown: str) -> str:
  """Remove grounding tags; keep human-readable markdown."""
  cleaned = GROUNDING_RE.sub("", markdown or "")
  cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
  return cleaned.strip()


def regions_from_deepseek_markdown(markdown: str, *, page: int = 1) -> list[dict[str, Any]]:
  """Convert ``<|ref|>/<|det|>`` tags on one page into normalized UI regions."""
  text = markdown or ""
  regions: list[dict[str, Any]] = []
  matches = list(GROUNDING_RE.finditer(text))

  for idx, match in enumerate(matches):
    label = (match.group(1) or "text").strip() or "text"
    raw_coords = (match.group(2) or "").strip()
    try:
      points_list = ast.literal_eval(raw_coords)
    except (SyntaxError, ValueError, TypeError):
      continue

    if not points_list:
      continue
    # Single box vs list of boxes
    if isinstance(points_list[0], (int, float)):
      points_list = [points_list]

    # Preview: markdown after this tag until the next tag
    end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
    preview = text[match.end() : end].strip()
    preview = strip_deepseek_grounding(preview)[:180]

    for box_idx, points in enumerate(points_list):
      if not isinstance(points, (list, tuple)) or len(points) < 4:
        continue
      try:
        x1, y1, x2, y2 = (float(points[0]), float(points[1]), float(points[2]), float(points[3]))
      except (TypeError, ValueError):
        continue

      xmin = max(0.0, min(1.0, min(x1, x2) / 999.0))
      xmax = max(0.0, min(1.0, max(x1, x2) / 999.0))
      ymin = max(0.0, min(1.0, min(y1, y2) / 999.0))
      ymax = max(0.0, min(1.0, max(y1, y2) / 999.0))
      if xmax <= xmin or ymax <= ymin:
        continue

      regions.append(
        {
          "id": f"ds-p{page}-{idx}-{box_idx}",
          "type": label,
          "page": int(page),
          "box": {"xmin": xmin, "ymin": ymin, "xmax": xmax, "ymax": ymax},
          "preview": preview,
        }
      )

  return regions


def regions_from_multipage_markdown(markdown: str) -> list[dict[str, Any]]:
  """Split on ``<!-- page N -->`` markers and collect regions for each page."""
  text = markdown or ""
  markers = list(PAGE_MARKER_RE.finditer(text))
  if not markers:
    return regions_from_deepseek_markdown(text, page=1)

  regions: list[dict[str, Any]] = []
  for i, marker in enumerate(markers):
    page = int(marker.group(1))
    start = marker.end()
    end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
    chunk = text[start:end]
    regions.extend(regions_from_deepseek_markdown(chunk, page=page))
  return regions
