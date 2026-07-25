"""ReAct-style agent that uses document tools to explore and extract documents."""

from __future__ import annotations

from typing import Any

from langgraph.prebuilt import create_react_agent

from src.backends.factory import get_document_backend
from src.config import Settings, create_chat_openai
from src.tools.ade_tools import build_document_tools

SYSTEM_PROMPT = """\
You are a document extraction assistant. You have tools to:
1. List documents in the raw/ input folder
2. Parse documents into Markdown using the configured OCR provider
3. Extract structured fields from parsed Markdown

When the user asks to process a document:
- First list available documents if the filename is unclear
- Parse the document, then extract fields using an appropriate schema
- Summarize the extracted data clearly

Be concise and report any errors from the tools.
"""

GROUNDED_SYSTEM_PROMPT = """\
You are Capco Agentic Document Processing assistant for wealth & asset management documents.

You have access to the already-parsed Markdown and (when available) structured extraction JSON
for the current document. Answer questions using that context. Be precise with numbers,
account holders, holdings, and dates. If something is not in the context, say so clearly.

Do not invent figures. Prefer extracted JSON for structured fields; use Markdown for narrative
or table details not present in the JSON.
"""


def build_document_agent(settings: Settings):
  """Create a LangGraph ReAct agent with provider-aware document tools."""
  backend = get_document_backend(settings)
  tools = build_document_tools(backend, settings.raw_dir)
  llm = create_chat_openai(settings, for_agent=True)
  return create_react_agent(llm, tools, prompt=SYSTEM_PROMPT)


def build_grounded_chat_context(
  *,
  source: str,
  markdown: str,
  extracted_fields: dict[str, Any] | None = None,
) -> str:
  """Build system context for document-grounded Q&A."""
  import json

  fields_block = ""
  if extracted_fields:
    fields_block = (
      "\n\n## Extracted fields (JSON)\n```json\n"
      f"{json.dumps(extracted_fields, indent=2)[:12000]}\n```"
    )

  # Keep prompt bounded for demo latency
  md = markdown[:20000] if markdown else "(no parsed markdown yet)"
  return (
    f"{GROUNDED_SYSTEM_PROMPT}\n\n"
    f"## Document\n{source}\n\n"
    f"## Parsed Markdown\n{md}"
    f"{fields_block}"
  )


def chat_about_document(
  settings: Settings,
  *,
  source: str,
  markdown: str,
  extracted_fields: dict[str, Any] | None,
  messages: list[dict[str, str]],
) -> str:
  """Multi-turn grounded chat without re-running ADE by default."""
  from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

  llm = create_chat_openai(settings, for_agent=True)
  system = build_grounded_chat_context(
    source=source,
    markdown=markdown,
    extracted_fields=extracted_fields,
  )

  lc_messages: list = [SystemMessage(content=system)]
  for msg in messages:
    role = msg.get("role", "user")
    content = msg.get("content", "")
    if role == "assistant":
      lc_messages.append(AIMessage(content=content))
    else:
      lc_messages.append(HumanMessage(content=content))

  response = llm.invoke(lc_messages)
  return response.content if isinstance(response.content, str) else str(response.content)
