import os
import re
import json
import html
from io import BytesIO
from datetime import datetime
from typing import List, Dict, Optional

import pandas as pd
import requests
import streamlit as st
import plotly.graph_objects as go



# reportlab (PDF)
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from credibility import (
    analyze_bias,
    build_credibility_assessment,
    evaluate_cross_source_support,
    estimate_source_reliability,
)

from news_utils import extract_article_text, normalize_unicode
from translation_utils import normalize_lang_code, translate_text, translation_available
from summarizer import summarize_article
from vector_store import add_to_db, get_similar_articles
from cache import get as cache_get, set as cache_set, get_entry as cache_get_entry
from dotenv import load_dotenv

load_dotenv(override=True)


def _looks_like_nepali(text: str) -> bool:
    return bool(re.search(r"[\u0900-\u097F]", text or ""))


# -------------------------
# Session defaults
# -------------------------
def init_session_defaults():
    if "news_api_key" not in st.session_state:
        st.session_state.news_api_key = os.getenv("NEWSDATA_API_KEY", "")
    if "news_articles" not in st.session_state:
        st.session_state.news_articles = []
    if "current_view" not in st.session_state:
        st.session_state.current_view = "dashboard"
    if "analysis" not in st.session_state:
        st.session_state.analysis = None
    if "analysis_url" not in st.session_state:
        st.session_state.analysis_url = ""
    if "weights" not in st.session_state:
        st.session_state.weights = {"fact": 0.45, "cross": 0.35, "bias": 0.20}
    if "news_language" not in st.session_state:
        st.session_state.news_language = "ne"


