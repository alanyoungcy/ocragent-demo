"""Background parse / extract jobs with per-doc locking."""

from __future__ import annotations

import logging
import threading
import traceback
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from src.agents.pipeline import run_extract_from_markdown, run_parse
from src.api.persist import write_parse_sidecars
from src.api.session import DocumentSession, store
from src.config import Settings, get_settings

logger = logging.getLogger("capco.jobs")

_DOC_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="capco-doc")
_JOB_LOCK = threading.Lock()
_ACTIVE: dict[str, str] = {}  # doc_id -> parsing | extracting
_FUTURES: dict[str, Future[Any]] = {}


def is_busy(doc_id: str) -> bool:
  with _JOB_LOCK:
    return doc_id in _ACTIVE


def active_job(doc_id: str) -> str | None:
  with _JOB_LOCK:
    return _ACTIVE.get(doc_id)


def _claim(doc_id: str, kind: str) -> None:
  with _JOB_LOCK:
    if doc_id in _ACTIVE:
      raise RuntimeError(f"Document is already {_ACTIVE[doc_id]}")
    _ACTIVE[doc_id] = kind


def _release(doc_id: str) -> None:
  with _JOB_LOCK:
    _ACTIVE.pop(doc_id, None)
    _FUTURES.pop(doc_id, None)


def _persist_session_parse(session: DocumentSession, settings: Settings) -> None:
  path = Path(session.path)
  write_parse_sidecars(
    settings.output_dir,
    path.stem,
    markdown=session.markdown,
    grounded_markdown=str((session.parse_metadata or {}).get("_grounded") or ""),
    regions=session.regions,
    parse_metadata={
      k: v
      for k, v in (session.parse_metadata or {}).items()
      if not str(k).startswith("_")
    },
  )


def _parse_worker(
  doc_id: str,
  settings: Settings,
  *,
  extract_after: bool = False,
  schema: dict[str, Any] | None = None,
) -> None:
  session = store.get(doc_id)
  if not session:
    _release(doc_id)
    return
  path = Path(session.path)
  provider = settings.document_provider
  page_markdowns: list[str] = []
  grounded_pages: list[str] = []
  all_regions: list[dict[str, Any]] = []

  def on_page(page_info: dict[str, Any]) -> None:
    nonlocal session
    session = store.get(doc_id) or session
    page = int(page_info.get("page") or len(page_markdowns) + 1)
    clean = page_info.get("markdown") or ""
    grounded = page_info.get("grounded_markdown") or clean
    regions = page_info.get("regions") or []
    page_count = int(page_info.get("page_count") or page)

    page_markdowns.append(f"<!-- page {page} -->\n{clean}".rstrip())
    grounded_pages.append(f"<!-- page {page} -->\n{grounded}".rstrip())
    all_regions[:] = [r for r in all_regions if int(r.get("page") or 0) != page]
    all_regions.extend(regions)

    session.markdown = "\n\n".join(page_markdowns).strip()
    session.regions = list(all_regions)
    session.status = "parsing"
    session.error = ""
    session.parse_metadata = {
      **(session.parse_metadata or {}),
      "provider": provider,
      "pages_done": page,
      "page_count": page_count,
      "region_count": len(all_regions),
      "_grounded": "\n\n".join(grounded_pages).strip(),
    }
    store.upsert(session)
    _persist_session_parse(session, settings)
    print(
      f"[capco] progress {path.name}: page {page}/{page_count}, "
      f"{len(regions)} new regions, {len(all_regions)} total",
      flush=True,
    )

  try:
    result = run_parse(path, settings, on_page=on_page)
    session = store.get(doc_id) or session
    if result.get("error"):
      session.status = "error"
      session.error = result["error"]
      store.upsert(session)
      return

    if not page_markdowns and result.get("markdown"):
      session.markdown = result.get("markdown") or ""
      session.regions = result.get("regions") or []
      grounded = result.get("grounded_markdown") or ""
      session.parse_metadata = {
        **(result.get("parse_metadata") or {}),
        "provider": provider,
        "pages_done": (result.get("parse_metadata") or {}).get("page_count") or 1,
        "page_count": (result.get("parse_metadata") or {}).get("page_count") or 1,
        "region_count": len(session.regions),
        "_grounded": grounded,
      }
    else:
      meta = result.get("parse_metadata") or {}
      session.parse_metadata = {
        **(session.parse_metadata or {}),
        **{k: v for k, v in meta.items() if not str(k).startswith("_")},
        "provider": provider,
        "region_count": len(session.regions),
        "pages_done": (session.parse_metadata or {}).get("page_count")
        or meta.get("page_count"),
      }

    session.status = "ready"
    session.error = ""
    store.upsert(session)
    _persist_session_parse(session, settings)
    if session.parse_metadata and "_grounded" in session.parse_metadata:
      grounded = session.parse_metadata.pop("_grounded", "")
      if grounded:
        write_parse_sidecars(
          settings.output_dir,
          path.stem,
          markdown=session.markdown,
          grounded_markdown=grounded,
          regions=session.regions,
          parse_metadata=session.parse_metadata,
        )
      store.upsert(session)
    print(
      f"[capco] parse done {path.name}: {len(session.regions)} regions",
      flush=True,
    )

    if extract_after:
      with _JOB_LOCK:
        _ACTIVE[doc_id] = "extracting"
      _run_extract_body(doc_id, settings, schema)
  except Exception as exc:  # noqa: BLE001
    logger.exception("parse job failed doc_id=%s", doc_id)
    session = store.get(doc_id) or session
    session.status = "error"
    session.error = str(exc)
    store.upsert(session)
    print(f"[capco] parse failed {path.name}: {exc}\n{traceback.format_exc()}", flush=True)
  finally:
    _release(doc_id)


