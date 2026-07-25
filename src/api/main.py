"""FastAPI application for Capco Agentic Document Processing."""

from __future__ import annotations

import json
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from src.agents.reactive import chat_about_document
from src.api.jobs import active_job, is_busy, start_extract_job, start_parse_job
from src.api.persist import load_extraction_sidecar, load_parse_sidecars
from src.api.session import DocumentSession, store
from src.config import PROJECT_ROOT, get_settings
from src.documents import SUPPORTED_EXTENSIONS, list_supported_documents
from src.ocr.deepseek_regions import regions_from_multipage_markdown

SCHEMAS_DIR = PROJECT_ROOT / "schemas"
logger = logging.getLogger("capco.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
  settings = get_settings()
  settings.ensure_dirs()
  logger.info(
    "Capco Agentic Document Processing starting — provider=%s ocr_model=%s agent_model=%s",
    settings.document_provider,
    (
      settings.deepseek_ocr_model
      if settings.document_provider == "deepseek"
      else "landingai-ade"
    ),
    settings.effective_agent_model,
  )
  print(
    f"[capco] DOCUMENT_PROVIDER={settings.document_provider} "
    f"ocr={'deepseek:' + settings.deepseek_ocr_model if settings.document_provider == 'deepseek' else 'landingai-ade'}",
    flush=True,
  )
  yield


app = FastAPI(
  title="Capco Agentic Document Processing",
  version="0.1.0",
  description="OCR parse, schema extract, and document chat API",
  lifespan=lifespan,
)

app.add_middleware(
  CORSMiddleware,
  allow_origins=[
    "http://localhost:3000",
    "http://127.0.0.1:3000",
  ],
  allow_credentials=True,
  allow_methods=["*"],
  allow_headers=["*"],
)


def _doc_id_from_filename(filename: str) -> str:
  stem = Path(filename).stem
  safe = re.sub(r"[^a-zA-Z0-9_-]+", "-", stem).strip("-").lower()
  return safe or "document"


def _active_provider() -> str:
  return get_settings().document_provider


def _maybe_backfill_deepseek_regions(session: DocumentSession) -> None:
  """If DeepSeek grounded markdown exists but regions are empty, derive boxes."""
  if session.regions or session.status in ("parsing", "extracting"):
    return
  settings = get_settings()
  path = Path(session.path)
  loaded = load_parse_sidecars(settings.output_dir, path.stem)
  md = loaded.get("grounded_markdown") or session.markdown or ""
  if "<|det|>" not in md and "<|ref|>" not in md:
    return
  derived = regions_from_multipage_markdown(md)
  if derived:
    session.regions = derived
    session.parse_metadata = {
      **(session.parse_metadata or {}),
      "provider": (session.parse_metadata or {}).get("provider") or "deepseek",
      "region_count": len(derived),
    }
    store.upsert(session)


def _hydrate_session_from_disk(session: DocumentSession) -> DocumentSession:
  """Reload parse/extract sidecars after API restart (in-memory store is empty)."""
  # Don't clobber an in-flight job's live progress
  if session.status in ("parsing", "extracting") or is_busy(session.id):
    job = active_job(session.id)
    if job:
      session.status = job
    store.upsert(session)
    return session

  settings = get_settings()
  path = Path(session.path)
  stem = path.stem
  loaded = load_parse_sidecars(settings.output_dir, stem)

  if not session.markdown and loaded.get("markdown"):
    session.markdown = loaded["markdown"]
  if not session.regions and loaded.get("regions"):
    session.regions = loaded["regions"]
  if loaded.get("parse_metadata"):
    session.parse_metadata = {
      **loaded["parse_metadata"],
      **(session.parse_metadata or {}),
      "provider": (session.parse_metadata or {}).get("provider")
      or loaded["parse_metadata"].get("provider")
      or _active_provider(),
      "hydrated_from": f"{stem}_parse.md",
    }
  elif session.markdown and not (session.parse_metadata or {}).get("provider"):
    session.parse_metadata = {
      **(session.parse_metadata or {}),
      "provider": _active_provider(),
      "hydrated_from": f"{stem}_parse.md",
    }

  if not session.extracted_fields:
    payload = load_extraction_sidecar(settings.output_dir, stem)
    if payload:
      session.extracted_fields = payload.get("extracted_fields") or payload
      session.validation_notes = str(payload.get("validation_notes") or "")
      session.output_path = str(settings.output_dir / f"{stem}_extraction.json")

  _maybe_backfill_deepseek_regions(session)
  store.upsert(session)
  return session


def _session_payload(session: DocumentSession) -> dict[str, Any]:
  _hydrate_session_from_disk(session)
  meta = session.parse_metadata or {}
  return {
    "id": session.id,
    "filename": session.filename,
    "status": session.status,
    "has_markdown": bool(session.markdown),
    "has_extraction": bool(session.extracted_fields),
    "region_count": len(session.regions),
    "pages_done": meta.get("pages_done"),
    "page_count": meta.get("page_count"),
    "provider": _active_provider(),
    "parse_provider": meta.get("provider"),
    "error": session.error,
    "updated_at": session.updated_at,
    "busy": is_busy(session.id) or session.status in ("parsing", "extracting"),
  }


def _document_detail(session: DocumentSession) -> dict[str, Any]:
  return {
    **_session_payload(session),
    "markdown": session.markdown,
    "parse_metadata": {
      k: v for k, v in (session.parse_metadata or {}).items() if not str(k).startswith("_")
    },
    "regions": session.regions,
    "extracted_fields": session.extracted_fields,
    "validation_notes": session.validation_notes,
    "output_path": session.output_path,
    "chat_history": session.chat_history,
  }


class ExtractRequest(BaseModel):
  schema_: dict[str, Any] | None = Field(default=None, alias="schema")

  model_config = {"populate_by_name": True}


class ChatMessage(BaseModel):
  role: str
  content: str


class ChatRequest(BaseModel):
  message: str
  history: list[ChatMessage] = Field(default_factory=list)


@app.get("/api/health")
def health() -> dict[str, str]:
  return {"status": "ok", "service": "capco-agentic-document-processing"}


@app.get("/api/config")
def get_config() -> dict[str, Any]:
  """Public runtime config (no secrets) for UI badges."""
  settings = get_settings()
  provider = settings.document_provider
  payload: dict[str, Any] = {
    "provider": provider,
    "agent_model": settings.effective_agent_model,
  }
  if provider == "deepseek":
    payload["ocr_model"] = settings.deepseek_ocr_model
    payload["ocr_device"] = settings.deepseek_ocr_device
  else:
    payload["ocr_model"] = "landingai-ade"
  return payload


@app.get("/api/documents")
def list_documents() -> dict[str, Any]:
  settings = get_settings()
  settings.ensure_dirs()
  docs = list_supported_documents(settings.raw_dir)
  items = []
  for path in docs:
    doc_id = _doc_id_from_filename(path.name)
    session = store.ensure(doc_id, path.name, str(path))
    session.filename = path.name
    session.path = str(path)
    store.upsert(session)
    items.append(_session_payload(session))
  return {"documents": items, "provider": settings.document_provider}


@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...)) -> dict[str, Any]:
  settings = get_settings()
  settings.ensure_dirs()

  if not file.filename:
    raise HTTPException(status_code=400, detail="Missing filename")

  suffix = Path(file.filename).suffix.lower()
  if suffix not in SUPPORTED_EXTENSIONS:
    raise HTTPException(
      status_code=400,
      detail=f"Unsupported file type: {suffix}. Allowed: {sorted(SUPPORTED_EXTENSIONS)}",
    )

  dest = settings.raw_dir / Path(file.filename).name
  content = await file.read()
  dest.write_bytes(content)

  doc_id = _doc_id_from_filename(dest.name)
  session = DocumentSession(
    id=doc_id,
    filename=dest.name,
    path=str(dest),
    status="ready",
  )
  store.upsert(session)
  return _session_payload(session)


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: str) -> dict[str, Any]:
  session = _require_session(doc_id)
  return _document_detail(session)


