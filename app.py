import streamlit as st

# Load environment variables first, before any other imports
try:
    from env_helper import ensure_env_loaded
    ensure_env_loaded()
except ImportError:
    from dotenv import load_dotenv
    load_dotenv(override=True)

from ui_auth import require_login
from ui_pages import init_session_defaults, render_app_pages

st.set_page_config(page_title="NewsVeritas", page_icon="📰", layout="wide")

def main():
    init_session_defaults()
    require_login()
    render_app_pages()

if __name__ == "__main__":
    main()
