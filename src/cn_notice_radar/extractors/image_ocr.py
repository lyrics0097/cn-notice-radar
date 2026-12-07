"""3x bicubic image upscaling + pluggable OCR extractor for image-only Chinese notice tables."""

from __future__ import annotations

import io
from typing import Callable, Protocol


class OcrBackend(Protocol):
    """Protocol for pluggable OCR backends."""

    def recognize(self, image_bytes: bytes, lang: str = "chi_sim+eng") -> str:
        """Recognize text from preprocessed PNG/JPEG image bytes."""


MAX_UPSCALE_DIMENSION = 6000
MAX_UPSCALE_PIXELS = 25_000_000


def upscale_image_bytes(
    image_bytes: bytes,
    scale: float = 3.0,
    max_dimension: int = MAX_UPSCALE_DIMENSION,
    max_pixels: int = MAX_UPSCALE_PIXELS,
) -> bytes:
    """Upscale image using bicubic interpolation and grayscale normalization with OOM pixel caps."""
    if scale <= 1.0:
        return image_bytes
    try:
        from PIL import Image, ImageOps  # type: ignore
    except ImportError:
        return image_bytes

    with Image.open(io.BytesIO(image_bytes)) as img:
        gray = ImageOps.grayscale(img)
        new_w = max(1, int(round(gray.width * scale)))
        new_h = max(1, int(round(gray.height * scale)))
        if max_dimension > 0 and max(new_w, new_h) > max_dimension:
            ratio = max_dimension / float(max(new_w, new_h))
            new_w = max(1, int(new_w * ratio))
            new_h = max(1, int(new_h * ratio))
        if max_pixels > 0 and (new_w * new_h) > max_pixels:
            ratio = (max_pixels / float(new_w * new_h)) ** 0.5
            new_w = max(1, int(new_w * ratio))
            new_h = max(1, int(new_h * ratio))
        resampling = getattr(Image, "Resampling", Image).BICUBIC
        resized = gray.resize((new_w, new_h), resample=resampling)
        out = io.BytesIO()
        resized.save(out, format="PNG")
        return out.getvalue()


class TesseractOcrBackend:
    """Optional pytesseract backend."""

    def recognize(self, image_bytes: bytes, lang: str = "chi_sim+eng") -> str:
        try:
            from PIL import Image  # type: ignore
            import pytesseract  # type: ignore
        except ImportError:
            return ""
        with Image.open(io.BytesIO(image_bytes)) as img:
            return str(pytesseract.image_to_string(img, lang=lang)).strip()


class PaddleOcrBackend:
    """Optional PaddleOCR backend (lazy-initialized)."""

    def __init__(self) -> None:
        self._engine: object | None = None

    def recognize(self, image_bytes: bytes, lang: str = "ch") -> str:
        try:
            import numpy as np  # type: ignore
            from PIL import Image  # type: ignore
            from paddleocr import PaddleOCR  # type: ignore
        except ImportError:
            return ""
        if self._engine is None:
            paddle_lang = "ch" if "chi" in lang.lower() else lang
            self._engine = PaddleOCR(use_angle_cls=True, lang=paddle_lang, show_log=False)
        with Image.open(io.BytesIO(image_bytes)) as img:
            arr = np.array(img.convert("RGB"))
        result = self._engine.ocr(arr, cls=True)  # type: ignore[attr-defined]
        lines: list[str] = []
        for page in result or []:
            for entry in page or []:
                if entry and len(entry) >= 2 and entry[1]:
                    lines.append(str(entry[1][0]))
        return "\n".join(lines).strip()


class CallableOcrBackend:
    """Adapter allowing any callable(bytes, lang) -> str to act as an OcrBackend."""

    def __init__(self, fn: Callable[[bytes, str], str]) -> None:
        self._fn = fn

    def recognize(self, image_bytes: bytes, lang: str = "chi_sim+eng") -> str:
        return self._fn(image_bytes, lang)


class ImageOcrExtractor:
    """Pipeline: 3x bicubic upscale -> pluggable OCR backend."""

    def __init__(
        self,
        backend: OcrBackend | None = None,
        engine_name: str = "tesseract",
        lang: str = "chi_sim+eng",
        default_scale: float = 3.0,
    ) -> None:
        self.lang = lang
        self.default_scale = default_scale
        if backend is not None:
            self.backend: OcrBackend | None = backend
        elif engine_name == "tesseract":
            self.backend = TesseractOcrBackend()
        elif engine_name == "paddleocr":
            self.backend = PaddleOcrBackend()
        else:
            self.backend = None

    def extract_text(self, raw_image_bytes: bytes, scale: float | None = None) -> str:
        if self.backend is None or not raw_image_bytes:
            return ""
        eff_scale = self.default_scale if scale is None else scale
        prepared = upscale_image_bytes(raw_image_bytes, scale=eff_scale)
        return self.backend.recognize(prepared, lang=self.lang)
