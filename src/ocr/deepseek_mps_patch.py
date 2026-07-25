"""Patch Hugging Face DeepSeek-OCR remote code for Apple Silicon MPS / CPU.

Upstream ``modeling_deepseekocr.py`` hardcodes ``.cuda()`` and
``torch.autocast("cuda", ...)``. That ignores ``DEEPSEEK_OCR_DEVICE=mps``
even when the weights were moved to MPS, and causes parse 500s on Mac.

Based on https://huggingface.co/deepseek-ai/DeepSeek-OCR/discussions/20
(with float32 on MPS to match DeepSeekOCR-Cli).
"""

from __future__ import annotations

import logging
import os
import re
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

_MARKER = "# CAPCO_MPS_PATCH_APPLIED"


def _hf_modules_roots() -> list[Path]:
  roots: list[Path] = []
  hf_home = os.environ.get("HF_HOME")
  if hf_home:
    roots.append(Path(hf_home) / "modules" / "transformers_modules")
  # transformers default cache locations
  home = Path.home()
  roots.append(home / ".cache" / "huggingface" / "modules" / "transformers_modules")
  # Common custom HF_HOME layouts
  roots.append(Path("/Users/alanyoung/Orico/HFMODELS/modules/transformers_modules"))
  seen: set[Path] = set()
  unique: list[Path] = []
  for root in roots:
    resolved = root.resolve() if root.exists() else root
    if resolved in seen:
      continue
    seen.add(resolved)
    unique.append(root)
  return unique


def find_modeling_files() -> list[Path]:
  files: list[Path] = []
  for root in _hf_modules_roots():
    if not root.exists():
      continue
    for path in root.glob("**/DeepSeek-OCR/**/modeling_deepseekocr.py"):
      files.append(path)
    for path in root.glob("**/deepseek-ai/DeepSeek-OCR/**/modeling_deepseekocr.py"):
      files.append(path)
  # de-dupe
  out: list[Path] = []
  seen: set[Path] = set()
  for path in files:
    key = path.resolve()
    if key in seen:
      continue
    seen.add(key)
    out.append(path)
  return out


def _already_patched(text: str) -> bool:
  return _MARKER in text or (
    "nullcontext" in text
    and "self.device.type == \"mps\"" in text
    and ".cuda()" not in text
  )


def _patch_source(text: str) -> str:
  if _already_patched(text):
    return text

  if "from contextlib import nullcontext" not in text:
    text = text.replace(
      "from transformers.cache_utils import Cache\n",
      "from transformers.cache_utils import Cache\n"
      "from contextlib import nullcontext\n",
      1,
    )

  old_scatter = (
    "                    inputs_embeds[idx].masked_scatter_("
    "images_seq_mask[idx].unsqueeze(-1).cuda(), images_in_this_batch)"
  )
  new_scatter = '''                    # CAPCO_MPS_PATCH_APPLIED — device-aware image token injection
                    if self.device.type == "cuda":
                        inputs_embeds[idx].masked_scatter_(
                            images_seq_mask[idx].unsqueeze(-1).cuda(), images_in_this_batch
                        )
                    else:
                        # MPS/CPU: row-wise assignment (masked_scatter_ is unreliable on MPS)
                        mask = images_seq_mask[idx].to(self.device)
                        feats = images_in_this_batch.to(
                            dtype=inputs_embeds.dtype, device=self.device
                        )
                        if mask.sum().item() != feats.shape[0]:
                            raise RuntimeError(
                                f"image token count mismatch: mask={mask.sum().item()} "
                                f"vs feats={feats.shape[0]}"
                            )
                        feats = torch.nan_to_num(feats)
                        inputs_embeds[idx][mask] = feats'''
  if old_scatter not in text:
    raise RuntimeError(
      "DeepSeek-OCR modeling_deepseekocr.py: expected masked_scatter_ .cuda() block not found"
    )
  text = text.replace(old_scatter, new_scatter, 1)

  # Image dtype: float32 on MPS/CPU (matches model.float()), bfloat16 on CUDA
  text = re.sub(
    r"([ \t]*)images_list\.append\(image_transform\(global_view\)\.to\(torch\.bfloat16\)\)",
    r'\1image_dtype = torch.float32 if self.device.type != "cuda" else torch.bfloat16\n'
    r"\1images_list.append(image_transform(global_view).to(image_dtype))",
    text,
  )
  text = re.sub(
    r"([ \t]*)images_crop_list\.append\(image_transform\(images_crop_raw\[i\]\)\.to\(torch\.bfloat16\)\)",
    r"\1images_crop_list.append(image_transform(images_crop_raw[i]).to(image_dtype))",
    text,
  )

  # Replace both generate() blocks that use cuda autocast + .cuda() tensors
  old_autocast_block = '''            with torch.autocast("cuda", dtype=torch.bfloat16):
                with torch.no_grad():
                    output_ids = self.generate(
                        input_ids.unsqueeze(0).cuda(),
                        images=[(images_crop.cuda(), images_ori.cuda())],
                        images_seq_mask = images_seq_mask.unsqueeze(0).cuda(),'''
  new_autocast_block = '''            # CAPCO_MPS_PATCH_APPLIED — no CUDA autocast on MPS/CPU
            autocast_ctx = (
                torch.autocast("cuda", dtype=torch.bfloat16)
                if self.device.type == "cuda"
                else nullcontext()
            )
            with autocast_ctx:
                with torch.no_grad():
                    output_ids = self.generate(
                        input_ids.unsqueeze(0).to(self.device),
                        images=[(images_crop.to(self.device), images_ori.to(self.device))],
                        images_seq_mask = images_seq_mask.unsqueeze(0).to(self.device),'''
  count = text.count(old_autocast_block)
  if count < 1:
    raise RuntimeError(
      "DeepSeek-OCR modeling_deepseekocr.py: expected cuda autocast generate() blocks not found"
    )
  text = text.replace(old_autocast_block, new_autocast_block)

  text = text.replace(
    "input_ids.unsqueeze(0).cuda().shape[1]:",
    "input_ids.unsqueeze(0).to(self.device).shape[1]:",
  )

  if ".cuda()" in text:
    # Safety: any remaining tensor .cuda() in this file → self.device
    text = text.replace(".cuda()", ".to(self.device)")

  if _MARKER not in text:
    text = f"{_MARKER}\n{text}"
  return text


