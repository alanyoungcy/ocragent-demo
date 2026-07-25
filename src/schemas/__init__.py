"""Pydantic models and JSON schemas for field extraction."""

from pydantic import BaseModel, Field


class GenericDocumentFields(BaseModel):
  """Default extraction schema — customize per document type."""

  document_title: str | None = Field(
    default=None, description="Title or heading of the document"
  )
  document_date: str | None = Field(
    default=None, description="Primary date on the document (ISO format if possible)"
  )
  parties: list[str] = Field(
    default_factory=list, description="Names of people or organizations mentioned"
  )
  summary: str | None = Field(
    default=None, description="Brief summary of the document contents"
  )
  key_amounts: list[str] = Field(
    default_factory=list, description="Monetary amounts or financial figures found"
  )


def generic_schema() -> dict:
  """Return a JSON schema dict suitable for ADE extract."""
  return GenericDocumentFields.model_json_schema()
