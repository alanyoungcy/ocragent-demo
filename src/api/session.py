"""In-memory document session store for the demo API."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class DocumentSession:
  id: str
  filename: str
  path: str
  status: str = "ready"  # ready | parsing | extracting | error
  markdown: str = ""
  parse_metadata: dict[str, Any] = field(default_factory=dict)
  regions: list[dict[str, Any]] = field(default_factory=list)
  extracted_fields: dict[str, Any] = field(default_factory=dict)
  validation_notes: str = ""
  output_path: str = ""
  error: str = ""
  chat_history: list[dict[str, str]] = field(default_factory=list)
  updated_at: float = field(default_factory=time.time)


class SessionStore:
  def __init__(self) -> None:
    self._lock = threading.Lock()
    self._sessions: dict[str, DocumentSession] = {}

  def upsert(self, session: DocumentSession) -> DocumentSession:
    with self._lock:
      session.updated_at = time.time()
      self._sessions[session.id] = session
      return session

  def get(self, doc_id: str) -> DocumentSession | None:
    with self._lock:
      return self._sessions.get(doc_id)

  def list(self) -> list[DocumentSession]:
    with self._lock:
      return sorted(self._sessions.values(), key=lambda s: s.filename.lower())

  def ensure(self, doc_id: str, filename: str, path: str) -> DocumentSession:
    with self._lock:
      existing = self._sessions.get(doc_id)
      if existing:
        return existing
      session = DocumentSession(id=doc_id, filename=filename, path=path)
      self._sessions[doc_id] = session
      return session


store = SessionStore()
