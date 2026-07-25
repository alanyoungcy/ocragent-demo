"""Dedicated thread pool for long-running parse / extract work."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, TypeVar

T = TypeVar("T")

# Keep OCR/LLM jobs off the default FastAPI sync pool and off the event loop.
_DOC_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="capco-doc")


async def run_in_doc_thread(fn: Callable[..., T], /, *args, **kwargs) -> T:
  """Run ``fn`` in the Capco document worker thread pool."""
  loop = asyncio.get_running_loop()

  def _call() -> T:
    return fn(*args, **kwargs)

  return await loop.run_in_executor(_DOC_EXECUTOR, _call)
