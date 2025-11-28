#!/usr/bin/env python
"""
Quick diagnostic script to check if the environment is set up correctly.
Run this before running the Streamlit app to catch issues early.

Usage: python diagnose.py
"""

import sys
import os
from pathlib import Path

# Color codes for terminal output
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
END = "\033[0m"


def check(name: str, condition: bool, error_msg: str = "") -> bool:
    """Print check result with color."""
    if condition:
        print(f"  {GREEN}✓ {name}{END}")
        return True
    else:
        msg = f"  {RED}✗ {name}{END}"
        if error_msg:
            msg += f" → {error_msg}"
        print(msg)
        return False


def diagnose():
    """Run all diagnostic checks."""
    print(f"\n{BLUE}═══════════════════════════════════════════════════════════{END}")
    print(f"{BLUE}📋 AI News Credibility Checker - Environment Diagnostic{END}")
    print(f"{BLUE}═══════════════════════════════════════════════════════════{END}\n")

    all_pass = True

    # 1. Python version
    print(f"{YELLOW}1. Python Version{END}")
    py_version = sys.version.split()[0]
    ok = check(f"Python {py_version}", sys.version_info >= (3, 10), "Need Python 3.10+")
    all_pass = all_pass and ok
    print()

    # 2. Virtual environment
    print(f"{YELLOW}2. Virtual Environment{END}")
    in_venv = hasattr(sys, "real_prefix") or (hasattr(sys, "base_prefix") and sys.base_prefix != sys.prefix)
    ok = check("Virtual environment activated", in_venv, "Run: python -m venv .venv && .venv\\Scripts\\Activate.ps1 (Windows) or source venv/bin/activate (Linux/Mac)")
    all_pass = all_pass and ok
    print()

    # 3. Core packages
    print(f"{YELLOW}3. Core Packages{END}")
    packages = {
        "streamlit": "UI framework",
        "langchain": "LLM orchestration",
        "langchain_community": "LangChain community integrations",
        "chromadb": "Vector database",
        "google.generativeai": "Gemini API",
        "newspaper": "Article extraction",
        "bs4": "HTML parsing",
        "langdetect": "Language detection",
    }

    for pkg, desc in packages.items():
        try:
            __import__(pkg)
            ok = check(f"{pkg} ({desc})", True)
            all_pass = all_pass and ok
        except ImportError as e:
            ok = check(f"{pkg} ({desc})", False, f"Not installed: {str(e)[:50]}")
            all_pass = all_pass and ok
    print()

    # 4. Optional packages
    print(f"{YELLOW}4. Optional Packages{END}")
    optional = {
        "deep_translator": "Bilingual evidence snippets (graceful fallback available)",
        "ftfy": "Text encoding fixes (graceful fallback available)",
    }

    for pkg, desc in optional.items():
        try:
            __import__(pkg)
            check(f"{pkg} ({desc})", True)
        except ImportError:
            check(f"{pkg} ({desc})", False, "Optional - app will work without it")
    print()

    # 5. Environment variables
    print(f"{YELLOW}5. Environment Variables{END}")
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if gemini_key:
        masked = gemini_key[:10] + "***" if len(gemini_key) > 10 else "***"
        ok = check(f"GEMINI_API_KEY (or GOOGLE_API_KEY) set", True, f"Value: {masked}...")
        all_pass = all_pass and ok
    else:
        ok = check("GEMINI_API_KEY set", False, "Get key from https://aistudio.google.com/app/apikeys")
        all_pass = all_pass and ok

    fact_check_key = os.getenv("GOOGLE_FACT_CHECK_API_KEY")
    if fact_check_key:
        masked = fact_check_key[:10] + "***" if len(fact_check_key) > 10 else "***"
        check(f"GOOGLE_FACT_CHECK_API_KEY set (optional)", True, f"Value: {masked}...")
    else:
        check(f"GOOGLE_FACT_CHECK_API_KEY set (optional)", False, "Optional - fact-check will use fallback")
    print()

    # 6. Project files
    print(f"{YELLOW}6. Project Files{END}")
    required_files = [
        "app.py",
        "credibility.py",
        "news_utils.py",
        "summarizer.py",
        "vector_store.py",
        "translation_utils.py",
        "requirements.txt",
    ]

    for fname in required_files:
        fpath = Path(fname)
        ok = check(f"{fname} exists", fpath.exists(), f"Not found in {Path.cwd()}")
        all_pass = all_pass and ok
    print()

    # 7. ChromaDB store
    print(f"{YELLOW}7. ChromaDB Store{END}")
    chroma_dir = Path("chroma_db")
    if chroma_dir.exists():
        check("chroma_db/ directory exists", True, "Vector store ready")
    else:
        check("chroma_db/ directory exists", False, "Will be created on first app run")
    print()

    # 8. .env file
    print(f"{YELLOW}8. Configuration File{END}")
    env_file = Path(".env")
    if env_file.exists():
        check(".env file exists", True, "Environment variables will be loaded")
    else:
        check(".env file exists", False, "Recommended: Create .env with GEMINI_API_KEY (see SETUP_GUIDE.md)")
    print()

    # 9. Summary
    print(f"{BLUE}═══════════════════════════════════════════════════════════{END}")
    if all_pass:
        print(f"{GREEN}✓ All critical checks passed! You're ready to run:{END}")
        print(f"  {BLUE}python -m streamlit run app.py{END}\n")
    else:
        print(f"{RED}✗ Some checks failed. Fix the issues above and try again.{END}")
        print(f"  See {BLUE}SETUP_GUIDE.md{END} for help.\n")
    print()

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(diagnose())
