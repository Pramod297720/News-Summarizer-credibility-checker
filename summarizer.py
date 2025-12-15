import os
import math
import re
from collections import Counter
from typing import List

import google.generativeai as genai
from google.api_core import exceptions as google_exceptions
from news_utils import normalize_unicode

# Accept GEMINI_API_KEY or GOOGLE_API_KEY
API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

SUMMARY_MODEL = os.getenv("GEMINI_SUMMARY_MODEL", "gemini-1.5-flash")
FALLBACK_MODEL = "gemini-1.5-flash"
SUPPORTED_METHOD = "generateContent"
MAX_CHARS = int(os.getenv("SUMMARY_MAX_CHARS", "20000"))
CHUNK_CHARS = int(os.getenv("SUMMARY_CHUNK_CHARS", "3500"))
CHUNK_OVERLAP = int(os.getenv("SUMMARY_CHUNK_OVERLAP", "300"))

# Configure Gemini only if we actually have a key
if API_KEY:
    genai.configure(api_key=API_KEY)


def _normalize_model_name(name: str) -> str:
    normalized = (name or "").strip() or FALLBACK_MODEL
    if not normalized.startswith("models/"):
        normalized = f"models/{normalized}"
    return normalized


def _list_supported_models() -> List[str]:
    if not API_KEY:
        return []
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


# Initialize global model (may be None if no API key)
if API_KEY:
    ACTIVE_MODEL_NAME = _resolve_model_name(SUMMARY_MODEL)
    model = genai.GenerativeModel(ACTIVE_MODEL_NAME)
else:
    ACTIVE_MODEL_NAME = ""
    model = None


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


def _lang_label(language_hint: str) -> str:
    """
    Turn 'ne' / 'en' into natural language names for the prompt.
    """
    h = (language_hint or "").lower()
    if h.startswith("ne"):
        return "Nepali"
    if h.startswith("en"):
        return "English"
    return "the same language as the original article"


def _extract_text_from_response(response) -> str:
    """
    Safely extract text from a Gemini `response` object.
    """
    # Primary quick accessor
    try:
        text = response.text or ""
        if text.strip():
            return text.strip()
    except Exception as e:
        print(f"[_extract_text_from_response] response.text failed: {type(e).__name__}")
        pass

    parts = []

    # Try candidates
    try:
        candidates = getattr(response, "candidates", None)
        if candidates:
            for candidate in candidates:
                content = getattr(candidate, "content", None)
                if content:
                    content_parts = getattr(content, "parts", content) if hasattr(content, "parts") else content
                    if isinstance(content_parts, (list, tuple)):
                        for part in content_parts:
                            if hasattr(part, "text"):
                                text_val = part.text
                                if text_val and isinstance(text_val, str) and text_val.strip():
                                    parts.append(text_val.strip())
                            elif isinstance(part, dict) and "text" in part:
                                text_val = part.get("text", "")
                                if text_val and isinstance(text_val, str) and text_val.strip():
                                    parts.append(text_val.strip())
                            elif isinstance(part, str) and part.strip():
                                parts.append(part.strip())
    except Exception as e:
        print(f"[_extract_text_from_response] candidates extraction failed: {type(e).__name__}")
        pass

    if parts:
        return " ".join(parts)

    # Try output
    try:
        output = getattr(response, "output", None)
        if output:
            if isinstance(output, str) and output.strip():
                return output.strip()
            elif isinstance(output, list):
                for item in output:
                    if isinstance(item, str) and item.strip():
                        parts.append(item.strip())
                    elif isinstance(item, dict):
                        for key in ["text", "content", "message"]:
                            if key in item and isinstance(item[key], str) and item[key].strip():
                                parts.append(item[key].strip())
                    elif hasattr(item, "text"):
                        text_val = getattr(item, "text", "")
                        if text_val and isinstance(text_val, str) and text_val.strip():
                            parts.append(text_val.strip())
            elif isinstance(output, dict):
                for key in ["text", "content", "message"]:
                    if key in output and isinstance(output[key], str) and output[key].strip():
                        parts.append(output[key].strip())
    except Exception as e:
        print(f"[_extract_text_from_response] output extraction failed: {type(e).__name__}")
        pass

    if parts:
        return " ".join(parts)

    # Try raw payload
    try:
        for attr_name in ["_raw", "raw", "result", "data"]:
            raw = getattr(response, attr_name, None)
            if raw:
                def _extract_strings(obj, depth=0):
                    if depth > 5:
                        return []
                    found = []
                    if isinstance(obj, str):
                        if obj.strip() and len(obj.strip()) > 3:
                            found.append(obj.strip())
                    elif isinstance(obj, dict):
                        for v in obj.values():
                            found.extend(_extract_strings(v, depth + 1))
                    elif isinstance(obj, (list, tuple)):
                        for v in obj:
                            found.extend(_extract_strings(v, depth + 1))
                    return found

                extracted = _extract_strings(raw)
                if extracted:
                    return max(extracted, key=len) if extracted else ""
    except Exception as e:
        print(f"[_extract_text_from_response] raw payload extraction failed: {type(e).__name__}")
        pass

    print(f"[_extract_text_from_response] Could not extract any text from response")
    return ""


