import os
import re
import time
import requests
from typing import Optional, List
from dotenv import load_dotenv

# Try to use centralized env helper if available
try:
    from env_helper import get_gemini_api_key, ensure_env_loaded
    _USE_ENV_HELPER = True
except ImportError:
    _USE_ENV_HELPER = False
    load_dotenv(override=True)

# Retry configuration for rate limiting
MAX_RETRIES = 3
INITIAL_RETRY_DELAY = 2  # seconds
MAX_RETRY_DELAY = 30  # seconds

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z]")

# -------------------------
# Public helpers
# -------------------------
def translation_available() -> bool:
    v = (os.getenv("ENABLE_TRANSLATION", "true") or "").strip().lower()
    return v not in {"0", "false", "no", "off"}


def normalize_lang_code(code: Optional[str], default: str = "auto") -> str:
    c = (code or "").strip().lower()
    if not c or c in {"unknown", "und"}:
        return default
    if c.startswith("ne"):
        return "ne"
    if c.startswith("en"):
        return "en"
    return c


# -------------------------
# Gemini REST internals
# -------------------------
def _get_api_key() -> str:
    """Get API key using centralized helper or fallback to direct access."""
    key = ""
    
    # Always try the centralized helper first
    if _USE_ENV_HELPER:
        try:
            key = get_gemini_api_key()
        except Exception:
            pass
    
    # If helper didn't work or not available, try direct access
    if not key:
        # Try multiple times with different methods
        for attempt in range(3):
            # Method 1: Direct os.getenv
            key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
            if key:
                key = key.strip()
                # Remove quotes if present
                if (key.startswith('"') and key.endswith('"')) or (key.startswith("'") and key.endswith("'")):
                    key = key[1:-1].strip()
                if key:
                    break
            
            # Method 2: Reload .env and try again
            try:
                from pathlib import Path
                env_path = Path(".env")
                if env_path.exists():
                    load_dotenv(override=True, dotenv_path=env_path)
                else:
                    # Try other locations
                    env_path = Path(__file__).parent / ".env"
                    if env_path.exists():
                        load_dotenv(override=True, dotenv_path=env_path)
                    else:
                        load_dotenv(override=True)
                
                key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
                if key:
                    key = key.strip()
                    if (key.startswith('"') and key.endswith('"')) or (key.startswith("'") and key.endswith("'")):
                        key = key[1:-1].strip()
                    if key:
                        break
            except Exception:
                pass
            
            # Method 3: Try centralized helper again (in case it's now available)
            if not key and _USE_ENV_HELPER:
                try:
                    ensure_env_loaded()
                    key = get_gemini_api_key()
                    if key:
                        break
                except Exception:
                    pass
    
    if not key:
        # Provide helpful error message with diagnostics
        from pathlib import Path
        possible_paths = [
            Path(".env"),
            Path(__file__).parent / ".env",
            Path.cwd() / ".env",
        ]
        
        env_exists = False
        env_path = None
        for path in possible_paths:
            if path.exists():
                env_exists = True
                env_path = path
                break
        
        error_msg = "Missing GEMINI_API_KEY / GOOGLE_API_KEY.\n\n"
        if env_exists:
            error_msg += f"The .env file exists at: {env_path.absolute()}\n"
            error_msg += "But the key was not found in environment variables.\n\n"
            error_msg += "Please check:\n"
            error_msg += "1. The file contains: GEMINI_API_KEY=your_key_here (no quotes, no spaces)\n"
            error_msg += "2. Restart Streamlit completely after adding/modifying the key\n"
            error_msg += "3. Check that the key is on its own line (not commented out)\n"
        else:
            error_msg += "The .env file was not found in any of these locations:\n"
            for path in possible_paths:
                error_msg += f"  - {path.absolute()}\n"
            error_msg += "\nPlease create .env in the project root with: GEMINI_API_KEY=your_key_here\n"
        
        raise RuntimeError(error_msg)
    return key


def _base_url() -> str:
    # Gemini API base
    return "https://generativelanguage.googleapis.com/v1beta"


# Cache models in-process to avoid repeated calls
_MODELS_CACHE: dict = {"ts": 0.0, "models": []}
_MODELS_TTL_SECONDS = 60 * 10  # 10 minutes


def _list_models() -> List[str]:
    """
    Returns a list of model IDs that support :generateContent.
    Uses /v1beta/models which is the official Gemini API discovery endpoint.
    """
    now = time.time()
    if _MODELS_CACHE["models"] and (now - _MODELS_CACHE["ts"]) < _MODELS_TTL_SECONDS:
        return list(_MODELS_CACHE["models"])

    key = _get_api_key()
    url = f"{_base_url()}/models"
    headers = {"x-goog-api-key": key}

    r = requests.get(url, headers=headers, timeout=20)
    r.raise_for_status()
    data = r.json()

    models = []
    for m in (data.get("models") or []):
        name = (m.get("name") or "").strip()  # e.g. "models/gemini-3-pro-preview"
        if not name.startswith("models/"):
            continue
        model_id = name.split("/", 1)[1]

        # Only keep models that can generate content
        supported = m.get("supportedGenerationMethods") or []
        if any(str(x).endswith("generateContent") for x in supported):
            models.append(model_id)

    # Save
    _MODELS_CACHE["ts"] = now
    _MODELS_CACHE["models"] = models
    return models


def _pick_model() -> str:
    """
    Choose a model that exists for the user's key.
    Priority:
      1) GEMINI_SUMMARY_MODEL if it exists
      2) flash/fast models
      3) pro models
      4) any remaining generateContent model
    """
    available = _list_models()
    if not available:
        raise RuntimeError("No Gemini models returned by /v1beta/models. Check API key / project access.")

    preferred = (os.getenv("GEMINI_SUMMARY_MODEL") or "").strip()
    if preferred and preferred in available:
        return preferred

    # Prefer flash-like models first
    flash = [m for m in available if "flash" in m.lower()]
    if flash:
        return flash[0]

    # Then pro models
    pro = [m for m in available if "pro" in m.lower()]
    if pro:
        return pro[0]

    # Fallback: first available
    return available[0]


