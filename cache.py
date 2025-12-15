import time
import streamlit as st

@st.cache_resource
def _store():
    # in-memory cache dictionary
    return {}

def get(key: str):
    return _store().get(key)

def set(key: str, value, ttl_seconds: int = 60 * 60 * 24):
    _store()[key] = {"value": value, "ts": time.time(), "ttl": ttl_seconds}

def get_entry(key: str):
    return _store().get(key)

def get_value(key: str):
    e = _store().get(key)
    if not e:
        return None
    if (time.time() - e["ts"]) > e["ttl"]:
        _store().pop(key, None)
        return None
    return e["value"]

# keep backward compatibility with your code:
def get(key: str):
    return get_value(key)

def set(key: str, value):
    _store()[key] = {"value": value, "ts": time.time(), "ttl": 60 * 60 * 24}
