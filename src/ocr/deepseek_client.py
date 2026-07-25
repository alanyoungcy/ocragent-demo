"""DeepSeek-OCR via local Hugging Face Transformers (Apple Silicon MPS).

Loading and inference patterns aligned with:
https://github.com/benedict2310/DeepSeekOCR-Cli (deepseek_ocr_mac.py)
"""

from __future__ import annotations

import gc
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import fitz  # pymupdf
import torch
from transformers import AutoModel, AutoTokenizer

from src.documents import SUPPORTED_EXTENSIONS
from src.ocr.deepseek_mps_patch import (
  apply_deepseek_ocr_device_patch,
  install_cuda_redirect,
)
from src.ocr.deepseek_regions import (
  regions_from_deepseek_markdown,
  strip_deepseek_grounding,
)

# Process-wide singleton so the model is loaded once per worker.
_MODEL_LOCK = threading.Lock()
_MODEL_CACHE: dict[str, tuple[Any, Any, str]] = {}

# Matches DeepSeekOCR-Cli compression presets (base_size > 1024 can break shapes)
DEFAULT_BASE_SIZE = 1024
DEFAULT_IMAGE_SIZE = 640
DEFAULT_PROMPT = "<image>\n<|grounding|>Convert the document to markdown."


def resolve_device(preferred: str = "mps") -> str:
  """Pick inference device; prefer MPS when requested and available."""
  preferred = (preferred or "mps").lower()
  if preferred == "mps":
    if torch.backends.mps.is_available():
      return "mps"
    return "cpu"
  if preferred == "cuda":
    if torch.cuda.is_available():
      return "cuda"
    raise RuntimeError("DEEPSEEK_OCR_DEVICE=cuda but CUDA is not available")
  if preferred == "cpu":
    return "cpu"
  if preferred == "auto":
    if torch.backends.mps.is_available():
      return "mps"
    if torch.cuda.is_available():
      return "cuda"
    return "cpu"
  raise ValueError(f"Unsupported DEEPSEEK_OCR_DEVICE: {preferred}")


def load_deepseek_ocr(model_name: str, device: str) -> tuple[Any, Any, str]:
  """
  Load tokenizer + model once (Mac MPS-safe).

  Pattern from DeepSeekOCR-Cli:
    tok = AutoTokenizer.from_pretrained(..., trust_remote_code=True)
    tok.padding_side = "right"
    model = AutoModel.from_pretrained(..., attn_implementation="eager")
    model = model.float().to(device).eval()  # on MPS
  """
  resolved = resolve_device(device)
  cache_key = f"{model_name}::{resolved}"
  with _MODEL_LOCK:
    cached = _MODEL_CACHE.get(cache_key)
    if cached is not None:
      return cached

    if resolved != "cuda":
      install_cuda_redirect(resolved)

    print(
      f"[capco] Loading DeepSeek-OCR on device={resolved} "
      f"(requested={device}, mps_available={torch.backends.mps.is_available()})",
      flush=True,
    )

    # Patch any already-cached remote code before import.
    apply_deepseek_ocr_device_patch()

    tokenizer = AutoTokenizer.from_pretrained(
      model_name,
      trust_remote_code=True,  # required for DeepSeek-OCR custom code
    )
    # Avoid known MPS generation bugs
    tokenizer.padding_side = "right"

    # First load may download + import CUDA-hardcoded remote code.
    model = AutoModel.from_pretrained(
      model_name,
      trust_remote_code=True,
      use_safetensors=True,
      # Flash Attention is CUDA-only; eager is required on MPS
      attn_implementation="eager",
    )

    # After first download, patch disk and reload so infer() uses self.device.
    patched = apply_deepseek_ocr_device_patch()
    if patched:
      print(
        "[capco] Reloading DeepSeek-OCR so MPS/CPU patch is active in infer()",
        flush=True,
      )
      del model
      gc.collect()
      model = AutoModel.from_pretrained(
        model_name,
        trust_remote_code=True,
        use_safetensors=True,
        attn_implementation="eager",
      )

    # bfloat16 causes dtype mismatches on MPS — use float32
    if resolved in ("mps", "cpu"):
      model = model.float()
    model = model.to(resolved).eval()

    param_device = next(model.parameters()).device
    if resolved == "mps" and param_device.type != "mps":
      raise RuntimeError(
        f"Requested MPS but model landed on {param_device}. "
        "Check PyTorch MPS build / DEEPSEEK_OCR_DEVICE."
      )
    print(
      f"[capco] DeepSeek-OCR ready on {param_device} dtype={next(model.parameters()).dtype}",
      flush=True,
    )

    _MODEL_CACHE[cache_key] = (tokenizer, model, resolved)
    return tokenizer, model, resolved


