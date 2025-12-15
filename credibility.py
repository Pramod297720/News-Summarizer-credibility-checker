import os
from typing import Dict, List, Any, Optional
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

# Load .env file for local development (safe no-op in prod)
load_dotenv()

# ---------------------------------------------------------------------------
# CONFIG & CONSTANTS
# ---------------------------------------------------------------------------

FACT_CHECK_ENDPOINT = "https://factchecktools.googleapis.com/v1alpha1/claims:search"

# Approximate reliability scores for some well-known outlets.
# 1.0 = very high trust, 0.0 = no trust.
TRUSTED_SOURCE_SCORES: Dict[str, float] = {
    "kathmandupost.com": 0.9,
    "thehimalayantimes.com": 0.88,
    "setopati.com": 0.85,
    "onlinekhabar.com": 0.82,
    "bbc.com": 0.92,
    "reuters.com": 0.95,
    "apnews.com": 0.93,
    "aljazeera.com": 0.88,
}

# Language-specific lists of words that often signal emotional / sensational style.
SENSATIONAL_KEYWORDS: Dict[str, List[str]] = {
    "en": [
        "shocking",
        "breaking",
        "exposed",
        "you won't believe",
        "secret",
        "viral",
        "fake",
        "kill",
    ],
    "ne": [
        "चर्को",
        "तत्काल",
        "बिस्फोट",
        "रहस्य",
        "आश्चर्यजनक",
        "हत्या",
        "प्रकाशित",
        "खुलासा",
    ],
}

# Words that often indicate strong bias or certainty.
BIAS_KEYWORDS: Dict[str, List[str]] = {
    "en": [
        "always",
        "never",
        "clearly",
        "obviously",
        "must",
        "agenda",
        "propaganda",
    ],
    "ne": [
        "निश्चित",
        "अवश्य",
        "सधैं",
        "कदापि",
        "एजेंडा",
        "प्रचार",
    ],
}

# Map fact-check textual ratings to numeric scores (0–100).
# These are heuristic but consistent.
FACT_RATING_MAP: Dict[str, float] = {
    # Strongly supported
    "true": 95.0,
    "mostly true": 85.0,
    "rather true": 85.0,
    # Mixed / partial
    "half true": 60.0,
    "partly true": 60.0,
    "partly false": 40.0,
    "mixed": 55.0,
    # Weak / wrong
    "misleading": 35.0,
    "false": 15.0,
    "mostly false": 25.0,
    "pants on fire": 5.0,
    # Weak evidence / not established
    "unproven": 55.0,
    "no evidence": 45.0,
}


# ---------------------------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------------------------

def _lang_bucket(language: str) -> str:
    """Return a coarse language bucket ('ne' or 'en') for keyword lists."""
    if language and language.lower().startswith("ne"):
        return "ne"
    return "en"


def estimate_source_reliability(domain: str) -> float:
    """
    Estimate reliability of a news source domain on [0, 1].

    - Known outlets get a pre-defined score.
    - Unknown domains get a neutral default.
    """
    if not domain:
        return 0.5
    domain = domain.lower()
    for known, score in TRUSTED_SOURCE_SCORES.items():
        if known in domain:
            return score
    # Neutral / mixed default when we do not know the outlet
    return 0.55


# ---------------------------------------------------------------------------
# BIAS / TONE ANALYSIS
# ---------------------------------------------------------------------------

def analyze_bias(text: str, language: str) -> Dict[str, Any]:
    """
    Heuristic bias / sensationalism analysis.

    Returns:
        {
            "bias_ratio": float (0–1),
            "label": str,
            "sensational_terms": [str],
            "bias_terms": [str],
        }
    """
    lang = _lang_bucket(language)
    lower_text = (text or "").lower()

    sensational_hits = [
        kw for kw in SENSATIONAL_KEYWORDS.get(lang, []) if kw.lower() in lower_text
    ]
    bias_hits = [
        kw for kw in BIAS_KEYWORDS.get(lang, []) if kw.lower() in lower_text
    ]

    sensational_score = min(len(sensational_hits) / 5.0, 1.0)
    bias_score = min(len(bias_hits) / 6.0, 1.0)
    # Slightly higher weight for sensational language
    combined = (0.6 * sensational_score) + (0.4 * bias_score)

    if combined < 0.2:
        label = "Low bias"
    elif combined < 0.45:
        label = "Moderate bias"
    elif combined < 0.7:
        label = "High bias"
    else:
        label = "Severe bias"

    return {
        "bias_ratio": combined,          # 0–1, higher means more biased
        "label": label,
        "sensational_terms": sensational_hits,
        "bias_terms": bias_hits,
    }


# ---------------------------------------------------------------------------
# CROSS-SOURCE SUPPORT
# ---------------------------------------------------------------------------

