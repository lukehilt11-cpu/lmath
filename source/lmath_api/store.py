"""
store.py — API keys, sessions, rate limits and CPU slots, all kept in plain files.

Everything lives under LMATH_API_DATA (default ~/lmath_api_data), outside the web root:

    keys.json                 key id → {name, sha256 of the secret, created, disabled}
    sessions/<id>/meta.json   which key owns the session, created / last used
    sessions/<id>/state.json  the session's variables and functions (lmath's own state file)
    slots/slotN.lock          limits how many calculations run at once

Files (not memory) hold the state, so it works no matter how many web workers the host runs.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import time
from collections import defaultdict, deque

try:
    import fcntl
except ImportError:                          # Windows (development only)
    fcntl = None


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def settings():
    return {
        "data": os.environ.get("LMATH_API_DATA") or os.path.join(os.path.expanduser("~"), "lmath_api_data"),
        "ttl": _env_int("LMATH_SESSION_TTL_HOURS", 24) * 3600,
        "max_sessions": _env_int("LMATH_MAX_SESSIONS_PER_KEY", 50),
        "slots": _env_int("LMATH_MAX_CONCURRENCY", 3),
        "timeout": _env_int("LMATH_TIMEOUT", 12),
        "memory_mb": _env_int("LMATH_MEMORY_MB", 1024),
        "rate": _env_int("LMATH_RATE_PER_MIN", 60),
    }


def _dir(*parts):
    path = os.path.join(settings()["data"], *parts)
    os.makedirs(path, exist_ok=True)
    return path


def _write_json(path, obj):
    tmp = f"{path}.{secrets.token_hex(4)}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


# ── keys ─────────────────────────────────────────────────────────────────
def _keys_path():
    return os.path.join(_dir(), "keys.json")


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def create_key(name: str) -> str:
    """Make a key like  lm_1a2b3c4d_<secret>.  The secret is shown once and only its hash is stored."""
    keys = _read_json(_keys_path(), {})
    key_id = secrets.token_hex(4)
    secret = secrets.token_urlsafe(24)
    keys[key_id] = {"name": name, "hash": _hash(secret), "created": int(time.time()), "disabled": False}
    _write_json(_keys_path(), keys)
    return f"lm_{key_id}_{secret}"


def list_keys():
    return _read_json(_keys_path(), {})


def revoke_key(key_id: str) -> bool:
    keys = _read_json(_keys_path(), {})
    if key_id not in keys:
        return False
    keys[key_id]["disabled"] = True
    _write_json(_keys_path(), keys)
    return True


def verify(token: str):
    """→ key id if the token is a valid, active key; otherwise None."""
    m = re.fullmatch(r"lm_([0-9a-f]{8})_([A-Za-z0-9_-]{20,})", token or "")
    if not m:
        return None
    rec = list_keys().get(m.group(1))
    if not rec or rec.get("disabled"):
        return None
    return m.group(1) if hmac.compare_digest(rec["hash"], _hash(m.group(2))) else None


# ── rate limiting (per web process; best effort) ─────────────────────────
_hits = defaultdict(deque)


def rate_check(key_id: str):
    """→ 0 if allowed, otherwise the number of seconds to wait."""
    limit = settings()["rate"]
    now = time.time()
    q = _hits[key_id]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= limit:
        return int(60 - (now - q[0])) + 1
    q.append(now)
    return 0


# ── sessions ─────────────────────────────────────────────────────────────
_SID = re.compile(r"^[A-Za-z0-9_-]{20,64}$")


def _session_path(sid):
    return os.path.join(_dir("sessions"), sid)


def valid_sid(sid) -> bool:
    return isinstance(sid, str) and bool(_SID.match(sid))


def cleanup(force=False):
    """Delete sessions idle longer than the TTL (runs at most every 10 minutes unless forced)."""
    marker = os.path.join(_dir(), ".last_cleanup")
    now = time.time()
    if not force and os.path.exists(marker) and now - os.path.getmtime(marker) < 600:
        return 0
    open(marker, "w").close()
    removed = 0
    root = _dir("sessions")
    for sid in os.listdir(root):
        meta = _read_json(os.path.join(root, sid, "meta.json"), {})
        if now - meta.get("last", 0) > settings()["ttl"]:
            shutil.rmtree(os.path.join(root, sid), ignore_errors=True)
            removed += 1
    return removed


def count_sessions(key_id) -> int:
    root = _dir("sessions")
    return sum(1 for sid in os.listdir(root) if _read_json(os.path.join(root, sid, "meta.json"), {}).get("key") == key_id)


def create_session(key_id):
    """→ session id, or None if this key already has too many sessions."""
    cleanup()
    if count_sessions(key_id) >= settings()["max_sessions"]:
        return None
    sid = secrets.token_urlsafe(24)
    path = _session_path(sid)
    os.makedirs(path)
    now = int(time.time())
    _write_json(os.path.join(path, "meta.json"), {"key": key_id, "created": now, "last": now})
    return sid


def open_session(sid, key_id):
    """→ the session's folder if it exists, belongs to this key, and hasn't expired; else None."""
    if not valid_sid(sid):
        return None
    path = _session_path(sid)
    meta_path = os.path.join(path, "meta.json")
    meta = _read_json(meta_path, None)
    if not meta or meta.get("key") != key_id:
        return None
    if time.time() - meta.get("last", 0) > settings()["ttl"]:
        shutil.rmtree(path, ignore_errors=True)
        return None
    meta["last"] = int(time.time())
    _write_json(meta_path, meta)
    return path


def delete_session(sid, key_id) -> bool:
    path = open_session(sid, key_id)
    if not path:
        return False
    shutil.rmtree(path, ignore_errors=True)
    return True


# ── CPU slots ────────────────────────────────────────────────────────────
class Slot:
    """Holds one of N lock files while a calculation runs, so a burst of requests can't starve the site."""

    def __init__(self):
        self.handle = None

    def acquire(self) -> bool:
        if fcntl is None:
            return True
        for i in range(settings()["slots"]):
            h = open(os.path.join(_dir("slots"), f"slot{i}.lock"), "w")
            try:
                fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.handle = h
                return True
            except OSError:
                h.close()
        return False

    def release(self):
        if self.handle:
            self.handle.close()
            self.handle = None
