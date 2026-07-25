from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DocumentProvider = Literal["ade", "deepseek"]


class Settings(BaseSettings):
  model_config = SettingsConfigDict(
    env_file=PROJECT_ROOT / ".env",
    env_file_encoding="utf-8",
    extra="ignore",
  )

  # Provider switch: ade | deepseek
  document_provider: DocumentProvider = "ade"

  # Landing AI ADE (required when document_provider=ade)
  vision_agent_api_key: str | None = None

  # DeepSeek-OCR local Hugging Face model (required when document_provider=deepseek)
  deepseek_ocr_model: str = "deepseek-ai/DeepSeek-OCR"
  deepseek_ocr_device: str = "mps"  # mps | cuda | cpu | auto
  deepseek_ocr_prompt: str = (
    "<image>\n<|grounding|>Convert the document to markdown."
  )
  deepseek_ocr_dpi: int = 288  # DeepSeekOCR-Cli default
  deepseek_ocr_max_pages: int = 30
  deepseek_ocr_base_size: int = 1024
  deepseek_ocr_image_size: int = 640
  deepseek_ocr_crop_mode: bool = True
  # Optional legacy HTTP fields (ignored by local loader; kept for .env compatibility)
  deepseek_ocr_api_key: str | None = None
  deepseek_ocr_base_url: str | None = None

  # Orchestration LLM (extract / validate / chat)
  openai_api_key: str
  openai_model: str = "gpt-4o-mini"
  openai_base_url: str | None = None

  # Optional agent overrides (fall back to OPENAI_*)
  agent_model: str | None = None
  agent_base_url: str | None = None
  agent_api_key: str | None = None
  agent_extract_prompt_path: Path | None = None
  agent_validate_prompt_path: Path | None = None

  # Paths
  raw_dir: Path = PROJECT_ROOT / "raw"
  output_dir: Path = PROJECT_ROOT / "output"

  @model_validator(mode="after")
  def validate_provider_credentials(self) -> Settings:
    provider = (self.document_provider or "ade").strip().lower()
    if provider not in ("ade", "deepseek"):
      raise ValueError("DOCUMENT_PROVIDER must be 'ade' or 'deepseek'")
    object.__setattr__(self, "document_provider", provider)

    if provider == "ade" and not (self.vision_agent_api_key or "").strip():
      raise ValueError(
        "VISION_AGENT_API_KEY is required when DOCUMENT_PROVIDER=ade"
      )
    if provider == "deepseek" and not (self.deepseek_ocr_model or "").strip():
      raise ValueError(
        "DEEPSEEK_OCR_MODEL is required when DOCUMENT_PROVIDER=deepseek "
        "(Hugging Face model id, e.g. deepseek-ai/DeepSeek-OCR)"
      )
    return self

  def ensure_dirs(self) -> None:
    self.raw_dir.mkdir(parents=True, exist_ok=True)
    self.output_dir.mkdir(parents=True, exist_ok=True)

  @property
  def effective_agent_api_key(self) -> str:
    return self.agent_api_key or self.openai_api_key

  @property
  def effective_agent_model(self) -> str:
    return self.agent_model or self.openai_model

  @property
  def effective_agent_base_url(self) -> str | None:
    return self.agent_base_url or self.openai_base_url


def get_settings() -> Settings:
  return Settings()


def create_chat_openai(settings: Settings, *, for_agent: bool = False, **overrides):
  """Build a ChatOpenAI instance from settings, honoring an optional base URL."""
  from langchain_openai import ChatOpenAI

  if for_agent:
    kwargs = {
      "api_key": settings.effective_agent_api_key,
      "model": settings.effective_agent_model,
      "temperature": 0,
      **overrides,
    }
    base_url = settings.effective_agent_base_url
  else:
    kwargs = {
      "api_key": settings.openai_api_key,
      "model": settings.openai_model,
      "temperature": 0,
      **overrides,
    }
    base_url = settings.openai_base_url

  if base_url:
    kwargs["base_url"] = base_url
  return ChatOpenAI(**kwargs)
