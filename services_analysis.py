import os
from typing import Dict, List

from cache import get as cache_get, set as cache_set
from news_utils import extract_article_text, normalize_unicode
from summarizer import summarize_article
from vector_store import add_to_db, get_similar_articles

from credibility import (
    analyze_bias,
    build_credibility_assessment,
    evaluate_cross_source_support,
    estimate_source_reliability,
)

from services_factcheck import smart_fact_check


def run_article_pipeline(url: str) -> Dict:
    # cache hit
    cached = cache_get(url)
    if cached:
        return cached

    article = extract_article_text(url)
    content = normalize_unicode(article.get("text") or "")
    if not content:
        return {"error": "Could not extract article content.", "url": url, "article": article}

    lang = article.get("language", "ne")

    summary = summarize_article(content, language_hint=lang)
    summary = normalize_unicode(summary)

    related_docs = get_similar_articles(content, k=6) or []

    bias_result = analyze_bias(content, lang)
    fact_check = smart_fact_check(article.get("title"), content, lang)
    cross_support = evaluate_cross_source_support(related_docs)
    credibility = build_credibility_assessment(bias_result, cross_support, fact_check)

    related_info: List[Dict] = []
    for doc in related_docs:
        meta = getattr(doc, "metadata", {}) or {}
        snippet = (getattr(doc, "page_content", "") or "")[:280]
        snippet = normalize_unicode(snippet)
        related_info.append(
            {
                "title": meta.get("title") or "Unknown title",
                "domain": meta.get("source_domain") or "Unknown",
                "metadata": meta,
                "snippet": snippet,
            }
        )

    analysis_record: Dict = {
        "url": url,
        "article": article,
        "content": content,
        "summary": summary,
        "bias_result": bias_result,
        "fact_check": fact_check,
        "cross_support": cross_support,
        "credibility": credibility,
        "related": related_info,
    }

    # write cache
    cache_set(url, analysis_record)

    # add to local vector DB
    meta = {
        "url": url,
        "language": article.get("language"),
        "source_domain": article.get("source_domain"),
        "source_score": estimate_source_reliability(article.get("source_domain")),
        "publish_date": article.get("publish_date"),
    }
    add_to_db(article.get("title", url), content, meta)

    return analysis_record


def run_claim_pipeline(claim_text: str, lang: str = "ne") -> Dict:
    bias_result = analyze_bias(claim_text, lang)
    fact_check = smart_fact_check(claim_text, claim_text, lang)
    cross_support = {"score": 0.0, "trusted_sources": []}
    credibility = build_credibility_assessment(bias_result, cross_support, fact_check)

    return {
        "claim_text": claim_text,
        "bias_result": bias_result,
        "fact_check": fact_check,
        "cross_support": cross_support,
        "credibility": credibility,
    }
