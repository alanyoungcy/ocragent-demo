"""Landing AI ADE document backend."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.ade.client import ADEClient
from src.config import Settings, create_chat_openai
from src.schemas import generic_schema


class AdeBackend:
  provider = "ade"

  def __init__(self, settings: Settings) -> None:
    if not settings.vision_agent_api_key:
      raise ValueError("VISION_AGENT_API_KEY is required for ADE backend")
    self._settings = settings
    self._client = ADEClient(api_key=settings.vision_agent_api_key)
    self._llm = create_chat_openai(settings, for_agent=True)

  def parse(self, path: Path) -> dict[str, Any]:
    result = self._client.parse_document(path)
    metadata = result.get("metadata")
    if not isinstance(metadata, dict):
      metadata = {}
    metadata = {**metadata, "provider": "ade"}
    return {
      "markdown": result.get("markdown") or "",
      "parse_metadata": metadata,
      "regions": result.get("regions") or [],
      "error": "",
    }

  def extract(self, markdown: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
    from langchain_core.messages import HumanMessage, SystemMessage
    import json

    extraction_schema = schema or generic_schema()
    fields = self._client.extract_fields(markdown=markdown, schema=extraction_schema)

    messages = [
      SystemMessage(
        content=(
          "You are a document extraction validator. "
          "Review the extracted JSON against the source Markdown. "
          "Note any missing fields, inconsistencies, or low-confidence values. "
          "Be concise."
        )
      ),
      HumanMessage(
        content=(
          f"## Extracted fields\n```json\n{json.dumps(fields, indent=2)}\n```\n\n"
          f"## Source Markdown (truncated)\n{markdown[:8000]}"
        )
      ),
    ]
    response = self._llm.invoke(messages)
    notes = response.content if isinstance(response.content, str) else str(response.content)
    return {
      "extracted_fields": fields,
      "validation_notes": notes,
      "error": "",
    }