def evaluate_cross_source_support(similar_articles: List[Any]) -> Dict[str, Any]:
    """
    Evaluate how strongly other articles support the story.

    Args:
        similar_articles: list of vector-store docs with metadata, including:
            - source_domain
            - url
            - source_score (optional)

    Returns:
        {
            "score": float on [0, 1],
            "label": str,
            "trusted_sources": [str],
        }
    """
    if not similar_articles:
        return {
            "score": 0.45,  # slightly below neutral
            "label": "Not enough supporting sources",
            "trusted_sources": [],
        }

    scores: List[float] = []
    trusted_sources: List[str] = []

    for doc in similar_articles:
        metadata = getattr(doc, "metadata", None) or {}
        domain = metadata.get("source_domain") or urlparse(metadata.get("url", "")).netloc
        score = metadata.get("source_score")
        if score is None:
            score = estimate_source_reliability(domain)

        scores.append(score)
        if score >= 0.75:
            trusted_sources.append(metadata.get("title") or domain)

    if not scores:
        return {
            "score": 0.45,
            "label": "Not enough supporting sources",
            "trusted_sources": [],
        }

    avg_score = sum(scores) / len(scores)

    if avg_score >= 0.8:
        label = "Widely corroborated"
    elif avg_score >= 0.6:
        label = "Some corroboration"
    else:
        label = "Weak corroboration"

    return {
        "score": avg_score,          # 0–1
        "label": label,
        "trusted_sources": trusted_sources,
    }


# ---------------------------------------------------------------------------
# FACT-CHECK INTEGRATION (API)
# ---------------------------------------------------------------------------

def _normalize_rating_to_score(rating: Optional[str]) -> float:
    """
    Convert a textual fact-check rating to a numeric score (0–100).

    Unknown or custom ratings fall back to a mid-range value.
    """
    if not rating:
        return 55.0
    key = rating.strip().lower()
    return FACT_RATING_MAP.get(key, 55.0)


