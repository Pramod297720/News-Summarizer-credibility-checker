import requests
from typing import Dict, List, Optional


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
        return [
            {
                "title": a.get("title") or "",
                "description": a.get("description") or "",
                "link": a.get("link") or "",
                "source": a.get("source_id") or "Unknown",
                "pubDate": a.get("pubDate") or "",
                "image_url": a.get("image_url") or "",
            }
            for a in data.get("results", [])
        ]
    except Exception:
        return []


def _fallback_newsdata_top(api_key: str, lang: str = "en", limit: int = 12) -> List[Dict]:
    try:
        url = "https://newsdata.io/api/1/news"
        params = {"apikey": api_key, "size": limit}
        if lang == "ne":
            params["country"] = "np"
        else:
            params["language"] = "en"
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if data.get("status") != "success":
            return []
        return [
            {
                "title": a.get("title") or "Untitled",
                "description": a.get("description") or "",
                "link": a.get("link") or "",
                "source": a.get("source_id") or "Unknown",
                "pubDate": a.get("pubDate") or "",
                "image_url": a.get("image_url") or "",
            }
            for a in data.get("results", [])
        ]
    except Exception:
        return []


def fetch_online_evidence(
    api_key: str,
    query: str,
    language: str = "en",
    original_domain: Optional[str] = None,
    limit: int = 12,
) -> List[Dict]:
    def clean_query(txt: str) -> str:
        if not txt:
            return ""
        base = txt.split(" - ")[0].replace("|", " ")
        words = base.split()
        if len(words) > 10:
            base = " ".join(words[:10])
        return base.strip()

    if not api_key:
        return []

    lang = (language or "en").split("-")[0].lower()
    if lang not in {"en", "ne"}:
        lang = "en"

    q_main = clean_query(query or "")
    if not q_main:
        return _fallback_newsdata_top(api_key, lang, limit)

    def call_api(q_val: str) -> List[Dict]:
        url = "https://newsdata.io/api/1/news"
        params = {"apikey": api_key, "q": q_val, "language": lang, "size": limit}
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        if data.get("status") != "success":
            return []
        res: List[Dict] = []
        for a in data.get("results", []):
            link = a.get("link") or ""
            src_id = a.get("source_id") or "Unknown"
            if original_domain and original_domain in (link or ""):
                continue
            res.append(
                {
                    "title": a.get("title") or "Untitled",
                    "description": a.get("description") or "",
                    "link": link,
                    "source": src_id,
                    "pubDate": a.get("pubDate") or "",
                    "image_url": a.get("image_url") or "",
                }
            )
        return res

    try:
        res = call_api(q_main)
        if res:
            return res
    except requests.HTTPError as e:
        if e.response is None or e.response.status_code not in (400, 422):
            return _fallback_newsdata_top(api_key, lang, limit)
    except Exception:
        return _fallback_newsdata_top(api_key, lang, limit)

    words = q_main.split()
    short_q = " ".join(words[:3]) if len(words) >= 3 else (words[0] if words else "")
    try:
        res_short = call_api(short_q)
        if res_short:
            return res_short
    except Exception:
        return _fallback_newsdata_top(api_key, lang, limit)

    return _fallback_newsdata_top(api_key, lang, limit)
