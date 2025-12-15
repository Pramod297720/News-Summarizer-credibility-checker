import streamlit as st
from streamlit_cookies_manager import EncryptedCookieManager

from auth import (
    init_db,
    create_user,
    verify_user,
    mint_auth_token,
    verify_auth_token,
)

COOKIE_NAME = "auth_token"
PENDING_TOKEN_KEY = "_pending_auth_token"


def _safe_cookie_password() -> str:
    try:
        return (st.secrets.get("cookie_password", "") or "").strip()
    except Exception:
        return ""


COOKIE_PW = _safe_cookie_password()

cookies = EncryptedCookieManager(
    prefix="newsveritas_",
    password=COOKIE_PW if COOKIE_PW else "temp-not-persistent",
)


def _mount_cookie_component() -> None:
    # ensures cookie component is mounted so ready() can become True
    try:
        cookies.ready()
    except Exception:
        pass


def _cookies_ready() -> bool:
    try:
        return cookies.ready()
    except Exception:
        return False


def _try_get_cookie(name: str) -> str:
    _mount_cookie_component()
    if not _cookies_ready():
        return ""
    try:
        return (cookies.get(name) or "").strip()
    except Exception:
        return ""


def _try_set_cookie(name: str, value: str) -> bool:
    _mount_cookie_component()
    if not _cookies_ready():
        return False
    try:
        cookies[name] = value
        cookies.save()
        return True
    except Exception:
        return False


def _try_delete_cookie(name: str) -> None:
    _mount_cookie_component()
    if not _cookies_ready():
        return
    try:
        if name in cookies:
            del cookies[name]
        cookies.save()
    except Exception:
        pass


def _flush_pending_cookie() -> None:
    pending = (st.session_state.get(PENDING_TOKEN_KEY) or "").strip()
    if not pending:
        return
    if _try_set_cookie(COOKIE_NAME, pending):
        st.session_state.pop(PENDING_TOKEN_KEY, None)


def logout() -> None:
    _try_delete_cookie(COOKIE_NAME)
    st.session_state.pop("user", None)
    st.session_state.pop("is_authed", None)
    st.session_state.pop(PENDING_TOKEN_KEY, None)
    st.rerun()


def _restore_login_from_cookie() -> None:
    token = _try_get_cookie(COOKIE_NAME)
    if not token:
        return
    u = verify_auth_token(token)
    if u:
        st.session_state.user = u
        st.session_state.is_authed = True


def require_login() -> None:
    init_db()
    _mount_cookie_component()
    _flush_pending_cookie()

    if not COOKIE_PW:
        st.warning(
            "⚠️ Login persistence on refresh is OFF because `.streamlit/secrets.toml` is missing/invalid.\n\n"
            "Create `.streamlit/secrets.toml` with:\n"
            'cookie_password = "newsveritas_cookie_password_change_me_1234567890"\n'
            "Then restart Streamlit."
        )

    # already logged in
    if st.session_state.get("is_authed") and st.session_state.get("user"):
        return

    # restore on refresh
    _restore_login_from_cookie()
    if st.session_state.get("is_authed") and st.session_state.get("user"):
        return

    st.markdown("## 🔐 Login to NewsVeritas")
    tab_login, tab_register = st.tabs(["Login", "Register"])

    with tab_login:
        email = st.text_input("Email", placeholder="you@example.com", key="login_email")
        password = st.text_input("Password", type="password", key="login_password")

        if st.button("Login", type="primary", use_container_width=True):
            res = verify_user(email, password)
            if not res.get("ok"):
                st.error(res.get("error", "Login failed."))
            else:
                user = res["user"]
                st.session_state.user = user
                st.session_state.is_authed = True

                token = mint_auth_token(user)
                if not _try_set_cookie(COOKIE_NAME, token):
                    st.session_state[PENDING_TOKEN_KEY] = token

                st.rerun()

    with tab_register:
        display = st.text_input("Display name", placeholder="Your name", key="reg_name")
        email = st.text_input("Email", placeholder="you@example.com", key="reg_email")
        password = st.text_input("Password (min 6 chars)", type="password", key="reg_password")
        password2 = st.text_input("Confirm password", type="password", key="reg_password2")

        if st.button("Create account", type="primary", use_container_width=True):
            if (password or "") != (password2 or ""):
                st.error("Passwords do not match.")
            else:
                res = create_user(email=email, password=password, display_name=display or "User")
                if not res.get("ok"):
                    st.error(res.get("error", "Registration failed."))
                else:
                    st.success("Account created. Please log in.")

    st.stop()
