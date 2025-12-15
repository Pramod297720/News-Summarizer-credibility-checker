# auth.py
import os
import time
from typing import Optional, Dict

from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import create_engine, Column, Integer, String, Boolean, select
from sqlalchemy.orm import declarative_base, sessionmaker
from passlib.context import CryptContext

# Token signing
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

# -------------------------
# Config
# -------------------------
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL not set. Add it to .env as postgresql+psycopg://user:pass@localhost:5432/dbname"
    )

AUTH_SECRET = os.getenv("AUTH_SECRET", "change-me-please")  # set in .env
AUTH_TOKEN_MAX_AGE_SECONDS = int(os.getenv("AUTH_TOKEN_MAX_AGE_SECONDS", str(60 * 60 * 24 * 7)))  # 7 days

# bcrypt has a hard 72-byte input limit
BCRYPT_MAX_PASSWORD_BYTES = 72
MIN_PASSWORD_CHARS = 6

engine = create_engine(DATABASE_URL, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()

# Keep bcrypt (your existing hashes stay valid)
pwd = CryptContext(schemes=["argon2"], deprecated="auto")
serializer = URLSafeTimedSerializer(AUTH_SECRET, salt="newsveritas-auth-v1")


# -------------------------
# Models
# -------------------------
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String(320), unique=True, index=True, nullable=False)
    display_name = Column(String(120), nullable=False, default="User")
    password_hash = Column(String(255), nullable=False)
    is_admin = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)


# -------------------------
# DB Init
# -------------------------
def init_db() -> None:
    """Ensure all required tables exist. Safe to call multiple times."""
    Base.metadata.create_all(bind=engine)


# ✅ Auto-init DB at import time so verify_user() won't crash on a fresh database
init_db()


# -------------------------
# Helpers
# -------------------------
def _norm_email(email: str) -> str:
    return (email or "").strip().lower()


def _norm_name(name: str) -> str:
    return (name or "User").strip()[:120] or "User"


def _user_public(u: User) -> Dict:
    return {
        "id": u.id,
        "email": u.email,
        "display_name": u.display_name,
        "is_admin": bool(u.is_admin),
        "is_active": bool(u.is_active),
    }


