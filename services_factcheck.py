import os
import requests
from typing import Dict, List, Optional

from cache import get as cache_get, set as cache_set
from translation_utils import normalize_lang_code, translate_text, translation_available


def extract_key_claims(text: str, max_claims: int = 3) -> List[str]:
    if not text:
        return []
    import re
    parts = re.split(r"[।.!?]\s+", text)
    candidates: List[str] = []
    for s in parts:
        s = s.strip()
        if not s:
            continue
        words = s.split()
        if 8 <= len(words) <= 28:
            candidates.append(s)
        if len(candidates) >= max_claims:
            break
    if not candidates:
        for s in parts:
            s = s.strip()
            if not s:
                continue
            candidates.append(s)
            if len(candidates) >= max_claims:
                break
    return candidates[:max_claims]


def smart_fact_check(title: str, content: str, language: str = "ne") -> Dict:
    api_key = (os.getenv("GOOGLE_FACT_CHECK_API_KEY") or os.getenv("GOOGLE_API_KEY") or "")
    if not api_key:
        return {
            "status": "skipped",
            "reason": "No Fact Check API key configured (set GOOGLE_FACT_CHECK_API_KEY or GOOGLE_API_KEY).",
            "queries_used": [],
            "claims": [],
            "score": 50.0,
        }

    lang_norm = normalize_lang_code(language or "en", default="en")

    queries: List[str] = []
    if title:
        queries.append(title)
    queries.extend(extract_key_claims(content or title))

    seen = set()
    dedup_queries: List[str] = []
    for q in queries:
        q = (q or "").strip()
        if not q or q in seen:
            continue
        seen.add(q)
        dedup_queries.append(q)

    if not dedup_queries:
        return {"status": "ok", "reason": "", "queries_used": [], "claims": [], "score": 50.0}

    def to_english(q: str) -> str:
        if translation_available():
            try:
                return translate_text(q, "en", lang_norm)
            except Exception:
                return q
        return q

    FACTCHECK_API = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
    all_claims: List[Dict] = []
    queries_used: List[str] = []
    errors: List[str] = []

    def rating_to_score(rating: Optional[str]) -> float:
        if not rating:
            return 55.0
        r = rating.lower()
        if "true" in r and "mostly" not in r and "half" not in r:
            return 92.0
        if "mostly true" in r or "rather true" in r:
            return 82.0
        if "half true" in r or "partly true" in r or "mixed" in r:
            return 60.0
        if "misleading" in r or "partly false" in r:
            return 40.0
        if "pants on fire" in r:
            return 5.0
        if "false" in r:
            return 18.0
        if "unsubstantiated" in r or "no evidence" in r:
            return 35.0
        return 55.0

    for q in dedup_queries:
        q_en = to_english(q)
        words = q_en.split()
        if len(words) > 14:
            q_en = " ".join(words[:14])
        q_en = q_en.strip()
        if not q_en:
            continue

        cache_key = f"fact:{q_en}"
        cached = cache_get(cache_key)
        if cached and isinstance(cached, dict) and "claims" in cached:
            claims = cached["claims"]
        else:
            params = {"key": api_key, "query": q_en, "languageCode": "en", "pageSize": 6}
            try:
                r = requests.get(FACTCHECK_API, params=params, timeout=10)
                r.raise_for_status()
                data = r.json()
            except Exception as e:
                errors.append(str(e))
                continue

            claims: List[Dict] = []
            for c in data.get("claims", []):
                rating = None
                reviewer = None
                url = None
                if c.get("claimReview"):
                    cr = c["claimReview"][0]
                    rating = cr.get("textualRating")
                    reviewer = cr.get("publisher", {}).get("name")
                    url = cr.get("url")

                claims.append(
                    {
                        "text": c.get("text", ""),
                        "claimant": c.get("claimant"),
                        "reviewer": reviewer,
                        "rating": rating,
                        "url": url,
                    }
                )

            cache_set(cache_key, {"claims": claims})

        if claims:
            queries_used.append(q_en)
            all_claims.extend(claims)

    unique: Dict = {}
    for c in all_claims:
        key = (c.get("text"), c.get("reviewer"), c.get("rating"))
        if key not in unique:
            unique[key] = c
    claims_list = list(unique.values())

    if claims_list:
        scores = [rating_to_score(c.get("rating")) for c in claims_list]
        fact_score = float(sum(scores) / len(scores))
        status = "ok"
        reason = ""
    else:
        if errors:
            fact_score = 50.0
            status = "error"
            reason = errors[0]
        else:
            fact_score = 50.0
            status = "no_results"
            reason = "No matching fact-checks found for any of the queries."

    return {"status": status, "reason": reason, "queries_used": queries_used, "claims": claims_list, "score": fact_score}
