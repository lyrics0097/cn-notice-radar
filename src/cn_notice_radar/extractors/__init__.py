"""Extractors for public WeChat articles and 3x upscaled notice-table OCR."""

from .image_ocr import (
    CallableOcrBackend,
    ImageOcrExtractor,
    OcrBackend,
    PaddleOcrBackend,
    TesseractOcrBackend,
    upscale_image_bytes,
)
from .wechat import WeChatArticleContent, WeChatArticleExtractor, extract_wechat_urls

__all__ = [
    "WeChatArticleContent",
    "WeChatArticleExtractor",
    "extract_wechat_urls",
    "OcrBackend",
    "TesseractOcrBackend",
    "PaddleOcrBackend",
    "CallableOcrBackend",
    "ImageOcrExtractor",
    "upscale_image_bytes",
]