def _validate_password(password: str) -> Optional[str]:
    """
    Return error string if invalid, else None.
    bcrypt uses only first 72 bytes; passlib raises if longer than 72 bytes.
    """
    pw = password or ""
    if len(pw) < MIN_PASSWORD_CHARS:
        return f"Password must be at least {MIN_PASSWORD_CHARS} characters."
    try:
        if len(pw.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
            return "Password is too long (max 72 bytes). Please use a shorter password."
    except Exception:
        return "Invalid password encoding."
    return None


def _safe_hash_password(password: str) -> Dict:
    """Return {"ok": True, "hash": "..."} or {"ok": False, "error": "..."}"""
    err = _validate_password(password)
    if err:
        return {"ok": False, "error": err}
    try:
        return {"ok": True, "hash": pwd.hash(password)}
    except Exception as e:
        return {"ok": False, "error": f"Password hashing failed: {e}"}


def _safe_verify_password(password: str, password_hash: str) -> bool:
    """
    Verify without crashing even if input is too long / weird.
    bcrypt ignores >72 bytes; passlib may raise; handle gracefully.
    """
    pw = password or ""
    try:
        # If longer than bcrypt max, treat as incorrect to avoid exceptions
        if len(pw.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
            return False
    except Exception:
        return False

    try:
        return pwd.verify(pw, password_hash or "")
    except Exception:
        return False


# -------------------------
# User CRUD
# -------------------------
def create_user(email: str, password: str, display_name: str = "User", is_admin: bool = False) -> Dict:
    email = _norm_email(email)
    if not email or "@" not in email:
        return {"ok": False, "error": "Please enter a valid email address."}

    display_name = _norm_name(display_name)

    hashed = _safe_hash_password(password)
    if not hashed.get("ok"):
        return {"ok": False, "error": hashed.get("error", "Invalid password.")}

    with SessionLocal() as db:
        exists = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if exists:
            return {"ok": False, "error": "That email is already registered. Please log in instead."}

        u = User(
            email=email,
            display_name=display_name,
            password_hash=hashed["hash"],
            is_admin=bool(is_admin),
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        return {"ok": True, "user": _user_public(u)}


def verify_user(email: str, password: str) -> Dict:
    # If database was reset while app is running, ensure table exists.
    init_db()

    email = _norm_email(email)
    if not email or "@" not in email:
        return {"ok": False, "error": "Please enter your email address (must include @)."}

    with SessionLocal() as db:
        u = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if not u or not u.is_active:
            return {"ok": False, "error": "Email not found or user disabled."}

        if not _safe_verify_password(password, u.password_hash):
            return {"ok": False, "error": "Incorrect password."}

        return {"ok": True, "user": _user_public(u)}


def get_user_by_id(user_id: int) -> Optional[Dict]:
    init_db()
    with SessionLocal() as db:
        u = db.get(User, int(user_id))
        if not u or not u.is_active:
            return None
        return _user_public(u)


def update_profile(user_id: int, new_email: str, new_display_name: str) -> Dict:
    init_db()

    new_email = _norm_email(new_email)
    new_display_name = _norm_name(new_display_name)

    if not new_email or "@" not in new_email:
        return {"ok": False, "error": "Please enter a valid email address."}

    with SessionLocal() as db:
        u = db.get(User, int(user_id))
        if not u or not u.is_active:
            return {"ok": False, "error": "User not found."}

        # unique email check (if changed)
        if new_email != u.email:
            exists = db.execute(select(User).where(User.email == new_email)).scalar_one_or_none()
            if exists:
                return {"ok": False, "error": "That email is already used by another account."}
            u.email = new_email

        u.display_name = new_display_name
        db.commit()
        db.refresh(u)
        return {"ok": True, "user": _user_public(u)}


def change_password(user_id: int, current_password: str, new_password: str) -> Dict:
    init_db()

    # validate new password (includes bcrypt byte limit)
    err = _validate_password(new_password)
    if err:
        return {"ok": False, "error": err}

    with SessionLocal() as db:
        u = db.get(User, int(user_id))
        if not u or not u.is_active:
            return {"ok": False, "error": "User not found."}

        if not _safe_verify_password(current_password, u.password_hash):
            return {"ok": False, "error": "Current password is incorrect."}

        hashed = _safe_hash_password(new_password)
        if not hashed.get("ok"):
            return {"ok": False, "error": hashed.get("error", "Invalid new password.")}

        u.password_hash = hashed["hash"]
        db.commit()
        return {"ok": True}


# -------------------------
# Token helpers
# -------------------------
def mint_auth_token(user: Dict) -> str:
    payload = {"uid": int(user["id"]), "email": user.get("email", ""), "ts": int(time.time())}
    return serializer.dumps(payload)


def verify_auth_token(token: str) -> Optional[Dict]:
    if not token:
        return None
    try:
        data = serializer.loads(token, max_age=AUTH_TOKEN_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        return None

    uid = data.get("uid")
    if not uid:
        return None

    # Re-hydrate from DB to ensure still active
    return get_user_by_id(int(uid))


def ensure_admin_user() -> dict:
    """
    Ensure an admin account exists (idempotent).
    Reads credentials from env:
      ADMIN_EMAIL (default: admin@newsveritas.local)
      ADMIN_PASSWORD (default: admin12345)
      ADMIN_NAME (default: Admin)
    """
    init_db()

    admin_email = (os.getenv("ADMIN_EMAIL") or "admin@newsveritas.local").strip().lower()
    admin_password = os.getenv("ADMIN_PASSWORD") or "admin12345"
    admin_name = os.getenv("ADMIN_NAME") or "Admin"

    if "@" not in admin_email:
        return {"ok": False, "error": "ADMIN_EMAIL must be a valid email."}

    try:
        with SessionLocal() as db:
            u = db.execute(select(User).where(User.email == admin_email)).scalar_one_or_none()
            if u:
                if not u.is_admin:
                    u.is_admin = True
                    db.commit()
                    db.refresh(u)
                return {"ok": True, "created": False, "user": _user_public(u)}

        res = create_user(email=admin_email, password=admin_password, display_name=admin_name, is_admin=True)
        if not res.get("ok"):
            return res
        return {"ok": True, "created": True, "user": res["user"]}

    except Exception as e:
        return {"ok": False, "error": f"ensure_admin_user failed: {e}"}
