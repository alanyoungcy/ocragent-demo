"""DeepSeek-OCR + LLM agent document backend."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agents.llm_extraction import run_llm_extraction
from src.config import Settings
from src.ocr.deepseek_client import DeepseekOcrClient
from src.schemas import generic_schema


class DeepseekBackend:
  provider = "deepseek"

  def __init__(self, settings: Settings) -> None:
    if not settings.deepseek_ocr_model:
      raise ValueError("DEEPSEEK_OCR_MODEL is required for DeepSeek backend")
    self._settings = settings
    self._ocr = DeepseekOcrClient(
      model=settings.deepseek_ocr_model,
      prompt=settings.deepseek_ocr_prompt,
      device=settings.deepseek_ocr_device,
      dpi=settings.deepseek_ocr_dpi,
      max_pages=settings.deepseek_ocr_max_pages,
      base_size=settings.deepseek_ocr_base_size,
      image_size=settings.deepseek_ocr_image_size,
      crop_mode=settings.deepseek_ocr_crop_mode,
    )

  def parse(
    self,
    path: Path,
    on_page: Any | None = None,
  ) -> dict[str, Any]:
    result = self._ocr.parse_document(path, on_page=on_page)
    return {
      "markdown": result.get("markdown") or "",
      "grounded_markdown": result.get("grounded_markdown") or "",
      "parse_metadata": result.get("metadata") or {"provider": "deepseek"},
      "regions": result.get("regions") or [],
      "error": "",
    }

  def extract(self, markdown: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
    result = run_llm_extraction(
      self._settings,
      markdown=markdown,
      schema=schema or generic_schema(),
    )
    return {
      "extracted_fields": result.get("extracted_fields") or {},
      "validation_notes": result.get("validation_notes") or "",
      "error": result.get("error") or "",
    }
