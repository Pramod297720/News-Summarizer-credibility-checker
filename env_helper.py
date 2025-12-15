"""
Centralized environment variable helper.
Ensures .env file is loaded correctly and provides reliable API key access.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Track if we've loaded .env
_env_loaded = False

def ensure_env_loaded():
    """Ensure .env file is loaded. Can be called multiple times safely."""
    global _env_loaded
    
    # Try multiple locations for .env file
    possible_paths = [
        Path(".env"),  # Current directory
        Path(__file__).parent / ".env",  # Same directory as this file
        Path.cwd() / ".env",  # Current working directory
    ]
    
    env_loaded = False
    for env_path in possible_paths:
        if env_path.exists():
            try:
                load_dotenv(override=True, dotenv_path=env_path)
                env_loaded = True
                break
            except Exception:
                continue
    
    # If no .env found in specific paths, try default location
    if not env_loaded:
        try:
            load_dotenv(override=True)
            env_loaded = True
        except Exception:
            pass
    
    _env_loaded = env_loaded
    return env_loaded


def get_gemini_api_key() -> str:
    """
    Get GEMINI_API_KEY or GOOGLE_API_KEY from environment.
    Always reloads .env to ensure latest values.
    """
    # Always reload .env to get latest values
    ensure_env_loaded()
    
    # Try both variable names
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    
    # Strip whitespace
    if key:
        key = key.strip()
        # Remove quotes if present
        if (key.startswith('"') and key.endswith('"')) or (key.startswith("'") and key.endswith("'")):
            key = key[1:-1].strip()
    
    return key


def has_gemini_api_key() -> bool:
    """Check if GEMINI_API_KEY is available."""
    try:
        key = get_gemini_api_key()
        # Key must be non-empty and have reasonable length (API keys are usually 30+ chars)
        return bool(key and len(key) > 10)
    except Exception:
        return False


def test_api_key() -> tuple[bool, str]:
    """
    Test if the API key is valid by checking its format.
    Returns: (is_valid: bool, message: str)
    """
    try:
        key = get_gemini_api_key()
        if not key:
            return False, "API key is empty"
        if len(key) < 10:
            return False, f"API key seems too short ({len(key)} chars)"
        # Gemini API keys typically start with "AI" or are longer strings
        if len(key) > 10:
            return True, f"API key found (length: {len(key)})"
        return False, f"API key format may be invalid (length: {len(key)})"
    except Exception as e:
        return False, f"Error checking API key: {str(e)[:50]}"


# Load .env on module import
ensure_env_loaded()


def diagnose_api_key():
    """
    Diagnostic function to check API key configuration.
    Returns a tuple: (has_key: bool, message: str, details: dict)
    """
    from pathlib import Path
    
    details = {
        "env_file_exists": False,
        "env_file_path": None,
        "key_found": False,
        "key_length": 0,
        "key_starts_with": None,
    }
    
    # Check for .env file
    possible_paths = [
        Path(".env"),
        Path(__file__).parent / ".env",
        Path.cwd() / ".env",
    ]
    
    env_path = None
    for path in possible_paths:
        if path.exists():
            details["env_file_exists"] = True
            details["env_file_path"] = str(path.absolute())
            env_path = path
            break
    
    # Get the key
    key = get_gemini_api_key()
    details["key_found"] = bool(key)
    if key:
        details["key_length"] = len(key)
        details["key_starts_with"] = key[:8] + "..." if len(key) > 8 else key
    
    # Generate message
    if key:
        message = f"✓ API key found (length: {len(key)})"
        return True, message, details
    else:
        if details["env_file_exists"]:
            message = "✗ .env file exists but GEMINI_API_KEY not found"
        else:
            message = "✗ .env file not found"
        return False, message, details