def run_fact_check(query: str, language: str) -> Dict[str, Any]:
    """
    Run a fact-check query using Google's Fact Check Tools API.

    Returns:
        {
            "score": float (0–100),
            "status": "ok" | "no_results" | "error" | "skipped",
            "reason": str,
            "claims": [
                {
                    "text": str,
                    "claimant": str | None,
                    "reviewer": str | None,
                    "rating": str | None,
                    "url": str | None,
                },
                ...
            ],
        }
    """

    # TRY BOTH ENV VARS so you don't get "skipped" if only one is set
    api_key = (
        os.getenv("GOOGLE_FACT_CHECK_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
    )

    if not api_key or not query:
        return {
            "score": 50.0,
            "status": "skipped",
            "reason": "No API key configured or empty query.",
            "claims": [],
        }

    def _call_api(lang_code: Optional[str]) -> Dict[str, Any]:
        params: Dict[str, Any] = {
            "query": query[:200],
            "pageSize": 10,
            "key": api_key,
        }
        # Only include languageCode when explicitly provided; omitting it lets
        # Google search across languages, which can increase hit rate.
        if lang_code:
            params["languageCode"] = lang_code

        try:
            response = requests.get(FACT_CHECK_ENDPOINT, params=params, timeout=10)
            response.raise_for_status()
        except requests.RequestException as exc:
            return {
                "score": 45.0,
                "status": "error",
                "reason": str(exc),
                "claims": [],
            }

        data = response.json()
        claims: List[Dict[str, Any]] = []
        scores: List[float] = []

        for claim in data.get("claims", []):
            review = (claim.get("claimReview") or [{}])[0]
            textual_rating = review.get("textualRating") or "Unproven"
            numeric = _normalize_rating_to_score(textual_rating)
            scores.append(numeric)

            claims.append(
                {
                    "text": claim.get("text") or "",
                    "claimant": claim.get("claimant"),
                    "reviewer": review.get("publisher", {}).get("name"),
                    "rating": textual_rating,
                    "url": review.get("url"),
                }
            )

        if not scores:
            return {
                "score": 55.0,
                "status": "no_results",
                "reason": "No matching fact-checks found.",
                "claims": [],
            }

        fact_score = float(sum(scores) / len(scores))  # 0–100
        return {
            "score": fact_score,
            "status": "ok",
            "reason": "",
            "claims": claims,
        }

    # 1) Try with the detected language (if not unknown)
    primary_lang = language if language and language != "unknown" else None
    result = _call_api(primary_lang)

    # 2) If nothing found and not already English, retry with English to
    # increase hit rate for global claims.
    if result["status"] == "no_results" and primary_lang not in (None, "en"):
        fallback = _call_api("en")
        # Use fallback only if it actually found something
        if fallback["status"] == "ok" and fallback.get("claims"):
            result = fallback

    return result


# ---------------------------------------------------------------------------
# CREDIBILITY AGGREGATION
# ---------------------------------------------------------------------------

def build_credibility_assessment(
    bias_result: Dict[str, Any],
    cross_source: Dict[str, Any],
    fact_check: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Combine fact-check score, cross-source support, and bias into a single
    0–100 credibility score.

    All component scores are normalized to [0, 1] first. If any component is
    accidentally already in 0–100 form, it will be scaled down automatically.

    Returns:
        {
            "overall_score": float (0–100),
            "label": str,
            "components": {
                "fact_check": float (0–100),
                "cross_source": float (0–100),
                "bias_health": float (0–100),
            },
        }
    """

    def _norm01(value: Any, default: float = 0.5) -> float:
        """Normalize a score to [0, 1], accepting either 0–1 or 0–100."""
        try:
            x = float(value)
        except (TypeError, ValueError):
            x = default

        # If it looks like a percentage, scale it down.
        if x > 1.0:
            x = x / 100.0

        # Clamp to [0, 1]
        if x < 0.0:
            x = 0.0
        if x > 1.0:
            x = 1.0
        return x

    # Raw scores from sub-components
    fc_raw = (fact_check or {}).get("score", 50.0)      # can be 0–1 or 0–100
    cs_raw = (cross_source or {}).get("score", 0.45)    # expected 0–1
    bias_ratio_raw = (bias_result or {}).get("bias_ratio", 0.0)  # 0–1

    # Normalize to 0–1
    fc = _norm01(fc_raw, default=0.5)
    cs = _norm01(cs_raw, default=0.45)

    # bias_ratio is already a ratio but we still sanitize it
    try:
        bias_ratio = float(bias_ratio_raw)
    except (TypeError, ValueError):
        bias_ratio = 0.0
    if bias_ratio < 0.0:
        bias_ratio = 0.0
    if bias_ratio > 1.0:
        bias_ratio = 1.0

    # High bias_ratio → more biased → lower health
    bias_health = 1.0 - bias_ratio  # 1 = healthy, 0 = very biased

    # Weights should sum to 1
    w_fact = 0.45
    w_cross = 0.35
    w_bias = 0.20

    overall = fc * w_fact + cs * w_cross + bias_health * w_bias

    # Convert to percentage and clamp hard to [0, 100]
    overall_pct = round(overall * 100.0, 2)
    if overall_pct < 0.0:
        overall_pct = 0.0
    if overall_pct > 100.0:
        overall_pct = 100.0

    # Label mapping
    if overall_pct >= 80:
        label = "Likely credible"
    elif overall_pct >= 60:
        label = "Needs manual review"
    elif overall_pct >= 40:
        label = "Potentially Misleading"
    else:
        label = "High risk / Low credibility"

    return {
        "overall_score": overall_pct,
        "label": label,
        "components": {
            # Export components as 0–100 percentages
            "fact_check": round(fc * 100.0, 2),
            "cross_source": round(cs * 100.0, 2),
            "bias_health": round(bias_health * 100.0, 2),
        },
    }


# ---------------------------------------------------------------------------
# VERDICT MAPPING
# ---------------------------------------------------------------------------

def derive_verdict(cred_assessment: Dict[str, Any], fact_check: Dict[str, Any]) -> Dict[str, Any]:
    """
    Map the credibility assessment and fact-check results into a simple verdict:
    'Likely True', 'Likely False', 'Potentially Misleading', or
    'Needs manual review'.

    Returns:
        {
            "verdict": str,
            "confidence": float (0–100),
            "reason": str,
        }
    """
    # Priority to fact-check results if available
    claims = (fact_check or {}).get("claims") or []
    if claims:
        ratings = [c.get("rating", "Unproven") or "Unproven" for c in claims]
        ratings_lower = [r.lower() for r in ratings]

        has_positive = any(r in ("true", "mostly true", "rather true") for r in ratings_lower)
        has_negative = any(r in ("false", "mostly false", "pants on fire") for r in ratings_lower)

        score = float(cred_assessment.get("overall_score", 50.0))

        if has_positive and not has_negative:
            return {
                "verdict": "Likely True",
                "confidence": round(score, 1),
                "reason": "Fact-check results indicate the claims are supported.",
            }
        if has_negative and not has_positive:
            return {
                "verdict": "Likely False",
                "confidence": round(100.0 - score, 1),
                "reason": "Fact-check results indicate the claims are false or debunked.",
            }

        # Mixed or inconclusive
        return {
            "verdict": "Needs manual review",
            "confidence": round(score, 1),
            "reason": "Fact-check results are mixed or inconclusive; manual review is recommended.",
        }

    # No fact-check results: use the overall score thresholds
    score = float(cred_assessment.get("overall_score", 50.0))
    if score >= 80:
        return {
            "verdict": "Likely True",
            "confidence": round(score, 1),
            "reason": "High credibility score based on cross-source corroboration and low bias.",
        }
    if score >= 60:
        return {
            "verdict": "Needs manual review",
            "confidence": round(score, 1),
            "reason": "Moderate credibility; consider checking the source and facts manually.",
        }
    if score >= 40:
        return {
            "verdict": "Potentially Misleading",
            "confidence": round(score, 1),
            "reason": "Some signals indicate possible misleading content or weak corroboration.",
        }
    return {
        "verdict": "Likely False",
        "confidence": round(score, 1),
        "reason": "Low credibility score; bias and lack of corroboration suggest unreliable reporting.",
    }