@app.get("/api/documents/{doc_id}/file")
def get_document_file(doc_id: str) -> FileResponse:
  session = _require_session(doc_id)
  path = Path(session.path)
  if not path.exists():
    raise HTTPException(status_code=404, detail="File missing on disk")
  media = "application/pdf" if path.suffix.lower() == ".pdf" else "application/octet-stream"
  return FileResponse(
    path,
    media_type=media,
    filename=session.filename,
    content_disposition_type="inline",
  )


@app.post("/api/documents/{doc_id}/parse")
async def parse_document(doc_id: str) -> dict[str, Any]:
  """Start parse in a background worker thread; poll GET for page-by-page progress."""
  session = _require_session(doc_id)
  path = Path(session.path)
  if not path.exists():
    raise HTTPException(status_code=404, detail="File missing on disk")

  if is_busy(doc_id) or session.status in ("parsing", "extracting"):
    raise HTTPException(
      status_code=409,
      detail=f"Document is already {active_job(doc_id) or session.status}",
    )

  provider = get_settings().document_provider
  logger.info("parse start doc_id=%s backend=%s path=%s", doc_id, provider, path.name)
  print(f"[capco] Using backend={provider} for parse {path.name} (async job)", flush=True)

  try:
    session = start_parse_job(doc_id)
  except RuntimeError as exc:
    raise HTTPException(status_code=409, detail=str(exc)) from exc

  return _document_detail(session)


