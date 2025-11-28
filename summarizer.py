import os
import math
import re
from collections import Counter
from typing import List

import google.generativeai as genai
from google.api_core import exceptions as google_exceptions
from news_utils import normalize_unicode

API_KEY = os.getenv("GEMINI_API_KEY")
SUMMARY_MODEL = os.getenv("GEMINI_SUMMARY_MODEL", "gemini-1.5-flash")
FALLBACK_MODEL = "gemini-1.5-flash"
SUPPORTED_METHOD = "generateContent"
MAX_CHARS = int(os.getenv("SUMMARY_MAX_CHARS", "20000"))
CHUNK_CHARS = int(os.getenv("SUMMARY_CHUNK_CHARS", "3500"))
CHUNK_OVERLAP = int(os.getenv("SUMMARY_CHUNK_OVERLAP", "300"))


if not API_KEY:
    raise EnvironmentError("GEMINI_API_KEY is required for summarization.")

genai.configure(api_key=API_KEY)


def _normalize_model_name(name: str) -> str:
    normalized = (name or "").strip() or FALLBACK_MODEL
    if not normalized.startswith("models/"):
        normalized = f"models/{normalized}"
    return normalized


def _list_supported_models() -> List[str]:
    try:
        return [
            mdl.name
            for mdl in genai.list_models()
            if SUPPORTED_METHOD in getattr(mdl, "supported_generation_methods", [])
        ]
    except Exception:
        # Listing models requires extra permissions; fall back silently.
        return []


def _resolve_model_name(preferred: str) -> str:
    normalized = _normalize_model_name(preferred)
    available = _list_supported_models()
    if not available:
        return normalized

    if normalized in available:
        return normalized

    # Some projects expose suffix-only names; try suffix match before defaulting.
    normalized_suffix = normalized.split("/", 1)[-1]
    for candidate in available:
        if candidate.endswith(normalized_suffix):
            return candidate

    return available[0]


ACTIVE_MODEL_NAME = _resolve_model_name(SUMMARY_MODEL)
model = genai.GenerativeModel(ACTIVE_MODEL_NAME)


def _sanitize_chunk_params(chunk_size: int, overlap: int) -> tuple[int, int]:
    chunk_size = max(1, chunk_size)
    overlap = max(0, overlap)
    if overlap >= chunk_size:
        overlap = chunk_size // 2
    return chunk_size, overlap


def _chunk_text(text: str, chunk_size: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> List[str]:
    chunk_size, overlap = _sanitize_chunk_params(chunk_size, overlap)
    normalized = re.sub(r"\s+", " ", text).strip()
    if len(normalized) > MAX_CHARS:
        normalized = normalized[:MAX_CHARS]

    if len(normalized) <= chunk_size:
        return [normalized]

    chunks: List[str] = []
    start = 0
    max_iters = math.ceil(len(normalized) / max(1, chunk_size - overlap)) + 2

    for _ in range(max_iters):
        if start >= len(normalized):
            break
        end = min(len(normalized), start + chunk_size)
        chunks.append(normalized[start:end])
        next_start = end - overlap
        if next_start <= start:
            next_start = end
        start = next_start

    return chunks


def _call_model(prompt: str) -> str:
    global model, SUMMARY_MODEL, ACTIVE_MODEL_NAME
    try:
        response = model.generate_content(
            prompt,
            generation_config={
                "temperature": 0.3,
                "top_p": 0.9,
                "max_output_tokens": 512,
            },
        )
    except google_exceptions.NotFound:
        # The configured model is unavailable or gated in this project.
        # Resolve again using the fallback rules and retry once.
        resolved = _resolve_model_name(FALLBACK_MODEL)
        if resolved != ACTIVE_MODEL_NAME:
            ACTIVE_MODEL_NAME = resolved
            SUMMARY_MODEL = FALLBACK_MODEL
            model = genai.GenerativeModel(ACTIVE_MODEL_NAME)
            response = model.generate_content(
                prompt,
                generation_config={
                    "temperature": 0.3,
                    "top_p": 0.9,
                    "max_output_tokens": 512,
                },
            )
        else:
            raise

    return (response.text or "").strip()


def _fallback_summarize(text: str, bullet_count: int = 4) -> str:
    """
    Lightweight extractive summarizer used when Gemini quota is exhausted.
    """
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[।!?\.])\s+", re.sub(r"\s+", " ", text))
        if s.strip()
    ]
    if not sentences:
        return "Summary temporarily unavailable due to quota limits."

    word_counts = Counter()
    for sentence in sentences:
        tokens = re.findall(r"[A-Za-z\u0900-\u097F']+", sentence.lower())
        word_counts.update(token for token in tokens if len(token) > 2)

    if not word_counts:
        selected = sentences[:bullet_count]
    else:
        scored = []
        for sentence in sentences:
            tokens = re.findall(r"[A-Za-z\u0900-\u097F']+", sentence.lower())
            score = sum(word_counts.get(token, 0) for token in tokens)
            scored.append((score, sentence))
        scored.sort(key=lambda item: item[0], reverse=True)
        selected = [sentence for _, sentence in scored[:bullet_count]]

    bullets = [f"• {sentence}" for sentence in selected]
    return "\n".join(bullets)


def summarize_article(text: str, language_hint: str = "ne") -> str:
    """
    Summarize an article using Gemini, optimized for Nepali & English content.
    """
    text = normalize_unicode(text)
    if not text or not text.strip():
        return "❕ Article text was empty. Please provide a valid URL."

    chunks = _chunk_text(text)
    partial_summaries = []
    total = len(chunks)

    for idx, chunk in enumerate(chunks, start=1):
        prompt = (
            f"You are an investigative journalist writing in {language_hint.upper()}.\n"
            f"Summarize the following news article segment ({idx}/{total}) into 2 concise bullet points "
            f"highlighting facts, actors, and claims.\n\nArticle segment:\n{chunk}"
        )
        try:
            partial = _call_model(prompt)
        except google_exceptions.ResourceExhausted:
            return _fallback_summarize(text)
        if partial:
            partial_summaries.append(partial)

    if not partial_summaries:
        return "Gemini could not generate a summary. Please try another URL."

    if len(partial_summaries) == 1:
        return partial_summaries[0]

    stitched = "\n".join(partial_summaries)
    final_prompt = (
        f"Combine the following bullet-point summaries into a final, 4-bullet executive summary in {language_hint.upper()} "
        "that captures the main claim, context, affected parties, and any disputes.\n\n"
        f"{stitched}"
    )
    return _call_model(final_prompt)