def _call_gemini(prompt: str, max_tokens: int = 1200) -> str:
    """
    Call Gemini API with retry logic for rate limiting (429 errors).
    Uses exponential backoff for retries.
    """
    key = _get_api_key()
    model = _pick_model()

    url = f"{_base_url()}/models/{model}:generateContent"
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "topP": 0.95,
            "maxOutputTokens": int(max_tokens),
        },
    }

    # Retry logic with exponential backoff for rate limits
    last_exception = None
    for attempt in range(MAX_RETRIES):
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=40)
            
            # Handle rate limiting (429) with retry
            if r.status_code == 429:
                if attempt < MAX_RETRIES - 1:
                    # Calculate exponential backoff delay
                    delay = min(INITIAL_RETRY_DELAY * (2 ** attempt), MAX_RETRY_DELAY)
                    # Check if response has Retry-After header
                    retry_after = r.headers.get("Retry-After")
                    if retry_after:
                        try:
                            delay = int(retry_after)
                        except ValueError:
                            pass
                    
                    time.sleep(delay)
                    continue  # Retry the request
                else:
                    # Last attempt failed with 429
                    raise RuntimeError(
                        f"Rate limit exceeded (429). Please wait a few minutes before trying again. "
                        f"Gemini API has usage limits. Consider upgrading your API plan or reducing request frequency."
                    )
            
            # For other errors, raise immediately
            r.raise_for_status()
            data = r.json()

            cands = data.get("candidates") or []
            if not cands:
                raise RuntimeError(f"No candidates returned by model '{model}'")

            parts = (((cands[0].get("content") or {}).get("parts")) or [])
            out = "".join((p.get("text") or "") for p in parts).strip()
            if not out:
                raise RuntimeError(f"Empty response from model '{model}'")
            return out
            
        except requests.exceptions.RequestException as e:
            last_exception = e
            # For non-429 errors, don't retry
            if hasattr(e, 'response') and e.response is not None:
                if e.response.status_code != 429:
                    raise
            # If it's a 429 but we've exhausted retries, raise
            if attempt == MAX_RETRIES - 1:
                if isinstance(e, requests.exceptions.HTTPError) and e.response.status_code == 429:
                    raise RuntimeError(
                        f"Rate limit exceeded (429). Please wait a few minutes before trying again. "
                        f"Gemini API has usage limits. Consider upgrading your API plan or reducing request frequency."
                    )
                raise
    
    # If we get here, all retries failed
    if last_exception:
        raise last_exception
    raise RuntimeError("Failed to call Gemini API after retries")


# -------------------------
# Output validators
# -------------------------
def _is_good_nepali(text: str) -> bool:
    if not text or not text.strip():
        return False
    t = text.strip()
    if not _DEVANAGARI_RE.search(t):
        return False
    latin = len(_LATIN_RE.findall(t))
    # allow a little Latin for names/urls, but not full EN sentences
    return latin <= 40


def _is_good_english(text: str) -> bool:
    """
    Check if text is mostly English.
    More lenient validation - allows some Devanagari (names, proper nouns) but ensures mostly English.
    """
    if not text or not text.strip():
        return False
    t = text.strip()
    latin = len(_LATIN_RE.findall(t))
    if latin < 20:  # Reduced from 25 - allow shorter English texts
        return False
    dev = len(_DEVANAGARI_RE.findall(t))
    # More lenient: allow up to 15 Devanagari chars (for names, proper nouns) if Latin is dominant
    # But if Devanagari is more than 20% of total characters, it's likely not English
    total_chars = len(t)
    if total_chars == 0:
        return False
    dev_ratio = dev / total_chars if total_chars > 0 else 1.0
    # Accept if: (few Devanagari chars) OR (low Devanagari ratio and enough Latin)
    return dev < 15 or (dev_ratio < 0.2 and latin > 30)


# -------------------------
# Main API
# -------------------------
def translate_text(text: str, target: str, source: str = "auto") -> str:
    """
    Robust EN <-> NE translation using Gemini.
    - Dynamically selects an available model (prevents "Model not found" 404)
    - Enforces output language
    - Retries once if model violates language requirement
    """
    text = (text or "").strip()
    if not text:
        return ""

    target = normalize_lang_code(target, default="en")
    source = normalize_lang_code(source, default="auto")

    if source != "auto" and source == target:
        return text

    if target == "ne":
        rules = (
            "Output MUST be Nepali in Devanagari script ONLY.\n"
            "Do NOT include English sentences.\n"
            "Preserve bullet points and line breaks.\n"
        )
        validator = _is_good_nepali
    else:
        rules = (
            "Output MUST be English ONLY.\n"
            "Do NOT include Nepali sentences.\n"
            "Preserve bullet points and line breaks.\n"
        )
        validator = _is_good_english

    base_prompt = (
        "You are a professional translation engine.\n"
        "Translate faithfully.\n"
        "No explanations.\n"
        + rules +
        f"\nTranslate into '{target}'.\n\nTEXT:\n{text}"
    )

    out = _call_gemini(base_prompt, max_tokens=1400)
    if validator(out):
        return out.strip()

    retry_prompt = "IMPORTANT: Your last output violated the language requirement.\n\n" + base_prompt
    out2 = _call_gemini(retry_prompt, max_tokens=1400)
    if validator(out2):
        return out2.strip()

    raise RuntimeError(f"Translation failed to match target '{target}'. Got: {out2[:160]!r}")