# ------------- Filters to remove that "Please provide all the points..." junk --------

def _is_meta_or_instruction_line(ln: str) -> bool:
    """
    Detect lines where the model is talking *about* summarizing
    instead of actually summarizing.
    """
    l = (ln or "").lower()
    bad_phrases = [
        "please provide all the points",
        "once complete points are received",
        "making it impossible to create a complete executive summary",
        "i will prepare a 4 point executive summary",
        "impossible to create a complete executive summary",
        "please provide more points",
        "please provide the remaining points",
    ]
    if any(p in l for p in bad_phrases):
        return True
    if l.startswith("please provide"):
        return True
    if l.startswith("once complete points"):
        return True
    return False


def _contains_meta_instructions(text: str) -> bool:
    if not text:
        return False
    l = text.lower()
    return (
        "please provide all the points" in l
        or "once complete points are received" in l
        or "impossible to create a complete executive summary" in l
        or "i will prepare a 4 point executive summary" in l
    )


def _clean_to_bullets(text: str) -> str:
    """
    Keep only lines that look like bullet points (• or -) and drop meta/instruction lines.
    If no bullet is found, force bullets from remaining lines (also filtered).
    """
    text = normalize_unicode(text or "")
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    # Remove meta/instruction lines completely
    lines = [ln for ln in raw_lines if not _is_meta_or_instruction_line(ln)]

    # 1) Keep existing bullet lines
    bullet_lines = [ln for ln in lines if ln.startswith("•") or ln.startswith("-")]

    if bullet_lines:
        return "\n".join(bullet_lines)

    # 2) If no bullets, force bullet format from first few non-meta lines
    if not lines:
        return ""

    forced = [f"• {ln}" for ln in lines[:4]]
    return "\n".join(forced)


# ---------------------------------------------------------------------------

def _call_model(prompt: str) -> str:
    global model, SUMMARY_MODEL, ACTIVE_MODEL_NAME

    # If no API key / model, trigger fallback path via ResourceExhausted
    if model is None:
        raise google_exceptions.ResourceExhausted("No Gemini API key configured")

    try:
        response = model.generate_content(
            prompt,
            generation_config={
                "temperature": 0.3,
                "top_p": 0.9,
                "max_output_tokens": 2000,
            },
        )
    except google_exceptions.NotFound:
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
    except Exception as e:
        print(f"[summarizer._call_model] Unexpected error: {type(e).__name__}: {e}")
        raise

    text = _extract_text_from_response(response)
    if not text:
        print("[summarizer._call_model] Response text extraction returned empty.")
        print(f"[summarizer._call_model] Response object: {response}")
    return text


