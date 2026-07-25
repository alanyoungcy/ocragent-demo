"""Factory for document backends."""

from __future__ import annotations

from src.backends.ade import AdeBackend
from src.backends.base import DocumentBackend
from src.backends.deepseek import DeepseekBackend
from src.config import Settings


def get_document_backend(settings: Settings) -> DocumentBackend:
  provider = settings.document_provider
  if provider == "deepseek":
    return DeepseekBackend(settings)
  if provider == "ade":
    return AdeBackend(settings)
  raise ValueError(f"Unknown DOCUMENT_PROVIDER: {provider}")
