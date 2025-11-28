import os
from typing import Dict, List, Any
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv
import google.generativeai as genai

load_dotenv()
genai.configure(api_key=os.getenv("GOOGLE_API_KEY"))

FACT_CHECK_ENDPOINT = (
    "https://factchecktools.googleapis.com/v1alpha1/claims:search"
)

TRUSTED_SOURCE_SCORES = {
    "kathmandupost.com": 0.9,
    "thehimalayantimes.com": 0.88,
    "setopati.com": 0.85,
    "onlinekhabar.com": 0.82,
    "bbc.com": 0.92,
    "reuters.com": 0.95,
    "apnews.com": 0.93,
    "aljazeera.com": 0.88,
}

SENSATIONAL_KEYWORDS = {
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

BIAS_KEYWORDS = {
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

FACT_RATING_MAP = {
    "True": 1.0,
    "Mostly True": 0.85,
    "Half True": 0.55,
    "Half true": 0.55,
    "Unproven": 0.4,
    "False": 0.1,
    "Mostly False": 0.2,
    "Pants on Fire": 0.0,
}


def _lang_bucket(language: str) -> str:
    if language and language.lower().startswith("ne"):
        return "ne"
    return "en"


def estimate_source_reliability(domain: str) -> float:
    if not domain:
        return 0.5
    domain = domain.lower()
    for known, score in TRUSTED_SOURCE_SCORES.items():
        if known in domain:
            return score
    return 0.55  # neutral default


def analyze_bias(text: str, language: str) -> Dict[str, Any]:
    lang = _lang_bucket(language)
    lower_text = text.lower()

    sensational_hits = [
        kw for kw in SENSATIONAL_KEYWORDS[lang] if kw.lower() in lower_text
    ]
    bias_hits = [
        kw for kw in BIAS_KEYWORDS[lang] if kw.lower() in lower_text
    ]

    sensational_score = min(len(sensational_hits) / 5.0, 1.0)
    bias_score = min(len(bias_hits) / 6.0, 1.0)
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
        "bias_ratio": combined,
        "label": label,
        "sensational_terms": sensational_hits,
        "bias_terms": bias_hits,
    }


def evaluate_cross_source_support(similar_articles: List[Any]) -> Dict[str, Any]:
    if not similar_articles:
        return {
            "score": 0.45,
            "label": "Not enough supporting sources",
            "trusted_sources": [],
        }

    scores = []
    trusted_sources = []
    for doc in similar_articles:
        metadata = doc.metadata or {}
        domain = metadata.get("source_domain") or urlparse(
            metadata.get("url", "")
        ).netloc
        score = metadata.get("source_score") or estimate_source_reliability(domain)
        scores.append(score)
        if score >= 0.75:
            trusted_sources.append(metadata.get("title", domain))

    avg_score = sum(scores) / len(scores)

    if avg_score >= 0.8:
        label = "Widely corroborated"
    elif avg_score >= 0.6:
        label = "Some corroboration"
    else:
        label = "Weak corroboration"

    return {
        "score": avg_score,
        "label": label,
        "trusted_sources": trusted_sources,
    }


def run_fact_check(query: str, language: str) -> Dict[str, Any]:
    api_key = os.getenv("GOOGLE_FACT_CHECK_API_KEY")
    if not api_key or not query:
        return {
            "score": 0.5,
            "status": "skipped",
            "reason": "No API key configured",
            "claims": [],
        }

    params = {
        "query": query[:200],
        "languageCode": language if language != "unknown" else "en",
        "pageSize": 5,
        "key": api_key,
    }

    try:
        response = requests.get(
            FACT_CHECK_ENDPOINT, params=params, timeout=10
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        return {
            "score": 0.4,
            "status": "error",
            "reason": str(exc),
            "claims": [],
        }

    data = response.json()
    claims = []
    scores = []

    for claim in data.get("claims", []):
        review = (claim.get("claimReview") or [{}])[0]
        textual_rating = review.get("textualRating", "Unproven")
        numeric = FACT_RATING_MAP.get(textual_rating, 0.4)
        scores.append(numeric)

        claims.append(
            {
                "text": claim.get("text"),
                "claimant": claim.get("claimant"),
                "reviewer": review.get("publisher", {}).get("name"),
                "rating": textual_rating,
                "url": review.get("url"),
            }
        )

    if not scores:
        fact_score = 0.55
        status = "no_results"
    else:
        fact_score = sum(scores) / len(scores)
        status = "ok"

    return {
        "score": fact_score,
        "status": status,
        "claims": claims,
    }


def build_credibility_assessment(
    bias_result: Dict[str, Any],
    cross_source: Dict[str, Any],
    fact_check: Dict[str, Any],
) -> Dict[str, Any]:
    bias_penalty = 1 - bias_result["bias_ratio"]
    overall = (
        fact_check["score"] * 0.45
        + cross_source["score"] * 0.35
        + bias_penalty * 0.20
    )
    overall_pct = round(overall * 100, 2)

    if overall_pct >= 80:
        label = "Likely credible"
    elif overall_pct >= 60:
        label = "Needs manual review"
    elif overall_pct >= 40:
        label = "Potentially misleading"
    else:
        label = "High risk / Low credibility"

    return {
        "overall_score": overall_pct,
        "label": label,
        "components": {
            "fact_check": fact_check["score"] * 100,
            "cross_source": cross_source["score"] * 100,
            "bias_health": bias_penalty * 100,
        },
    }