def _fallback_summarize(text: str, bullet_count: int = 4) -> str:
    """
    Lightweight extractive summarizer used when Gemini is unavailable or quota is exhausted.
    """
    text = normalize_unicode(text or "")
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[।!?\.])\s+", re.sub(r"\s+", " ", text))
        if s.strip()
    ]
    if not sentences:
        return "Summary temporarily unavailable."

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
    Detailed grounded summary (bullets only).
    - Output: 16–22 bullet points (when possible)
    - Never prints SECTION A/B labels
    - If article is short, adds "missing/unclear info" bullets instead of inventing facts
    - No hallucination (uses only provided text)
    """
    text = normalize_unicode(text or "")
    if not text.strip():
        return "Article text was empty. Please provide a valid URL."

    lang_name = _lang_label(language_hint)

    # ---- Helper: hard-remove headings/section labels and keep bullets only ----
    def _strip_to_only_bullets(raw: str) -> List[str]:
        raw = normalize_unicode(raw or "")
        out: List[str] = []

        for ln in raw.splitlines():
            ln = ln.strip()
            if not ln:
                continue

            low = ln.lower().strip()

            # Remove any SECTION lines or headings
            if low.startswith("section "):
                continue
            if low.startswith("section"):
                continue
            if "executive summary" in low and ":" in low and len(low) < 80:
                # e.g. "SECTION A: Executive summary (10–12 bullet points)"
                continue
            if low in {"executive summary", "key entities", "key dates & numbers", "missing info", "missing/unclear info"}:
                continue

            # Remove meta/instruction junk
            if _is_meta_or_instruction_line(ln):
                continue

            # Ensure bullet formatting
            if ln.startswith("-"):
                ln = "• " + ln[1:].strip()
            elif not ln.startswith("•"):
                # Only keep content lines as bullets (avoid random formatting)
                ln = "• " + ln

            # Final meta filter again
            if _is_meta_or_instruction_line(ln):
                continue

            out.append(ln)

        # De-duplicate while keeping order
        seen = set()
        uniq: List[str] = []
        for b in out:
            if b not in seen:
                uniq.append(b)
                seen.add(b)
        return uniq

    # ---- 1) Chunk the article ----
    chunks = _chunk_text(text)

    # If text is short, don't over-chunk; still make detailed summary
    partial_bullets: List[str] = []

    # ---- 2) Summarize each chunk with more bullets ----
    for idx, chunk in enumerate(chunks, start=1):
        prompt = (
            f"You are an investigative journalist writing in {lang_name}.\n"
            "Summarize the article segment below using ONLY the provided text.\n"
            "Return EXACTLY 6 bullet points.\n"
            "Rules:\n"
            "- Each bullet: 1 sentence.\n"
            "- Split details into smaller bullets (who/what/when/where/why/how).\n"
            "- Do NOT add outside facts.\n"
            "- Do NOT output headings or SECTION labels.\n"
            "- Do NOT ask for more input.\n"
            "- Output ONLY bullets starting with '•'.\n\n"
            f"ARTICLE SEGMENT ({idx}/{len(chunks)}):\n{chunk}\n\n"
            "Now output EXACTLY 6 bullets:"
        )

        try:
            raw = _call_model(prompt)
        except google_exceptions.ResourceExhausted:
            return _fallback_summarize(text, bullet_count=12)

        bullets = _strip_to_only_bullets(raw)

        # Keep only first 6 bullets from the segment (Gemini sometimes outputs extra)
        if bullets:
            partial_bullets.extend(bullets[:6])

    if not partial_bullets:
        return _fallback_summarize(text, bullet_count=12)

    # Keep the stitched bullets reasonably sized for the final prompt
    stitched = "\n".join(partial_bullets[:60])

    # ---- 3) Final detailed summary (16–22 bullets) ----
    final_prompt = (
        f"You are a senior news editor writing in {lang_name}.\n"
        "Write a detailed executive summary using ONLY the bullets provided below.\n"
        "Do NOT add outside facts.\n\n"
        "Output requirements:\n"
        "- Output EXACTLY 18 bullet points.\n"
        "- Every line MUST start with '•'.\n"
        "- Do NOT output headings, titles, or SECTION labels.\n"
        "- Cover as many concrete details as possible.\n"
        "- If the source bullets do not contain enough detail (short article), include 6–8 bullets that start with:\n"
        "  '• The article does not specify ...' / '• यो लेखमा ... स्पष्ट छैन' (missing/unclear info bullets).\n"
        "- Never invent information.\n\n"
        "SOURCE BULLETS:\n"
        f"{stitched}\n\n"
        "Now output EXACTLY 18 bullets (bullets only):"
    )

    try:
        final_raw = _call_model(final_prompt)
    except google_exceptions.ResourceExhausted:
        return _fallback_summarize(text, bullet_count=12)
    except Exception as e:
        print(f"[summarizer.summarize_article] final combine failed: {type(e).__name__}: {e}")
        return _fallback_summarize(text, bullet_count=12)

    final_bullets = _strip_to_only_bullets(final_raw)

    # If model returned fewer bullets, top-up with extractive fallback
    if len(final_bullets) < 12:
        fb = _fallback_summarize(text, bullet_count=12)
        fb_lines = _strip_to_only_bullets(fb)
        for b in fb_lines:
            if b not in final_bullets:
                final_bullets.append(b)
            if len(final_bullets) >= 18:
                break

    # Force exactly 18 bullets for consistent UI
    if len(final_bullets) > 18:
        final_bullets = final_bullets[:18]

    return "\n".join(final_bullets).strip() or _fallback_summarize(text, bullet_count=12)



def analyze_claims(text: str, claims: List[str], language_hint: str = "ne") -> dict:
    """ 
    Analyze claims in an article using Gemini.
    Returns a dictionary with keys:
        - reason: str
        - queries_used: List[str]
        - claims: List[dict] with keys:
            - claim: str
            - status: str (e.g., "Supported", "Refuted", "Not Enough Information")
            - evidence: str
            - score: float (0-100)
    """
    