@app.post("/api/documents/{doc_id}/extract")
async def extract_document(doc_id: str, body: ExtractRequest = ExtractRequest()) -> dict[str, Any]:
  """Start extract in background. Reuses parse if present; otherwise parse then extract."""
  session = _require_session(doc_id)
  path = Path(session.path)
  if not path.exists():
    raise HTTPException(status_code=404, detail="File missing on disk")

  if is_busy(doc_id) or session.status in ("parsing", "extracting"):
    raise HTTPException(
      status_code=409,
      detail=f"Document is already {active_job(doc_id) or session.status}",
    )

  provider = get_settings().document_provider
  has_parse = bool((session.markdown or "").strip())
  logger.info(
    "extract start doc_id=%s backend=%s mode=%s",
    doc_id,
    provider,
    "reuse-parse" if has_parse else "parse-then-extract",
  )
  print(
    f"[capco] Using backend={provider} for extract {path.name} "
    f"({'reusing parse' if has_parse else 'no parse → parse then extract'})",
    flush=True,
  )

  schema = body.schema_ if body.schema_ else None
  try:
    session = start_extract_job(doc_id, schema=schema)
  except RuntimeError as exc:
    raise HTTPException(status_code=400, detail=str(exc)) from exc

  return _document_detail(session)


@app.get("/api/schemas")
def list_schemas() -> dict[str, Any]:
  if not SCHEMAS_DIR.exists():
    return {"schemas": []}
  items = []
  for path in sorted(SCHEMAS_DIR.glob("*.json")):
    try:
      data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
      continue
    items.append({"id": path.stem, "filename": path.name, "schema": data})
  return {"schemas": items}


@app.get("/api/schemas/{schema_id}")
def get_schema(schema_id: str) -> dict[str, Any]:
  path = SCHEMAS_DIR / f"{schema_id}.json"
  if not path.exists():
    path = SCHEMAS_DIR / schema_id
  if not path.exists():
    raise HTTPException(status_code=404, detail="Schema not found")
  data = json.loads(path.read_text(encoding="utf-8"))
  return {"id": path.stem, "filename": path.name, "schema": data}


@app.post("/api/documents/{doc_id}/chat")
def chat_document(doc_id: str, body: ChatRequest) -> dict[str, Any]:
  settings = get_settings()
  session = _require_session(doc_id)

  if not session.markdown and not session.extracted_fields:
    raise HTTPException(
      status_code=400,
      detail="Parse or extract the document before chatting.",
    )

  history = [{"role": m.role, "content": m.content} for m in body.history]
  history.append({"role": "user", "content": body.message})

  try:
    answer = chat_about_document(
      settings,
      source=session.filename,
      markdown=session.markdown,
      extracted_fields=session.extracted_fields or None,
      messages=history,
    )
  except Exception as exc:  # noqa: BLE001
    raise HTTPException(status_code=500, detail=str(exc)) from exc

  session.chat_history = history + [{"role": "assistant", "content": answer}]
  store.upsert(session)
  return {
    "answer": answer,
    "history": session.chat_history,
  }


def _require_session(doc_id: str) -> DocumentSession:
  settings = get_settings()
  settings.ensure_dirs()

  session = store.get(doc_id)
  if session and Path(session.path).exists():
    return _hydrate_session_from_disk(session)

  for path in list_supported_documents(settings.raw_dir):
    if _doc_id_from_filename(path.name) == doc_id:
      session = store.ensure(doc_id, path.name, str(path))
      return _hydrate_session_from_disk(session)

  raise HTTPException(status_code=404, detail=f"Document not found: {doc_id}")
