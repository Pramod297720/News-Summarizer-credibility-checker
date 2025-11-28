import logging
from typing import Dict, Any
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from langdetect import detect, LangDetectException
from newspaper import Article
from readability import Document

try:
    from ftfy import fix_text
except ImportError:  # pragma: no cover - optional dependency
    fix_text = None


def _maybe_fix_encoding(text: str) -> str:
    """
    Fix common UTF-8/L1 mojibake where Nepali shows up as à¤… à¤ƒ etc.
    """
    if not text:
        return text

    text = text.replace("\u00a0", " ").replace("\ufeff", "").strip()

    if fix_text:
        fixed = fix_text(text)
        if fixed:
            text = fixed

    gibberish_markers = ["à¤", "à¥", "Ã", "Â"]
    gibberish_score = sum(text.count(marker) for marker in gibberish_markers)
    devanagari_score = sum("\u0900" <= ch <= "\u097F" for ch in text)

    if gibberish_score >= 3 and devanagari_score < gibberish_score:
        for encoding in ("latin1", "cp1252"):
            try:
                repaired = text.encode(encoding, errors="ignore").decode("utf-8", errors="ignore")
                repaired_devanagari = sum("\u0900" <= ch <= "\u097F" for ch in repaired)
                if repaired_devanagari > devanagari_score:
                    return repaired
            except UnicodeError:
                continue

    return text


def normalize_unicode(text: str) -> str:
    """
    Public helper so other modules can repair article text before displaying.
    """
    return _maybe_fix_encoding(text)


def _readability_fallback(url: str) -> Dict[str, Any]:
    """
    Lightweight fallback parser in case newspaper3k fails.
    """
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:
        logging.error("Failed to fetch article: %s", exc)
        return {}

    doc = Document(response.text)
    title = doc.title()
    summary_html = doc.summary()
    soup = BeautifulSoup(summary_html, "html.parser")

    return {
        "title": title,
        "text": soup.get_text(separator="\n"),
    }


def _detect_language(text: str) -> str:
    try:
        return detect(text)
    except (LangDetectException, TypeError):
        return "unknown"


def extract_article_text(url: str) -> Dict[str, Any]:
    """
    Extract title, text, metadata (language, authors, publish date, etc.)
    """
    article_data: Dict[str, Any] = {
        "title": "",
        "text": "",
        "language": "unknown",
        "authors": [],
        "publish_date": None,
        "keywords": [],
        "summary": "",
        "top_image": "",
        "source_domain": urlparse(url).netloc,
        "url": url,
    }

    try:
        article = Article(url, language="ne")
        article.download()
        article.parse()
        if not article.text.strip():
            raise ValueError("Article text empty")
        article.nlp()

        article_data.update(
            {
                "title": article.title or article_data["title"],
                "text": article.text.strip(),
                "authors": article.authors or [],
                "publish_date": article.publish_date.isoformat()
                if article.publish_date
                else None,
                "keywords": article.keywords or [],
                "summary": article.summary or "",
                "top_image": article.top_image or "",
            }
        )
    except Exception as exc:
        logging.warning("newspaper3k failed (%s), falling back to readability", exc)
        fallback = _readability_fallback(url)
        if not fallback:
            return article_data
        article_data["title"] = fallback.get("title", "")
        article_data["text"] = fallback.get("text", "")

    if article_data["text"]:
        article_data["text"] = _maybe_fix_encoding(article_data["text"])
        article_data["language"] = _detect_language(article_data["text"])
    if article_data["title"]:
        article_data["title"] = _maybe_fix_encoding(article_data["title"])

    return article_data
