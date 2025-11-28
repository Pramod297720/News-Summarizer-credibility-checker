"""
Helpers for translating between Nepali and English without breaking the UI
when the optional translator dependency is missing.

NOTE: Translation is DISABLED by default due to GoogleTranslator causing UI freezes.
Set ENABLE_TRANSLATION=true in .env to enable (at your own risk of slower performance).
"""

from __future__ import annotations

import os
import logging
from functools import lru_cache
from socket import timeout as socket_timeout
from dotenv import load_dotenv

load_dotenv()

try:
    from deep_translator import GoogleTranslator
except ImportError:  # pragma: no cover - optional dependency
    GoogleTranslator = None  # type: ignore

try:
    from transformers import MarianMTModel, MarianTokenizer
except Exception:
    MarianMTModel = None  # type: ignore
    MarianTokenizer = None  # type: ignore

logger = logging.getLogger(__name__)

LANG_ALIASES = {
    "nepali": "ne",
    "ne": "ne",
    "np": "ne",
    "en": "en",
    "eng": "en",
    "english": "en",
}

TRANSLATION_ENABLED = os.getenv("ENABLE_TRANSLATION", "false").lower() == "true"


def normalize_lang_code(code: str | None, default: str = "auto") -> str:
    if not code:
        return default
    lowered = code.lower()
    return LANG_ALIASES.get(lowered, lowered)


@lru_cache(maxsize=32)
def _translator(source: str, target: str):
    if not GoogleTranslator or not TRANSLATION_ENABLED:
        return None
    try:
        translator = GoogleTranslator(source=source, target=target)
        return translator
    except Exception as e:
        logger.debug(f"Failed to create translator: {e}")
        return None


@lru_cache(maxsize=4)
def _hf_models(source: str, target: str):
    if not MarianMTModel or not MarianTokenizer:
        return None
    pair = (source, target)
    model_name = None
    if pair == ("ne", "en"):
        model_name = "Helsinki-NLP/opus-mt-ne-en"
    elif pair == ("en", "ne"):
        model_name = "Helsinki-NLP/opus-mt-en-ne"
    else:
        return None
    try:
        tok = MarianTokenizer.from_pretrained(model_name)
        mdl = MarianMTModel.from_pretrained(model_name)
        return tok, mdl
    except Exception as e:
        logger.debug(f"HF model load failed: {e}")
        return None


def translate_text(text: str, target: str, source: str | None = None, timeout: int = 5) -> str:
    """
    Translate `text` to `target` language using the optional GoogleTranslator.
    Falls back to the original text when translation isn't possible or times out.
    
    Args:
        text: Text to translate
        target: Target language code (e.g., 'en', 'ne')
        source: Source language code (defaults to 'auto')
        timeout: Maximum seconds to wait for translation (default: 5)
    """
    if not text or not text.strip():
        return ""

    target_code = normalize_lang_code(target, default=target or "auto")
    source_code = normalize_lang_code(source)

    # Skip translation if target is same as source or source is unknown
    if target_code in {"auto", source_code}:
        return text

    if TRANSLATION_ENABLED:
        if MarianMTModel and MarianTokenizer:
            models = _hf_models(source_code or "auto", target_code)
            if models:
                try:
                    tok, mdl = models
                    inputs = tok([text], return_tensors="pt", truncation=True)
                    outputs = mdl.generate(**inputs, max_length=512)
                    result = tok.batch_decode(outputs, skip_special_tokens=True)
                    return (result[0] if result else text) or text
                except Exception as e:
                    logger.debug(f"HF translation failed: {e}")
        translator = _translator(source_code or "auto", target_code)
        if translator:
            try:
                result = translator.translate(text)
                return result if result else text
            except (socket_timeout, TimeoutError, ConnectionError) as e:
                logger.warning(f"Translation timeout/connection error: {e}")
            except Exception as e:
                logger.debug(f"Translation failed: {e}")
        return text


def translation_available() -> bool:
    return (
        TRANSLATION_ENABLED
        and (
            (GoogleTranslator is not None)
            or (MarianMTModel is not None and MarianTokenizer is not None)
        )
    )

