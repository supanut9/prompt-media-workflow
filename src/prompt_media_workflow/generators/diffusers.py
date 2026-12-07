from __future__ import annotations

import logging
from pathlib import Path
from typing import Sequence

try:  # pragma: no cover - optional dependency
    from diffusers import AutoPipelineForText2Image
except Exception:  # pragma: no cover - optional dependency
    AutoPipelineForText2Image = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import torch
except Exception:  # pragma: no cover - optional dependency
    torch = None  # type: ignore


LOGGER = logging.getLogger(__name__)


class DiffusersGenerator:
    def __init__(
        self,
        *,
        model_id: str,
        device: str | None = None,
        torch_dtype: str | None = "float16",
        guidance_scale: float = 7.5,
        num_inference_steps: int = 30,
        max_batch_size: int = 1,
    ) -> None:
        self.model_id = model_id
        self.device = device
        self.torch_dtype = torch_dtype
        self.guidance_scale = guidance_scale
        self.num_inference_steps = num_inference_steps
        self.max_batch_size = max(1, max_batch_size)
        self._pipeline: AutoPipelineForText2Image | None = None

    @property
    def enabled(self) -> bool:
        return AutoPipelineForText2Image is not None and torch is not None

    def generate(
        self,
        *,
        prompt: str,
        negative_prompt: str | None,
        candidate_count: int,
        width: int,
        height: int,
        output_paths: Sequence[Path],
    ) -> list[Path]:
        if not self.enabled:
            raise RuntimeError("Diffusers is not installed; cannot generate locally")

        self._ensure_pipeline()
        if self._pipeline is None:
            raise RuntimeError("Diffusers pipeline failed to initialize")

        saved_paths: list[Path] = []
        remaining = candidate_count
        next_index = 0
        while remaining > 0:
            batch_size = min(self.max_batch_size, remaining)
            try:  # pragma: no cover - external dependency
                result = self._pipeline(
                    prompt=prompt,
                    negative_prompt=negative_prompt or None,
                    num_images_per_prompt=batch_size,
                    width=width,
                    height=height,
                    guidance_scale=self.guidance_scale,
                    num_inference_steps=self.num_inference_steps,
                )
            except Exception as exc:  # pragma: no cover - external dependency
                raise RuntimeError(f"Diffusers generation failed: {exc}") from exc

            images = result.images
            if not images:
                raise RuntimeError("Diffusers returned no images")

            for image in images:
                if next_index >= len(output_paths):
                    break
                path = output_paths[next_index]
                path.parent.mkdir(parents=True, exist_ok=True)
                image.save(path)
                saved_paths.append(path)
                next_index += 1
            remaining -= batch_size
        return saved_paths

    def _ensure_pipeline(self) -> None:
        if self._pipeline or not self.enabled:
            return

        pipeline_kwargs: dict = {}
        dtype = self._resolve_dtype()
        if dtype is not None:
            pipeline_kwargs["torch_dtype"] = dtype

        try:  # pragma: no cover - external dependency
            self._pipeline = AutoPipelineForText2Image.from_pretrained(self.model_id, **pipeline_kwargs)
        except Exception as exc:  # pragma: no cover - external dependency
            LOGGER.error("Unable to load diffusers pipeline %s: %s", self.model_id, exc)
            self._pipeline = None
            raise

        device = self.device or self._default_device()
        if device and self._pipeline is not None:
            try:  # pragma: no cover - external dependency
                self._pipeline.to(device)
            except Exception as exc:  # pragma: no cover - external dependency
                LOGGER.error("Unable to move diffusers pipeline to %s: %s", device, exc)
                raise

    def _default_device(self) -> str | None:
        if torch is None:
            return None
        if torch.cuda.is_available():  # pragma: no cover - hardware specific
            return "cuda"
        if hasattr(torch, "has_mps") and torch.has_mps:  # pragma: no cover - hardware specific
            return "mps"
        return "cpu"

    def _resolve_dtype(self):  # pragma: no cover - helper
        if torch is None or self.torch_dtype is None:
            return None
        if isinstance(self.torch_dtype, str) and hasattr(torch, self.torch_dtype):
            return getattr(torch, self.torch_dtype)
        return None
