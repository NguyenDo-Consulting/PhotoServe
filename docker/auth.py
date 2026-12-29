"""The password for the settings pages.

Only a salted hash is saved, in DATA_DIR/auth.json. Deleting that file and restarting
resets the password. Sign-ins are kept in memory, so a restart signs everyone out.
"""
import hashlib
import hmac
import json
import secrets
import threading
import time
from pathlib import Path

import config
import storage

AUTH_FILE = Path(config.DATA_DIR) / "auth.json"
MIN_LENGTH = 8
MAX_LENGTH = 128
SESSION_SEC = 3600  # Signed out after this long without using the settings
MAX_FAILURES = 5
LOCKOUT_SEC = 60


class AuthError(Exception):
    """The message is shown to the user."""


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)


def _load() -> tuple[bool, tuple[bytes, bytes] | None]:
    """Returns whether a password is set, and its (salt, hash)."""
    try:
        data = json.loads(AUTH_FILE.read_text(encoding="utf-8"))
        return True, (bytes.fromhex(data["salt"]), bytes.fromhex(data["hash"]))
    except FileNotFoundError:
        return False, None
    except (OSError, ValueError, KeyError, TypeError) as e:
        # Stay locked, so damaging the file isn't a way in.
        print(f"[WARN] Could not read {AUTH_FILE}, settings are locked: {e}")
        return True, None


_lock = threading.Lock()  # Hold when using anything below
_is_set, _saved = _load()
_sessions: dict[str, float] = {}  # Token -> when it expires
_failures = 0
_locked_until = 0.0


def is_set() -> bool:
    with _lock:
        return _is_set


def signed_in(token: str) -> bool:
    now = time.monotonic()
    with _lock:
        if _sessions.get(token, 0) <= now:
            _sessions.pop(token, None)
            return False
        _sessions[token] = now + SESSION_SEC
        return True


def _start_session() -> str:
    now = time.monotonic()
    for token in [t for t, expires in _sessions.items() if expires <= now]:
        del _sessions[token]
    token = secrets.token_urlsafe(32)
    _sessions[token] = now + SESSION_SEC
    return token


def _check(password, wrong_message: str):
    """Raises AuthError unless this is the current password."""
    global _failures, _locked_until
    if _saved is None:
        raise AuthError("The password file can't be read. See readme.md to reset the password")
    if time.monotonic() < _locked_until:
        raise AuthError("Too many wrong passwords. Wait a minute, then try again")
    if isinstance(password, str) and len(password) <= MAX_LENGTH:
        salt, expected = _saved
        if hmac.compare_digest(_hash(password, salt), expected):
            _failures = 0
            return
    _failures += 1
    if _failures >= MAX_FAILURES:
        _failures = 0
        _locked_until = time.monotonic() + LOCKOUT_SEC
        print(f"[WEB] {MAX_FAILURES} wrong passwords in a row, sign-in paused for {LOCKOUT_SEC}s")
    raise AuthError(wrong_message)


def sign_in(password) -> str:
    """Returns a session token, or raises AuthError."""
    with _lock:
        if not _is_set:
            raise AuthError("No password has been created yet")
        _check(password, "Wrong password")
        return _start_session()


def set_password(old, new, verify, token: str) -> str:
    """Create or change the password and sign out everyone else. Returns a new session token.

    Raises AuthError, or OSError if the file can't be written.
    """
    global _is_set, _saved
    allowed = signed_in(token)
    with _lock:
        if _is_set:
            if not allowed:
                raise AuthError("Sign in first")
            _check(old, "The old password is wrong")
        if not isinstance(new, str) or not MIN_LENGTH <= len(new) <= MAX_LENGTH:
            raise AuthError(f"The new password must be {MIN_LENGTH} to {MAX_LENGTH} characters")
        if new != verify:
            raise AuthError("The new passwords don't match")
        salt = secrets.token_bytes(16)
        saved = (salt, _hash(new, salt))
        storage.write_json(AUTH_FILE, {"salt": saved[0].hex(), "hash": saved[1].hex()})
        _is_set, _saved = True, saved
        _sessions.clear()
        return _start_session()