def _run_extract_body(
  doc_id: str,
  settings: Settings,
  schema: dict[str, Any] | None,
) -> None:
  session = store.get(doc_id)
  if not session:
    return
  path = Path(session.path)
  if not (session.markdown or "").strip():
    session.status = "error"
    session.error = "No parse result found after parse step."
    store.upsert(session)
    return

  session.status = "extracting"
  session.error = ""
  store.upsert(session)
  print(f"[capco] extract start {path.name} (reuse parse)", flush=True)

  result = run_extract_from_markdown(
    path,
    markdown=session.markdown,
    settings=settings,
    schema=schema,
    parse_metadata=session.parse_metadata,
  )
  session = store.get(doc_id) or session
  if result.get("error"):
    session.status = "error"
    session.error = result["error"]
    store.upsert(session)
    return

  session.extracted_fields = result.get("extracted_fields") or {}
  session.validation_notes = result.get("validation_notes") or ""
  session.output_path = result.get("output_path") or ""
  session.status = "ready"
  session.error = ""
  store.upsert(session)
  print(f"[capco] extract done {path.name}", flush=True)


def _extract_worker(
  doc_id: str,
  settings: Settings,
  schema: dict[str, Any] | None,
) -> None:
  try:
    _run_extract_body(doc_id, settings, schema)
  except Exception as exc:  # noqa: BLE001
    logger.exception("extract job failed doc_id=%s", doc_id)
    session = store.get(doc_id)
    if session:
      session.status = "error"
      session.error = str(exc)
      store.upsert(session)
  finally:
    _release(doc_id)


def start_parse_job(doc_id: str) -> DocumentSession:
  settings = get_settings()
  session = store.get(doc_id)
  if not session:
    raise RuntimeError("Document session not found")
  _claim(doc_id, "parsing")
  session.status = "parsing"
  session.error = ""
  session.markdown = ""
  session.regions = []
  session.parse_metadata = {
    "provider": settings.document_provider,
    "pages_done": 0,
    "page_count": 0,
    "region_count": 0,
  }
  store.upsert(session)
  write_parse_sidecars(
    settings.output_dir,
    Path(session.path).stem,
    markdown="",
    grounded_markdown="",
    regions=[],
    parse_metadata=session.parse_metadata,
  )
  future = _DOC_EXECUTOR.submit(_parse_worker, doc_id, settings)
  with _JOB_LOCK:
    _FUTURES[doc_id] = future
  return session


def start_extract_job(
  doc_id: str,
  schema: dict[str, Any] | None = None,
) -> DocumentSession:
  """Extract using existing parse; if none, parse first then extract."""
  settings = get_settings()
  session = store.get(doc_id)
  if not session:
    raise RuntimeError("Document session not found")

  has_parse = bool((session.markdown or "").strip())
  if has_parse:
    _claim(doc_id, "extracting")
    session.status = "extracting"
    session.error = ""
    store.upsert(session)
    future = _DOC_EXECUTOR.submit(_extract_worker, doc_id, settings, schema)
    with _JOB_LOCK:
      _FUTURES[doc_id] = future
    print(
      f"[capco] extract job {Path(session.path).name}: reusing parse",
      flush=True,
    )
    return session

  # No parse yet → parse (with live page progress) then extract
  _claim(doc_id, "parsing")
  session.status = "parsing"
  session.error = ""
  session.markdown = ""
  session.regions = []
  session.parse_metadata = {
    "provider": settings.document_provider,
    "pages_done": 0,
    "page_count": 0,
    "region_count": 0,
    "extract_after_parse": True,
  }
  store.upsert(session)
  write_parse_sidecars(
    settings.output_dir,
    Path(session.path).stem,
    markdown="",
    grounded_markdown="",
    regions=[],
    parse_metadata=session.parse_metadata,
  )
  future = _DOC_EXECUTOR.submit(
    _parse_worker,
    doc_id,
    settings,
    extract_after=True,
    schema=schema,
  )
  with _JOB_LOCK:
    _FUTURES[doc_id] = future
  print(
    f"[capco] extract job {Path(session.path).name}: no parse yet → parse then extract",
    flush=True,
  )
  return session


def submit(fn: Callable[..., Any], /, *args, **kwargs) -> Future[Any]:
  """Legacy helper for one-off executor work."""
  return _DOC_EXECUTOR.submit(fn, *args, **kwargs)
