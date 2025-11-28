import os
import json
import hashlib
import secrets
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, String, DateTime, select

load_dotenv()

_USERS_FILE = os.path.join(os.getcwd(), "users.json")
_DB_URL = os.getenv("DATABASE_URL")
_ENGINE = create_engine(_DB_URL) if _DB_URL else None
_META = MetaData()
_TABLE = None
if _ENGINE:
    _TABLE = Table(
        "users",
        _META,
        Column("id", Integer, primary_key=True),
        Column("username", String(255), unique=True, nullable=False),
        Column("salt", String(255), nullable=False),
        Column("hash", String(255), nullable=False),
        Column("created_at", DateTime, nullable=False, default=datetime.utcnow),
    )
    _META.create_all(_ENGINE)

def _read():
    if not os.path.exists(_USERS_FILE):
        return {}
    try:
        with open(_USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def _write(data: dict):
    with open(_USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)

def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000).hex()

def load_users() -> dict:
    return _read()

def save_users(users: dict) -> None:
    _write(users)

def create_user(username: str, password: str) -> bool:
    if _ENGINE and _TABLE is not None:
        with _ENGINE.begin() as conn:
            row = conn.execute(select(_TABLE.c.id).where(_TABLE.c.username == username)).first()
            if row:
                return False
            salt = secrets.token_hex(16)
            h = hash_password(password, salt)
            conn.execute(_TABLE.insert().values(username=username, salt=salt, hash=h, created_at=datetime.utcnow()))
            return True
    users = _read()
    if username in users:
        return False
    salt = secrets.token_hex(16)
    h = hash_password(password, salt)
    users[username] = {"salt": salt, "hash": h}
    _write(users)
    return True

def verify_user(username: str, password: str) -> bool:
    if _ENGINE and _TABLE is not None:
        with _ENGINE.connect() as conn:
            row = conn.execute(select(_TABLE.c.salt, _TABLE.c.hash).where(_TABLE.c.username == username)).first()
            if not row:
                return False
            return hash_password(password, row.salt) == row.hash
    users = _read()
    d = users.get(username)
    if not d:
        return False
    return hash_password(password, d["salt"]) == d["hash"]