def _extract_text_from_infer_result(result: Any, output_dir: Path) -> str:
  """DeepSeek ``infer()`` often returns None when ``save_results=True``; text is in ``result.mmd``."""

  def _read_saved() -> str | None:
    candidates = [
      output_dir / "result.mmd",
      *sorted(output_dir.glob("*.mmd")),
      *sorted(output_dir.glob("*.md")),
      *sorted(output_dir.glob("*.txt")),
    ]
    seen: set[Path] = set()
    for candidate in candidates:
      key = candidate.resolve()
      if key in seen or not candidate.is_file():
        continue
      seen.add(key)
      text = candidate.read_text(encoding="utf-8").strip()
      if text:
        return text
    return None

  if result is None:
    saved = _read_saved()
    if saved is not None:
      return saved
    raise RuntimeError(
      "Model inference returned None and no result.mmd was written — "
      "likely a shape mismatch or MPS error"
    )
  if isinstance(result, dict):
    text = result.get("text")
    if text is None:
      saved = _read_saved()
      if saved is not None:
        return saved
      raise RuntimeError(f"infer() returned dict without 'text': keys={list(result)}")
    return str(text)
  if isinstance(result, str):
    return result
  return str(result)


class DeepseekOcrClient:
  """Render document pages and OCR them with a local DeepSeek-OCR model on MPS."""

  def __init__(
    self,
    *,
    model: str,
    prompt: str = DEFAULT_PROMPT,
    device: str = "mps",
    dpi: int = 288,
    max_pages: int = 30,
    base_size: int = DEFAULT_BASE_SIZE,
    image_size: int = DEFAULT_IMAGE_SIZE,
    crop_mode: bool = True,
    test_compress: bool = False,
  ) -> None:
    self.model_name = model
    self.prompt = prompt or DEFAULT_PROMPT
    self.device_preference = device
    self.dpi = dpi
    self.max_pages = max_pages
    self.base_size = base_size
    self.image_size = image_size
    self.crop_mode = crop_mode
    self.test_compress = test_compress
    self._tokenizer: Any | None = None
    self._model: Any | None = None
    self._device: str | None = None

  def _ensure_loaded(self) -> tuple[Any, Any, str]:
    if self._tokenizer is None or self._model is None or self._device is None:
      self._tokenizer, self._model, self._device = load_deepseek_ocr(
        self.model_name, self.device_preference
      )
    return self._tokenizer, self._model, self._device

  def parse_document(
    self,
    document_path: Path,
    on_page: Any | None = None,
  ) -> dict[str, Any]:
    suffix = document_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
      raise ValueError(f"Unsupported file type: {suffix}")

    tokenizer, model, device = self._ensure_loaded()
    page_images = self._render_pages(document_path)
    page_count = len(page_images)
    page_markdowns: list[str] = []
    grounded_pages: list[str] = []
    page_timings: list[float] = []
    all_regions: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="deepseek-ocr-") as tmp:
      tmp_dir = Path(tmp)
      for index, image_bytes in enumerate(page_images, start=1):
        image_path = tmp_dir / f"page-{index:04d}.png"
        image_path.write_bytes(image_bytes)
        out_dir = tmp_dir / f"out-{index:04d}"
        out_dir.mkdir(parents=True, exist_ok=True)

        started = time.perf_counter()
        text = self._ocr_page(
          tokenizer=tokenizer,
          model=model,
          image_path=image_path,
          output_dir=out_dir,
        )
        elapsed = time.perf_counter() - started
        page_timings.append(round(elapsed, 3))
        page_regions = regions_from_deepseek_markdown(text or "", page=index)
        all_regions.extend(page_regions)
        clean = strip_deepseek_grounding(text or "")
        page_markdowns.append(f"<!-- page {index} -->\n{clean}")
        grounded_pages.append(f"<!-- page {index} -->\n{(text or '').strip()}")
        print(
          f"[capco] page {index}/{page_count}: {len(page_regions)} regions, "
          f"{elapsed:.1f}s, grounded_tags={'yes' if '<|det|>' in (text or '') else 'no'}",
          flush=True,
        )
        if on_page is not None:
          on_page(
            {
              "page": index,
              "page_count": page_count,
              "markdown": clean,
              "grounded_markdown": (text or "").strip(),
              "regions": page_regions,
              "elapsed_sec": round(elapsed, 3),
            }
          )

        # Free MPS memory between pages (CLI does this at end of run)
        if device == "mps" and hasattr(torch, "mps"):
          try:
            torch.mps.empty_cache()
          except Exception:  # noqa: BLE001
            pass
        gc.collect()

    markdown = "\n\n".join(page_markdowns).strip()
    grounded = "\n\n".join(grounded_pages).strip()
    return {
      "markdown": markdown,
      "grounded_markdown": grounded,
      "metadata": {
        "provider": "deepseek",
        "model": self.model_name,
        "device": device,
        "dtype": "float32",
        "page_count": page_count,
        "pages_done": page_count,
        "dpi": self.dpi,
        "base_size": self.base_size,
        "image_size": self.image_size,
        "crop_mode": self.crop_mode,
        "page_timings_sec": page_timings,
        "region_count": len(all_regions),
        "loader": "DeepSeekOCR-Cli-aligned",
      },
      "regions": all_regions,
    }

  def _ocr_page(
    self,
    *,
    tokenizer: Any,
    model: Any,
    image_path: Path,
    output_dir: Path,
  ) -> str:
    """Run model.infer and return grounded markdown (with ``<|det|>`` tags).

    ``save_results=True`` strips grounding tags before writing ``result.mmd``,
    which destroys region boxes. Use ``eval_mode=True`` so infer() returns the
    raw grounded string instead.
    """
    try:
      result = model.infer(
        tokenizer,
        prompt=self.prompt,
        image_file=str(image_path),
        output_path=str(output_dir),
        base_size=self.base_size,
        image_size=self.image_size,
        crop_mode=self.crop_mode,
        save_results=False,
        test_compress=self.test_compress,
        eval_mode=True,
      )
    except Exception as exc:  # noqa: BLE001
      try:
        return _extract_text_from_infer_result(None, output_dir)
      except RuntimeError:
        raise RuntimeError(
          f"DeepSeek-OCR infer failed on {image_path.name}: {exc}"
        ) from exc

    text = _extract_text_from_infer_result(result, output_dir)
    # Persist grounded + clean sidecars for debugging / backfill
    try:
      (output_dir / "result_grounded.mmd").write_text(text, encoding="utf-8")
      (output_dir / "result.mmd").write_text(
        strip_deepseek_grounding(text), encoding="utf-8"
      )
    except OSError:
      pass
    return text

  def _render_pages(self, document_path: Path) -> list[bytes]:
    suffix = document_path.suffix.lower()
    if suffix == ".pdf":
      return self._render_pdf(document_path)
    return [document_path.read_bytes()]

  def _render_pdf(self, document_path: Path) -> list[bytes]:
    """Render PDF pages with PyMuPDF (same approach as DeepSeekOCR-Cli)."""
    images: list[bytes] = []
    zoom = self.dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    with fitz.open(document_path) as doc:
      page_count = min(len(doc), self.max_pages)
      for page_index in range(page_count):
        page = doc.load_page(page_index)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        images.append(pix.tobytes("png"))
    return images