def _purge_imported_modules() -> None:
  doomed = [
    name
    for name in list(sys.modules)
    if "transformers_modules" in name
    and ("DeepSeek" in name or "deepseek" in name.lower())
  ]
  for name in doomed:
    del sys.modules[name]


def apply_deepseek_ocr_device_patch() -> list[Path]:
  """
  Patch on-disk remote modeling code so infer() uses ``self.device`` (MPS/CPU)
  instead of hardcoded CUDA. Safe to call multiple times.
  """
  patched: list[Path] = []
  files = find_modeling_files()
  if not files:
    logger.info("DeepSeek-OCR remote modeling not cached yet; will patch after download")
    return patched

  for path in files:
    original = path.read_text(encoding="utf-8")
    if _already_patched(original) and ".cuda()" not in original:
      logger.info("DeepSeek-OCR MPS patch already present: %s", path)
      continue
    try:
      updated = _patch_source(original)
    except RuntimeError as exc:
      logger.warning("Could not patch %s: %s", path, exc)
      continue
    if updated == original:
      continue
    try:
      path.write_text(updated, encoding="utf-8")
    except OSError as exc:
      logger.warning("Cannot write MPS patch to %s (%s); relying on cuda→device redirect", path, exc)
      print(
        f"[capco] WARNING: could not write MPS patch to {path}: {exc}. "
        "Will redirect .cuda() at runtime.",
        flush=True,
      )
      continue
    # Drop stale .pyc next to the file
    for pyc in path.parent.glob("__pycache__/modeling_deepseekocr*.pyc"):
      try:
        pyc.unlink()
      except OSError:
        pass
    patched.append(path)
    logger.info("Patched DeepSeek-OCR remote code for MPS/CPU: %s", path)
    print(f"[capco] Patched DeepSeek-OCR remote code for MPS/CPU: {path}", flush=True)

  if patched:
    _purge_imported_modules()
  return patched


def install_cuda_redirect(device: str) -> None:
  """Last-resort: redirect Tensor/Module .cuda() to the configured device."""
  if device == "cuda":
    return
  target = str(device)

  def _tensor_cuda(self, *args, **kwargs):  # noqa: ANN001
    return self.to(target)

  def _module_cuda(self, *args, **kwargs):  # noqa: ANN001
    return self.to(target)

  import torch
  from torch import nn

  torch.Tensor.cuda = _tensor_cuda  # type: ignore[method-assign]
  nn.Module.cuda = _module_cuda  # type: ignore[method-assign]
  print(
    f"[capco] Redirected torch.*.cuda() → {target} (upstream DeepSeek-OCR hardcodes CUDA)",
    flush=True,
  )