# -------------------------
# Sidebar navigation (responsive)
# -------------------------
def render_navbar():
    from ui_auth import logout

    st.markdown(
        """
        <div style="padding:6px 0 2px 0;">
            <div style="font-size:2.0rem;font-weight:900;line-height:1.1;">NewsVeritas</div>
            <div style="font-size:1.0rem;color:#64748b;margin-top:2px;">
                AI-powered news credibility checker
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.markdown("## Navigation")
        view = st.radio(
            "Go to",
            options=["dashboard", "news", "settings"],
            format_func=lambda v: {"dashboard": "🏠 Dashboard", "news": "📰 News", "settings": "⚙️ Settings"}[v],
            index=["dashboard", "news", "settings"].index(st.session_state.get("current_view", "dashboard")),
        )
        if view != st.session_state.get("current_view"):
            st.session_state.current_view = view
            st.rerun()

        st.divider()
        if st.session_state.get("user"):
            if st.button("🚪 Logout", use_container_width=True):
                logout()


# -------------------------
# Small UI helpers
# -------------------------
def _render_multiline(text: str):
    text = (text or "").strip()
    if not text:
        st.info("Not available.")
        return
    safe = html.escape(text).replace("\n", "<br/>")
    st.markdown(f"<div style='line-height:1.7;font-size:1.02rem;'>{safe}</div>", unsafe_allow_html=True)


def label_from_score(score: float) -> str:
    if score < 30:
        return "Low credibility"
    if score <= 60:
        return "Medium credibility"
    return "High credibility"


def reliability_label(score: float) -> str:
    if score >= 0.8:
        return "🟢 Mainstream / high-trust"
    if score >= 0.55:
        return "🟡 Mixed / medium trust"
    return "🔴 Low-trust / fringe"

# ==========================
# Translation helpers
# ==========================

@st.cache_data(show_spinner=False, ttl=60 * 60)
def _cached_translate(text: str, target: str, src: str) -> str:
    """Cached translation wrapper. Cache key includes all arguments."""
    try:
        result = translate_text(text, target, src)
        # Ensure we got a result
        if not result or not result.strip():
            return text  # Return original if translation is empty
        return result
    except RuntimeError as e:
        # Re-raise RuntimeError (validation failures, API errors) so caller can handle them
        # Don't cache these errors
        raise
    except Exception as e:
        # For other errors, return original text (network issues, etc.)
        # Note: We can't use st.sidebar here in cached function, error will be shown in build_summary_variants
        return text  # Return original text on error


def detect_lang_from_text(text: str) -> str:
    """
    Detect language from actual text content.
    Returns: 'ne', 'en', or 'auto'
    """
    t = (text or "").strip()
    if not t:
        return "auto"

    dev = len(re.findall(r"[\u0900-\u097F]", t))  # Devanagari
    lat = len(re.findall(r"[A-Za-z]", t))         # Latin

    if dev >= 10 and dev >= lat * 0.25:
        return "ne"
    if lat >= 20 and lat >= dev:
        return "en"
    return "auto"


def build_summary_variants(summary: str, detected_language: str) -> Dict[str, str]:
    """
    Always returns:
      - variants['en'] in English
      - variants['ne'] in Nepali
    For executive summary, always attempts translation regardless of global setting.
    """
    import os
    summary = (summary or "").strip()
    if not summary:
        return {"ne": "", "en": ""}

    # Check if API key is available using centralized helper
    api_key = ""
    try:
        from env_helper import get_gemini_api_key, ensure_env_loaded
        # Force reload .env
        ensure_env_loaded()
        api_key = get_gemini_api_key()
    except ImportError:
        # Fallback if env_helper not available
        from dotenv import load_dotenv
        from pathlib import Path
        # Try to reload .env
        env_path = Path(".env")
        if env_path.exists():
            load_dotenv(override=True, dotenv_path=env_path)
        else:
            load_dotenv(override=True)
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
        if api_key:
            api_key = api_key.strip()
            # Remove quotes if present
            if (api_key.startswith('"') and api_key.endswith('"')) or (api_key.startswith("'") and api_key.endswith("'")):
                api_key = api_key[1:-1].strip()
    except Exception:
        # If helper fails, try direct access
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
        if api_key:
            api_key = api_key.strip()
    
    api_key_missing = not api_key

    # Detect source language from text content
    guessed = detect_lang_from_text(summary)
    src = guessed if guessed != "auto" else normalize_lang_code(detected_language, default="auto")
    src = "auto" if src in {"unknown", "", None} else src
    
    # If source is ambiguous, check if text has Devanagari
    has_devanagari = bool(re.search(r"[\u0900-\u097F]", summary))
    if src == "auto" and has_devanagari:
        src = "ne"  # Force Nepali if we see Devanagari script

    # English output - always try to get English version
    out_en = summary
    if api_key_missing:
        # No API key - cannot translate
        out_en = summary
        if has_devanagari or src == "ne":
            # Will show error in UI
            pass
    elif src == "en":
        # Already in English
        out_en = summary
    elif has_devanagari or src == "ne":
        # Text is in Nepali, translate to English
        try:
            # Force translation with explicit Nepali source
            # translate_text already validates the output using _is_good_english (dev < 8)
            # So if it returns a value, we can trust it's mostly English
            translated = _cached_translate(summary, "en", "ne")
            if translated and translated.strip():
                out_en = translated.strip()
                # No need for additional validation - translate_text already validated it
                # The validator ensures dev < 8 Devanagari characters, which is acceptable
            else:
                # Translation returned empty, use original
                out_en = summary
        except RuntimeError as e:
            # API key, model error, rate limit error, or validation failure
            error_msg = str(e)
            # Only show API key error if we confirmed the key is missing
            if ("Missing" in error_msg or "API" in error_msg) and api_key_missing:
                st.sidebar.error("❌ GEMINI_API_KEY not configured. Please set it in .env file.")
            elif ("Missing" in error_msg or "API" in error_msg) and not api_key_missing:
                # Key exists but there's an API error - different issue
                st.sidebar.warning(f"⚠️ API error: {error_msg[:100]}")
            elif "Rate limit" in error_msg or "429" in error_msg:
                st.sidebar.warning("⚠️ Rate limit exceeded. Please wait a few minutes before trying again.")
                st.sidebar.info("💡 Translation is cached, so you can refresh the page later to see the English version.")
            elif "failed to match target" in error_msg.lower() or "translation failed" in error_msg.lower():
                # Translation validation failed - the model returned text in wrong language
                st.sidebar.warning("⚠️ Translation quality check failed. The model may have returned mixed language text.")
                st.sidebar.info("💡 The English tab will show the best available translation. Some Nepali text may remain.")
                # Still use what we got - it's better than nothing
                out_en = summary  # Will show original, but at least user knows why
            else:
                st.sidebar.error(f"❌ Translation error: {error_msg[:100]}")
            out_en = summary
        except Exception as e:
            # Other errors (including requests exceptions)
            error_msg = str(e)
            if "429" in error_msg or "Too Many Requests" in error_msg:
                st.sidebar.warning("⚠️ Rate limit exceeded. Please wait a few minutes before trying again.")
                st.sidebar.info("💡 Translation is cached, so you can refresh the page later to see the English version.")
            else:
                st.sidebar.error(f"❌ English translation failed: {error_msg[:100]}")
            out_en = summary
    else:
        # Unknown source language, try auto-detect
        try:
            translated = _cached_translate(summary, "en", src)
            out_en = translated.strip() if translated and translated.strip() else summary
        except Exception as e:
            out_en = summary

    # Nepali output - ensure it's in Nepali
    out_ne = summary
    if api_key_missing:
        # No API key - cannot translate
        out_ne = summary
    elif src == "ne" or has_devanagari:
        # Already in Nepali
        out_ne = summary
    else:
        # Text is in English or other language, translate to Nepali
        try:
            # Use English as explicit source if we detected English
            source_lang = "en" if src == "en" else src
            translated = _cached_translate(summary, "ne", source_lang)
            out_ne = translated.strip() if translated and translated.strip() else summary

            # ✅ Hard validation: if Nepali output doesn't contain Devanagari, retry
            if not re.search(r"[\u0900-\u097F]", out_ne):
                # Retry with explicit English source
                try:
                    retry_translated = _cached_translate(summary, "ne", "en")
                    if retry_translated and retry_translated.strip():
                        out_ne = retry_translated.strip()
                except Exception:
                    pass  # Keep original if retry fails
        except RuntimeError as e:
            # Handle API errors for Nepali translation
            error_msg = str(e)
            if "Rate limit" in error_msg or "429" in error_msg:
                # Rate limit - will be shown in sidebar for English translation
                pass
            out_ne = summary
        except Exception as e:
            # If translation fails, show original
            out_ne = summary

    # Ensure we always return both variants
    return {"ne": out_ne or summary, "en": out_en or summary}


def _dedupe_by_url(items: List[Dict]) -> List[Dict]:
    out, seen = [], set()
    for it in items or []:
        url = (it.get("url") or it.get("link") or "").strip()
        key = url.lower()
        if url and key in seen:
            continue
        if url:
            seen.add(key)
        out.append(it)
    return out


# -------------------------
# TTS box (EN + NE + Stop)
# -------------------------
def _tts_box(title: str, text_en: str, text_ne: str, height: int = 220):
    def _js_escape(txt: str) -> str:
        return (txt or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")

    safe_en = _js_escape(text_en or "No text available.")
    safe_ne = _js_escape(text_ne or "पाठ उपलब्ध छैन।")

    tts_html = f"""
    <div style="font-size:0.95rem;padding:12px;border:1px solid rgba(148,163,184,0.35);
                border-radius:14px;background:rgba(255,255,255,0.65);">
        <div style="font-weight:900;margin-bottom:8px;">{html.escape(title)}</div>
        <div style="display:flex;gap:10px;margin-bottom:8px;flex-wrap:wrap;">
            <button id="play_en" style="padding:7px 12px;border-radius:10px;border:1px solid #cbd5e1;background:#e5e7eb;cursor:pointer;">
                Play in English
            </button>
            <button id="play_ne" style="padding:7px 12px;border-radius:10px;border:1px solid #cbd5e1;background:#e5e7eb;cursor:pointer;">
                नेपालीमा सुन्नुहोस्
            </button>
            <button id="stop_tts" style="padding:7px 12px;border-radius:10px;border:1px solid #cbd5e1;background:#fee2e2;cursor:pointer;">
                Stop voice
            </button>
        </div>
        <div style="margin:0;color:#64748b;font-size:0.84rem;">Audio runs in your browser only.</div>

        <script>
        (function() {{
            try {{
                var enText = "{safe_en}";
                var neText = "{safe_ne}";
                var synth = window.speechSynthesis || null;
                if (!synth) return;

                function speak(text, langHint) {{
                    if (!text) return;
                    synth.cancel();
                    var utter = new SpeechSynthesisUtterance(text);
                    var voices = synth.getVoices ? synth.getVoices() : [];
                    var match = null;

                    if (voices && voices.length) {{
                        if (langHint === "ne") {{
                            match = voices.find(v => v.lang && v.lang.toLowerCase().startsWith("ne"));
                            if (!match) match = voices.find(v => v.lang && v.lang.toLowerCase().startsWith("hi"));
                            if (!match) match = voices.find(v => v.lang && v.lang.toLowerCase().indexOf("en") === -1);
                        }} else {{
                            match = voices.find(v => v.lang && v.lang.toLowerCase().startsWith("en"));
                        }}
                        utter.voice = match || voices[0];
                    }}

                    if (langHint === "en") utter.lang = "en-US";
                    utter.rate = 0.95;
                    synth.speak(utter);
                }}

                document.getElementById("play_en").onclick = function() {{ speak(enText, "en"); }};
                document.getElementById("play_ne").onclick = function() {{ speak(neText, "ne"); }};
                document.getElementById("stop_tts").onclick = function() {{ synth.cancel(); }};

                if (synth.onvoiceschanged !== undefined) {{
                    synth.onvoiceschanged = function() {{ synth.getVoices(); }};
                }}
            }} catch (e) {{
                console.error(e);
            }}
        }})();
        </script>
    </div>
    """
    st.components.v1.html(tts_html, height=height)


# -------------------------
# Charts
# -------------------------
def _mini_gauge(title: str, val: float) -> go.Figure:
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=float(val),
            number={"suffix": " / 100"},
            gauge={"axis": {"range": [0, 100]}},
            title={"text": title},
        )
    )
    fig.update_layout(margin=dict(l=8, r=8, t=40, b=8), height=240)
    return fig


def _overall_gauge(val: float) -> go.Figure:
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=float(val),
            number={"suffix": " / 100"},
            gauge={
                "axis": {"range": [0, 100]},
                "steps": [{"range": [0, 30]}, {"range": [30, 60]}, {"range": [60, 100]}],
                "threshold": {"line": {"width": 4}, "value": float(val)},
            },
            title={"text": "Overall credibility score"},
        )
    )
    fig.update_layout(margin=dict(l=10, r=10, t=40, b=10), height=280)
    return fig


# -------------------------
# SERPER search (web evidence + fallback)
# -------------------------
def serper_search(query: str, limit: int = 10) -> List[Dict]:
    api_key = os.getenv("SERPER_API_KEY")
    if not api_key:
        return []

    url = "https://google.serper.dev/search"
    headers = {"X-API-KEY": api_key, "Content-Type": "application/json"}
    payload = {"q": query, "num": min(limit, 20)}

    try:
        r = requests.post(url, headers=headers, json=payload, timeout=12)
        r.raise_for_status()
        data = r.json()
    except Exception:
        return []

    results: List[Dict] = []
    for item in data.get("news", []) or []:
        results.append(
            {
                "title": item.get("title", "Untitled"),
                "description": item.get("snippet", "") or item.get("description", ""),
                "link": item.get("link", ""),
                "source": item.get("source", "Web"),
                "pubDate": item.get("date", "") or "",
            }
        )

    if not results:
        for item in data.get("organic", []) or []:
            results.append(
                {
                    "title": item.get("title", "Untitled"),
                    "description": item.get("snippet", ""),
                    "link": item.get("link", ""),
                    "source": item.get("source", "Web"),
                    "pubDate": "",
                }
            )

    return results[:limit]


def web_evidence_for_title(title: str, limit: int = 10) -> List[Dict]:
    title = (title or "").strip()
    if not title:
        return []
    return serper_search(f'"{title}"', limit=limit)


# -------------------------
# Fact-check (Google → fallback SERPER)
# -------------------------
def extract_key_claims(text: str, max_claims: int = 3) -> List[str]:
    if not text:
        return []
    parts = re.split(r"[।.!?]\s+", text)
    out = []
    for s in parts:
        s = s.strip()
        if not s:
            continue
        words = s.split()
        if 8 <= len(words) <= 28:
            out.append(s)
        if len(out) >= max_claims:
            break
    if not out:
        for s in parts:
            s = s.strip()
            if s:
                out.append(s)
            if len(out) >= max_claims:
                break
    return out[:max_claims]


def serper_factcheck_fallback(claim: str, limit: int = 8) -> List[Dict]:
    claim = (claim or "").strip()
    if not claim:
        return []

    queries = [
        f'"{claim}" fact check',
        f'"{claim}" site:factcheck.org',
        f'"{claim}" site:snopes.com',
        f'"{claim}" site:politifact.com',
        f'"{claim}" site:fullfact.org',
    ]

    seen, results = set(), []
    for q in queries:
        for item in (serper_search(q, limit=limit) or []):
            link = (item.get("link") or "").strip()
            if not link or link in seen:
                continue
            seen.add(link)
            results.append(
                {
                    "text": item.get("title") or "",
                    "reviewer": item.get("source") or "Web",
                    "rating": None,
                    "url": link,
                    "snippet": item.get("description") or "",
                }
            )
            if len(results) >= limit:
                return results
    return results[:limit]


def heuristic_fact_score_from_snippets(items: List[Dict]) -> float:
    if not items:
        return 55.0

    bad_words = ["false", "hoax", "fake", "misleading", "debunk", "refuted", "no evidence", "scam"]
    good_words = ["true", "verified", "accurate", "correct", "confirmed", "fact-checked", "supports"]

    score, hits = 55.0, 0
    for it in items:
        text = f"{it.get('text','')} {it.get('snippet','')}".lower()
        if any(w in text for w in bad_words):
            score -= 12.0
            hits += 1
        if any(w in text for w in good_words):
            score += 8.0
            hits += 1

    score = max(5.0, min(95.0, score))
    return float(round(score, 1)) if hits else 55.0


def smart_fact_check(title: str, content: str, language: str = "ne") -> Dict:
    api_key = os.getenv("GOOGLE_FACT_CHECK_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    queries: List[str] = []
    if title:
        queries.append(title)
    queries.extend(extract_key_claims(content or title, max_claims=3))

    seen = set()
    queries = [q.strip() for q in queries if q and q.strip() and not (q in seen or seen.add(q))]
    if not queries:
        return {"status": "no_results", "reason": "No usable claims found.", "queries_used": [], "claims": [], "score": 55.0}

    if not api_key:
        fb = serper_factcheck_fallback(queries[0], limit=8)
        return {
            "status": "fallback_web",
            "reason": "Google Fact Check key not configured. Using SERPER fallback.",
            "queries_used": [queries[0]],
            "claims": fb,
            "score": heuristic_fact_score_from_snippets(fb),
        }

    FACTCHECK_API = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
    all_claims, used = [], []

    for q in queries[:2]:
        q_en = q
        if translation_available():
            try:
                q_en = translate_text(q, "en", normalize_lang_code(language, default="auto"))
            except Exception:
                q_en = q

        q_en = " ".join(q_en.split()[:14]).strip()
        if not q_en:
            continue

        try:
            params = {"key": api_key, "query": q_en, "languageCode": "en", "pageSize": 8}
            r = requests.get(FACTCHECK_API, params=params, timeout=12)

            # blocked → fallback
            if r.status_code in (401, 403):
                fb = serper_factcheck_fallback(q_en, limit=8)
                if fb:
                    used.append(q_en)
                    all_claims.extend(fb)
                continue

            r.raise_for_status()
            data = r.json()

            # empty → fallback
            if not data.get("claims"):
                fb = serper_factcheck_fallback(q_en, limit=8)
                if fb:
                    used.append(q_en)
                    all_claims.extend(fb)
                continue

            used.append(q_en)
            for c in data.get("claims", []):
                rating = reviewer = url = None
                if c.get("claimReview"):
                    cr = c["claimReview"][0]
                    rating = cr.get("textualRating")
                    reviewer = cr.get("publisher", {}).get("name")
                    url = cr.get("url")

                all_claims.append({"text": c.get("text", ""), "reviewer": reviewer, "rating": rating, "url": url, "snippet": None})

        except Exception:
            fb = serper_factcheck_fallback(q_en, limit=8)
            if fb:
                used.append(q_en)
                all_claims.extend(fb)

    if not all_claims:
        fb = serper_factcheck_fallback(queries[0], limit=8)
        return {
            "status": "fallback_web" if fb else "no_results",
            "reason": "No fact-check results found.",
            "queries_used": [queries[0]],
            "claims": fb,
            "score": heuristic_fact_score_from_snippets(fb),
        }

    def rating_to_score(rating: Optional[str]) -> float:
        if not rating:
            return 60.0
        r = rating.lower()
        if "true" in r and "mostly" not in r and "half" not in r:
            return 92.0
        if "mostly true" in r or "rather true" in r:
            return 82.0
        if "half true" in r or "partly true" in r or "mixed" in r:
            return 60.0
        if "misleading" in r or "partly false" in r:
            return 40.0
        if "false" in r:
            return 18.0
        return 55.0

    scores = [rating_to_score(c.get("rating")) for c in all_claims]
    score = float(round(sum(scores) / max(len(scores), 1), 1))
    return {"status": "ok", "reason": "", "queries_used": used, "claims": all_claims, "score": score}


# -------------------------
# PDF report (Nepali Unicode font from assets/)
# -------------------------
def _register_pdf_fonts() -> str:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    # your actual font location:
    font_path = os.path.join(base_dir, "assets", "NotoSansDevanagari-Regular.ttf")

    try:
        if os.path.exists(font_path):
            pdfmetrics.registerFont(TTFont("NotoDeva", font_path))
            return "NotoDeva"
    except Exception:
        pass

    return "Helvetica"


def build_pdf_report_bytes(analysis: dict) -> bytes:
    font_name = _register_pdf_fonts()
    styles = getSampleStyleSheet()

    body = ParagraphStyle("Body", parent=styles["BodyText"], fontName=font_name, fontSize=10.5, leading=14, spaceAfter=6)
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontName=font_name, fontSize=16, leading=20, spaceAfter=10)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontName=font_name, fontSize=12.5, leading=16, spaceBefore=8, spaceAfter=6)
    small = ParagraphStyle("Small", parent=styles["BodyText"], fontName=font_name, fontSize=9.5, leading=12, textColor=colors.grey, spaceAfter=4)

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title="NewsVeritas Report",
    )

    article = analysis.get("article") or {}
    cred = analysis.get("credibility") or {}
    fc = analysis.get("fact_check") or {}
    related = _dedupe_by_url(analysis.get("related") or [])
    web_ev = _dedupe_by_url(analysis.get("web_evidence") or [])

    comps = (cred.get("components") or {})
    label = cred.get("label") or "Needs manual review"

    summary = (analysis.get("summary") or "").strip()
    lang = article.get("language") or "auto"
    variants = build_summary_variants(summary, lang)

    story = []
    story.append(Paragraph("NewsVeritas – AI Credibility Report", h1))

    meta_lines = [
        f"<b>URL:</b> {html.escape(analysis.get('url',''))}",
        f"<b>Title:</b> {html.escape(article.get('title','') or '')}",
        f"<b>Domain:</b> {html.escape(article.get('source_domain','') or 'Unknown')}",
        f"<b>Publish date:</b> {html.escape(str(article.get('publish_date') or 'Unknown'))}",
        f"<b>Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    ]
    for m in meta_lines:
        story.append(Paragraph(m, small))

    story.append(Spacer(1, 8))
    story.append(Paragraph("Scores", h2))

    score_table = Table(
        [
            ["Overall label", label],
            ["Fact-check score", str(comps.get("fact_check", ""))],
            ["Cross-source score", str(comps.get("cross_source", ""))],
            ["Bias health score", str(comps.get("bias_health", ""))],
        ],
        colWidths=[5.0 * cm, 11.0 * cm],
    )
    score_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.black),
                ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.grey),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(score_table)

    story.append(Spacer(1, 10))
    story.append(Paragraph("Executive summary (Nepali)", h2))
    story.append(Paragraph(html.escape(variants.get("ne", "")).replace("\n", "<br/>") or "Not available.", body))

    story.append(Paragraph("Executive summary (English)", h2))
    story.append(Paragraph(html.escape(variants.get("en", "")).replace("\n", "<br/>") or "Not available.", body))

    story.append(Paragraph("Fact-check results", h2))
    claims = fc.get("claims") or []
    if not claims:
        story.append(Paragraph("No fact-check results returned.", body))
    else:
        rows = [["Claim / Result", "Source"]]
        for c in claims[:10]:
            txt = html.escape((c.get("text") or "").strip())
            reviewer = html.escape((c.get("reviewer") or "").strip())
            rating = html.escape((c.get("rating") or "").strip())
            url = html.escape((c.get("url") or "").strip())

            left = txt
            if reviewer:
                left += f"<br/><b>Reviewer:</b> {reviewer}"
            if rating:
                left += f"<br/><b>Rating:</b> {rating}"

            rows.append([Paragraph(left, body), Paragraph(url, body)])

        t = Table(rows, colWidths=[11.0 * cm, 5.0 * cm])
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                    ("BOX", (0, 0), (-1, -1), 0.6, colors.black),
                    ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("FONTNAME", (0, 0), (-1, -1), font_name),
                ]
            )
        )
        story.append(t)

    story.append(Spacer(1, 8))
    story.append(Paragraph("Evidence (local similar articles)", h2))
    if not related:
        story.append(Paragraph("No local evidence found yet (vector DB may be empty).", body))
    else:
        for i, item in enumerate(related[:12], 1):
            meta = item.get("metadata") or {}
            url = meta.get("url") or ""
            story.append(Paragraph(f"<b>{i}.</b> {html.escape(item.get('title','Untitled'))}", body))
            if url:
                story.append(Paragraph(html.escape(url), small))
            snippet = (item.get("snippet") or "").strip()
            if snippet:
                story.append(Paragraph(html.escape(snippet), body))

    story.append(Paragraph("Evidence (web corroboration)", h2))
    if not web_ev:
        story.append(Paragraph("No web corroboration results found.", body))
    else:
        for i, it in enumerate(web_ev[:12], 1):
            story.append(Paragraph(f"<b>{i}.</b> {html.escape(it.get('title','Untitled'))}", body))
            if it.get("link"):
                story.append(Paragraph(html.escape(it["link"]), small))
            if it.get("description"):
                story.append(Paragraph(html.escape(it["description"]), body))

    doc.build(story)
    return buf.getvalue()


# -------------------------
# Pages
# -------------------------
def render_dashboard():
    st.markdown("## 🔍 Verify News Credibility")
    st.caption("Paste a news URL → scan → get summary, credibility score, evidence, and fact-check results.")

    with st.container(border=True):
        col1, col2, col3 = st.columns([6, 1.5, 1.5])
        with col1:
            url = st.text_input("Article URL", value=st.session_state.analysis_url, placeholder="https://...")
        with col2:
            analyze = st.button("Scan", type="primary", use_container_width=True)
        with col3:
            if st.button("Clear", use_container_width=True):
                st.session_state.analysis = None
                st.session_state.analysis_url = ""
                st.rerun()

    if analyze and url:
        article = extract_article_text(url)
        content = normalize_unicode(article.get("text") or "")

        if not content:
            st.error("❌ Could not extract article content. Please check the URL.")
        else:
            cached = cache_get(url)
            if cached:
                st.session_state.analysis = cached
                st.session_state.analysis_url = url
            else:
                with st.spinner("Summarizing…"):
                    summary = summarize_article(content, language_hint=article.get("language", "ne"))
                    summary = normalize_unicode(summary)

                with st.spinner("Searching similar articles (local)…"):
                    related_docs = get_similar_articles(content, k=10) or []

                with st.spinner("Scoring credibility…"):
                    lang = article.get("language", "ne")
                    bias_result = analyze_bias(content, lang)
                    fact_check = smart_fact_check(article.get("title"), content, lang)
                    cross_support = evaluate_cross_source_support(related_docs)
                    credibility = build_credibility_assessment(bias_result, cross_support, fact_check)

                related_info: List[Dict] = []
                for doc in related_docs:
                    meta = getattr(doc, "metadata", {}) or {}
                    snippet = (getattr(doc, "page_content", "") or "")[:320]
                    related_info.append(
                        {
                            "title": meta.get("title") or "Unknown title",
                            "domain": meta.get("source_domain") or "Unknown",
                            "metadata": meta,
                            "snippet": normalize_unicode(snippet),
                        }
                    )

                with st.spinner("Finding corroborating sources (web)…"):
                    web_ev = web_evidence_for_title(article.get("title") or "", limit=10)

                analysis_record: Dict = {
                    "url": url,
                    "article": article,
                    "content": content,
                    "summary": summary,
                    "bias_result": bias_result,
                    "fact_check": fact_check,
                    "cross_support": cross_support,
                    "credibility": credibility,
                    "related": _dedupe_by_url(related_info),
                    "web_evidence": _dedupe_by_url(web_ev),
                }

                cache_set(url, analysis_record)
                st.session_state.analysis = analysis_record
                st.session_state.analysis_url = url

                meta = {
                    "url": url,
                    "language": article.get("language"),
                    "source_domain": article.get("source_domain"),
                    "source_score": estimate_source_reliability(article.get("source_domain")),
                    "publish_date": article.get("publish_date"),
                }
                add_to_db(article.get("title", url), content, meta)

    if st.session_state.analysis:
        show_article_analysis(st.session_state.analysis)

        with st.container(border=True):
            st.subheader("📄 Report downloads")
            c1, c2 = st.columns(2)
            with c1:
                pdf_bytes = build_pdf_report_bytes(st.session_state.analysis)
                st.download_button(
                    "⬇️ Download PDF report",
                    data=pdf_bytes,
                    file_name="newsveritas_report.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                )
            with c2:
                raw = json.dumps(st.session_state.analysis, ensure_ascii=False, indent=2).encode("utf-8")
                st.download_button(
                    "⬇️ Download raw JSON",
                    data=raw,
                    file_name="newsveritas_report.json",
                    mime="application/json",
                    use_container_width=True,
                )


def fetch_news(api_key: str, country: str = "np", language: str = "ne", limit: int = 10) -> List[Dict]:
    if not api_key:
        return []
    try:
        url = "https://newsdata.io/api/1/news"
        params = {"apikey": api_key, "country": country, "language": language, "category": "top", "size": limit}
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if data.get("status") != "success":
            return []
        out = []
        for a in data.get("results", []):
            out.append(
                {
                    "title": a.get("title") or "",
                    "description": a.get("description") or "",
                    "link": a.get("link") or "",
                    "source": a.get("source_id") or "Unknown",
                    "pubDate": a.get("pubDate") or "",
                }
            )
        return out
    except Exception:
        return []


def render_news_page():
    st.header("📰 Latest news")
    api_key = st.session_state.news_api_key

    if not api_key:
        st.warning("NEWSDATA_API_KEY not set. Showing web headlines via SERPER.")
        web_news = serper_search("latest news Nepal", limit=10) or serper_search("latest news", limit=10)
        for art in web_news:
            with st.container(border=True):
                st.markdown(f"### {art.get('title','')}")
                if art.get("link"):
                    st.write(art["link"])
                if art.get("description"):
                    st.write(art["description"])
        return

    if not st.session_state.news_articles:
        with st.spinner("Loading latest news…"):
            st.session_state.news_articles = fetch_news(api_key, country="np", language="ne", limit=10)

    for a in st.session_state.news_articles:
        with st.container(border=True):
            st.markdown(f"### {a.get('title','')}")
            st.caption(f"{a.get('source','Unknown')} · {a.get('pubDate','')[:10]}")
            if a.get("description"):
                st.write(a["description"][:350])
            if a.get("link"):
                st.write(a["link"])

    if st.button("🔄 Refresh news", use_container_width=True):
        st.session_state.news_articles = []
        st.rerun()


def show_article_analysis(analysis: Dict):
    article = analysis.get("article") or {}
    summary = analysis.get("summary") or ""
    fact_check = analysis.get("fact_check") or {}
    credibility = analysis.get("credibility") or {}
    related_list = _dedupe_by_url(analysis.get("related") or [])
    web_ev = _dedupe_by_url(analysis.get("web_evidence") or [])

    components = credibility.get("components") or {}
    fc = float(components.get("fact_check", 0.0))
    cs = float(components.get("cross_source", 0.0))
    bh = float(components.get("bias_health", 0.0))

    weights = st.session_state.weights
    score_pct = fc * weights["fact"] + cs * weights["cross"] + bh * weights["bias"]
    score_pct = max(0.0, min(100.0, round(score_pct, 1)))
    label = credibility.get("label") or label_from_score(score_pct)

    st.divider()

    topL, topR = st.columns([3, 2], gap="large")
    with topL:
        st.markdown("## 📌 Article credibility assessment")
        st.caption(f"Domain: {article.get('source_domain') or 'Unknown'} · Publish date: {article.get('publish_date') or 'N/A'}")

    with topR:
        with st.container(border=True):
            st.metric("Overall credibility score", f"{score_pct:.1f} / 100", label)
            dom = article.get("source_domain") or "Unknown"
            src = estimate_source_reliability(dom) or 0.5
            st.metric("Source trust", f"{src*100:.1f} / 100", reliability_label(src))

    tabs = st.tabs(["📝 Summary", "📊 Score breakdown", "🔗 Evidence", "🕵️ Fact-check"])

    with tabs[0]:
        variants = build_summary_variants(summary, article.get("language") or "auto")
        sL, sR = st.columns([3, 2], gap="large")
        with sL:
            with st.container(border=True):
                st.subheader("Executive summary")
                t1, t2 = st.tabs(["नेपाली", "English"])
                with t1:
                    # Show Nepali version, fallback to English if Nepali not available
                    ne_text = variants.get("ne", "") or variants.get("en", "")
                    _render_multiline(ne_text)
                with t2:
                    # Show English version, fallback to Nepali if English not available
                    en_text = variants.get("en", "") or variants.get("ne", "")
                    # Check if English text is actually different from Nepali
                    ne_text = variants.get("ne", "") or variants.get("en", "")
                    has_devanagari = bool(re.search(r"[\u0900-\u097F]", en_text))
                    
                    # Check if API key is configured using centralized helper
                    api_key_check = ""
                    try:
                        from env_helper import get_gemini_api_key, ensure_env_loaded
                        # Force reload .env to get latest values
                        ensure_env_loaded()
                        api_key_check = get_gemini_api_key()
                    except ImportError:
                        # Fallback: try direct access with reload
                        import os
                        from dotenv import load_dotenv
                        from pathlib import Path
                        # Try multiple .env locations
                        for env_path in [Path(".env"), Path(__file__).parent.parent / ".env", Path.cwd() / ".env"]:
                            if env_path.exists():
                                load_dotenv(override=True, dotenv_path=env_path)
                                break
                        else:
                            load_dotenv(override=True)
                        api_key_check = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
                        if api_key_check:
                            api_key_check = api_key_check.strip()
                            # Remove quotes
                            if (api_key_check.startswith('"') and api_key_check.endswith('"')) or (api_key_check.startswith("'") and api_key_check.endswith("'")):
                                api_key_check = api_key_check[1:-1].strip()
                    except Exception:
                        # Last resort: direct os.getenv
                        import os
                        api_key_check = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
                        if api_key_check:
                            api_key_check = api_key_check.strip()
                    
                    # Only show error if we're absolutely sure the key is missing
                    if not api_key_check:
                        # Use diagnostic function for better information
                        try:
                            from env_helper import diagnose_api_key, test_api_key
                            has_key, message, details = diagnose_api_key()
                            is_valid, test_msg = test_api_key()
                            
                            # Only show error if key is truly missing
                            if not has_key or not is_valid:
                                st.error("❌ GEMINI_API_KEY not configured. Please set it in your .env file to enable translation.")
                                st.info("💡 Get your API key from: https://aistudio.google.com/app/apikeys")
                                
                                if details["env_file_exists"]:
                                    st.warning(f"⚠️ {message}")
                                    st.code("1. The .env file is in the project root directory\n2. It contains: GEMINI_API_KEY=your_key_here\n3. No quotes around the key value\n4. Restart Streamlit after adding the key", language=None)
                                    
                                    # Check if key exists in file
                                    try:
                                        from pathlib import Path
                                        env_path = Path(details["env_file_path"])
                                        with open(env_path, 'r', encoding='utf-8') as f:
                                            content = f.read()
                                            content_upper = content.upper()
                                            has_gemini = 'GEMINI_API_KEY' in content_upper or 'GOOGLE_API_KEY' in content_upper
                                            if has_gemini:
                                                # Show the line (masked) to help debug
                                                for line in content.split('\n'):
                                                    if 'GEMINI_API_KEY' in line.upper() or 'GOOGLE_API_KEY' in line.upper():
                                                        # Mask the key value
                                                        if '=' in line:
                                                            var_name, key_val = line.split('=', 1)
                                                            masked = key_val.strip()[:8] + "..." if len(key_val.strip()) > 8 else key_val.strip()
                                                            st.info(f"ℹ️ Found in .env: {var_name.strip()}={masked}")
                                                        break
                                                st.warning("⚠️ Key found in .env but not loaded. Please **restart Streamlit** to reload environment variables.")
                                                st.button("🔄 Restart Required", help="Stop the app (Ctrl+C) and run: python -m streamlit run app.py", disabled=True)
                                            else:
                                                st.error("❌ GEMINI_API_KEY not found in .env file. Please add: GEMINI_API_KEY=your_key_here")
                                    except Exception as e:
                                        st.error(f"Error reading .env file: {str(e)[:50]}")
                                else:
                                    st.warning("⚠️ .env file not found in project root. Please create it with:")
                                    st.code("GEMINI_API_KEY=your_key_here", language=None)
                            else:
                                # Key exists but might not be working - show info instead of error
                                st.info(f"ℹ️ {test_msg}")
                        except ImportError:
                            # Fallback if env_helper not available
                            st.error("❌ GEMINI_API_KEY not configured. Please set it in your .env file to enable translation.")
                            from pathlib import Path
                            env_file = Path(".env")
                            if env_file.exists():
                                st.warning("⚠️ .env file exists but GEMINI_API_KEY not found. Please check the file format.")
                            else:
                                st.warning("⚠️ .env file not found. Please create it with: GEMINI_API_KEY=your_key_here")
                    elif en_text == ne_text and has_devanagari:
                        # English translation failed - still showing Nepali
                        # Check if it's a rate limit issue by looking at sidebar messages
                        st.warning("⚠️ English translation is not available. The text is displayed in the original language.")
                        st.info("💡 Check the sidebar for error details. If you see a rate limit error, please wait a few minutes and refresh the page.")
                    
                    _render_multiline(en_text)
        with sR:
            with st.container(border=True):
                st.subheader("🔊 Voice summary")
                _tts_box("Listen", variants.get("en",""), variants.get("ne",""), height=240)

    with tabs[1]:
        left, right = st.columns([3, 2], gap="large")
        with left:
            st.plotly_chart(_overall_gauge(score_pct), use_container_width=True)

            cA, cB, cC = st.columns(3)
            with cA:
                st.plotly_chart(_mini_gauge("Fact-check", fc), use_container_width=True)
            with cB:
                st.plotly_chart(_mini_gauge("Cross-source", cs), use_container_width=True)
            with cC:
                st.plotly_chart(_mini_gauge("Bias health", bh), use_container_width=True)

            df = pd.DataFrame(
                [
                    {"Component": "Fact-check", "Score": fc, "Weight": weights["fact"], "Contribution": fc * weights["fact"]},
                    {"Component": "Cross-source", "Score": cs, "Weight": weights["cross"], "Contribution": cs * weights["cross"]},
                    {"Component": "Bias health", "Score": bh, "Weight": weights["bias"], "Contribution": bh * weights["bias"]},
                ]
            )

            bar = go.Figure()
            bar.add_trace(go.Bar(x=df["Component"], y=df["Contribution"], text=df["Contribution"].round(1), textposition="auto"))
            bar.update_layout(yaxis_title="Contribution", height=380, margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(bar, use_container_width=True)

            st.subheader("Breakdown table")
            st.dataframe(
                df.assign(
                    Weight=(df["Weight"] * 100).round(0).astype(int).astype(str) + "%",
                    Score=df["Score"].round(1),
                    Contribution=df["Contribution"].round(1),
                )[["Component", "Score", "Weight", "Contribution"]],
                use_container_width=True,
            )

        with right:
            with st.container(border=True):
                st.subheader("🔊 Voice explanation")
                voice_en = (
                    f"Overall credibility score is {score_pct:.1f} out of 100. "
                    f"Fact-check score is {fc:.1f}, cross-source score is {cs:.1f}, and bias health score is {bh:.1f}. "
                    f"Weights are {int(weights['fact']*100)} percent fact-check, {int(weights['cross']*100)} percent cross-source, "
                    f"and {int(weights['bias']*100)} percent bias health."
                )
                voice_ne = (
                    f"समग्र विश्वसनीयता स्कोर {score_pct:.1f} मध्ये १०० हो। "
                    f"फ्याक्ट–चेक {fc:.1f}, अन्य स्रोतसँग मिलान {cs:.1f}, र पूर्वाग्रह स्वास्थ्य {bh:.1f} छ। "
                    f"वजनहरू: फ्याक्ट–चेक {int(weights['fact']*100)}%, अन्य स्रोतसँग मिलान {int(weights['cross']*100)}%, "
                    f"पूर्वाग्रह स्वास्थ्य {int(weights['bias']*100)}%।"
                )
                _tts_box("Score explanation", voice_en, voice_ne, height=260)

    with tabs[2]:
        st.caption(f"Local evidence: {len(related_list)} · Web evidence: {len(web_ev)}")
        c1, c2 = st.columns(2, gap="large")

        with c1:
            st.subheader("Local evidence (vector DB)")
            if not related_list:
                st.warning("No local evidence yet. Scan more articles to build your local database.")
            else:
                for i, item in enumerate(related_list[:12], start=1):
                    meta = item.get("metadata") or {}
                    url = meta.get("url") or ""
                    with st.expander(f"{i}. {item.get('title','Untitled')} — {item.get('domain','Unknown')}", expanded=(i <= 2)):
                        if url:
                            st.write(url)
                        if item.get("snippet"):
                            st.write(item["snippet"])

        with c2:
            st.subheader("Web corroboration (SERPER)")
            if not web_ev:
                st.info("No web corroboration results found.")
            else:
                for i, it in enumerate(web_ev[:12], 1):
                    with st.expander(f"{i}. {it.get('title','Untitled')}", expanded=(i <= 2)):
                        if it.get("link"):
                            st.write(it["link"])
                        if it.get("source") or it.get("pubDate"):
                            st.caption(f"{it.get('source','Web')} · {it.get('pubDate','')}")
                        if it.get("description"):
                            st.write(it["description"])

    with tabs[3]:
        claims = fact_check.get("claims") or []
        st.caption(f"Items: {len(claims)} · Mode: {fact_check.get('status','')}")
        if not claims:
            st.info("No fact-check results available.")
        else:
            for i, c in enumerate(claims[:12], 1):
                txt = (c.get("text") or "").strip()
                reviewer = (c.get("reviewer") or "").strip()
                rating = (c.get("rating") or "").strip()
                url = (c.get("url") or "").strip()
                snippet = (c.get("snippet") or "").strip()

                with st.expander(f"{i}. {txt[:160] or 'Claim'}", expanded=(i <= 2)):
                    if reviewer:
                        st.write(f"**Reviewer:** {reviewer}")
                    if rating:
                        st.write(f"**Rating:** {rating}")
                    if url:
                        st.write(url)
                    if snippet:
                        st.write(snippet)


def render_user_settings():
    from auth import update_profile, change_password
    user = st.session_state.get("user") or {}
    if not user:
        st.warning("Not logged in.")
        return

    st.header("⚙️ Account settings")

    with st.container(border=True):
        st.subheader("Profile")
        new_name = st.text_input("Display name", value=user.get("display_name", "User"))
        new_email = st.text_input("Email", value=user.get("email", ""))

        if st.button("Save profile", type="primary"):
            res = update_profile(user["id"], new_email=new_email, new_display_name=new_name)
            if not res.get("ok"):
                st.error(res.get("error", "Update failed."))
            else:
                st.session_state.user = res["user"]
                st.success("Profile updated.")

    with st.container(border=True):
        st.subheader("Security")
        cur = st.text_input("Current password", type="password")
        newp = st.text_input("New password", type="password")
        newp2 = st.text_input("Confirm new password", type="password")

        if st.button("Change password"):
            if newp != newp2:
                st.error("New passwords do not match.")
            else:
                res = change_password(user["id"], current_password=cur, new_password=newp)
                if not res.get("ok"):
                    st.error(res.get("error", "Password change failed."))
                else:
                    st.success("Password changed.")


def render_settings_panel():
    with st.expander("⚙️ App settings", expanded=True):
        st.markdown(
            """
            Configure in `.env` and restart:
            - `GEMINI_API_KEY` / `GOOGLE_API_KEY`
            - `NEWSDATA_API_KEY`
            - `GOOGLE_FACT_CHECK_API_KEY`
            - `DATABASE_URL`
            - `SERPER_API_KEY`
            """,
            unsafe_allow_html=True,
        )
        st.divider()
        st.markdown("### 🔧 Scoring weights")
        w = st.session_state.weights
        wf = st.slider("Fact-check weight (%)", 0, 100, int(w["fact"] * 100))
        wc = st.slider("Cross-source weight (%)", 0, 100, int(w["cross"] * 100))
        wb = st.slider("Bias health weight (%)", 0, 100, int(w["bias"] * 100))
        total = max(wf + wc + wb, 1)
        st.session_state.weights = {"fact": wf / total, "cross": wc / total, "bias": wb / total}


def render_app_pages():
    render_navbar()

    # global CSS for readability
    st.markdown("""
    <style>
      .stMarkdown, .stText { line-height: 1.7; }
      section[data-testid="stSidebar"] .stRadio > div { gap: 0.35rem; }
    </style>
    """, unsafe_allow_html=True)

    st.divider()
    view = st.session_state.get("current_view", "dashboard")

    if view == "dashboard":
        render_dashboard()
    elif view == "news":
        render_news_page()
    elif view == "settings":
        render_user_settings()
        st.divider()
        render_settings_panel()
    else:
        st.session_state.current_view = "dashboard"
        st.rerun()
