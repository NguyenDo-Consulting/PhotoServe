"""Connecting to the NAS, and the NAS settings changed from the dashboard.

The settings, including the password, are saved to DATA_DIR/nas.json.

Newer NAS units need SMB 2 or 3 and older ones, like the Drobo, only speak SMB 1. No single
library covers both, so the modern one is tried first and the old one is the fallback.
"""
import io
import json
import re
import socket
import threading
from pathlib import Path
from typing import NamedTuple

import smbclient
from smb.SMBConnection import SMBConnection
from smbprotocol.exceptions import AccessDenied, LogonFailure, SMBAuthenticationError

import config
import storage

NAS_FILE = Path(config.DATA_DIR) / "nas.json"
TIMEOUT_SEC = 10
MAX_FOLDERS = 100
MAX_SKIP = 100
DEFAULT_SKIP = ("@eaDir", ".DS_Store", "Thumbs.db")


class NasSettings(NamedTuple):
    host: str
    share: str
    user: str
    password: str
    folders: tuple[str, ...]
    skip: tuple[str, ...] = DEFAULT_SKIP  # Names of folders and files to leave out


NOT_SET_UP = NasSettings("", "", "", "", ())


class LoginError(Exception):
    pass


# ---- Settings ----

def _text(data: dict, name: str) -> str:
    value = data.get(name)
    if not isinstance(value, str) or len(value) > 255 or not value.isprintable():
        raise ValueError(f"{name} isn't valid")
    return value


def _clean_skip(names) -> tuple[str, ...]:
    if not isinstance(names, (list, tuple)) or not all(isinstance(n, str) for n in names):
        raise ValueError("skip must be a list")
    clean = {}
    for name in filter(None, (n.strip() for n in names)):
        if len(name) > 255 or not name.isprintable() or re.search(r"[/\\]", name):
            raise ValueError(f"Enter just the name to skip, without slashes: {name[:100]}")
        clean.setdefault(name.casefold(), name)  # Capital letters don't matter, as on the NAS
    if len(clean) > MAX_SKIP:
        raise ValueError(f"Enter up to {MAX_SKIP} names to skip")
    return tuple(clean.values())


def _validate(data) -> NasSettings:
    """Returns clean settings, or raises ValueError."""
    if not isinstance(data, dict):
        raise ValueError("NAS settings must be an object")
    host = _text(data, "host").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", host):
        raise ValueError("Enter the NAS address, such as 192.168.1.24")
    share = _text(data, "share").strip().strip("/\\")
    if not share or re.search(r'[/\\:*?"<>|]', share):
        raise ValueError("Enter just the share name, without slashes")
    folders = data.get("folders")
    if not isinstance(folders, list) or not all(isinstance(f, str) for f in folders):
        raise ValueError("folders must be a list")
    clean = []
    for folder in folders:
        parts = [p for p in folder.strip().replace("\\", "/").split("/") if p]
        if ".." in parts or len(folder) > 1000 or not folder.isprintable():
            raise ValueError(f"This folder isn't valid: {folder[:100]}")
        path = "/" + "/".join(parts)
        if folder.strip() and path not in clean:
            clean.append(path)
    if not 0 < len(clean) <= MAX_FOLDERS:
        raise ValueError(f"Enter 1 to {MAX_FOLDERS} folders. Use / for the whole share")
    skip = _clean_skip(data.get("skip", DEFAULT_SKIP))  # Not in files saved by older versions
    return NasSettings(host, share, _text(data, "user").strip(), _text(data, "password"), tuple(clean), skip)


def _load() -> NasSettings:
    try:
        return _validate(json.loads(NAS_FILE.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        print(f"[WARN] Could not read {NAS_FILE}, so the NAS isn't set up: {e}")
    return NOT_SET_UP


_lock = threading.Lock()
_settings = _load()


def get() -> NasSettings:
    with _lock:
        return _settings


def get_public() -> dict:
    """Settings for the dashboard, with only whether there is a password, not the password itself."""
    current = get()._asdict()
    current["has_password"] = bool(current.pop("password"))
    return current


def _from_form(data) -> NasSettings:
    """Validates settings sent by the dashboard, filling in the saved password if it was left blank."""
    old = get()
    if isinstance(data, dict) and not data.get("password"):
        # A blank password means "keep the saved one", except for guest access (no user name).
        data = {**data, "password": old.password if data.get("user") else ""}
        # Never send the saved password to a different server than the one it was entered for.
        if data["password"] and str(data.get("host")).strip().lower() != old.host.lower():
            raise ValueError("The NAS address changed, so enter the password again")
    return _validate(data)


def test(data) -> str:
    """Try the settings without saving them. Returns the protocol used, or raises ValueError."""
    return _check(_from_form(data))


def save(data):
    """Check the settings against the NAS, then write to disk and apply.

    Raises ValueError with a message for the user, or OSError if the file can't be written.
    """
    global _settings
    new = _from_form(data)
    _check(new)
    with _lock:
        storage.write_json(NAS_FILE, new._asdict())
        _settings = new


def _check(settings: NasSettings) -> str:
    try:
        conn, protocol = _connect(settings)
    except LoginError:
        raise ValueError("The NAS didn't accept that user name and password") from None
    except Exception as e:
        print(f"[NAS] Check failed: {e}")
        raise ValueError(f"Couldn't connect to a NAS at {settings.host}") from None
    try:
        for folder in settings.folders:
            try:
                conn.list(folder)
            except Exception as e:
                print(f"[NAS] Check failed for '{folder}': {e}")
                raise ValueError(f"Couldn't open {folder} on the share {settings.share}") from None
    finally:
        conn.close()
    return protocol


# ---- Connections ----

class ModernConnection:
    """SMB 2 and 3."""

    def __init__(self, settings: NasSettings):
        self._root = rf"\\{settings.host}\{settings.share}"
        # A private cache, so connections in different threads don't share or close each other's.
        self._options = {"connection_cache": {}}
        try:
            smbclient.register_session(
                settings.host, username=settings.user or "guest", password=settings.password,
                connection_timeout=TIMEOUT_SEC, auth_protocol="ntlm",
                require_signing=bool(settings.user),  # Guests can't sign
                **self._options)
        except (AccessDenied, LogonFailure, SMBAuthenticationError) as e:
            self.close()
            raise LoginError(str(e)) from e
        except Exception:
            self.close()
            raise

    def _path(self, path: str) -> str:
        return self._root + path.rstrip("/").replace("/", "\\")

    def list(self, folder: str) -> list[tuple[str, bool]]:
        """Names in a folder, and whether each one is a folder."""
        return [(e.name, e.is_dir()) for e in smbclient.scandir(self._path(folder), **self._options)]

    def read(self, path: str) -> bytes:
        with smbclient.open_file(self._path(path), mode="rb", share_access="r", **self._options) as file:
            return file.read()

    def close(self):
        smbclient.reset_connection_cache(fail_on_error=False, **self._options)


class LegacyConnection:
    """SMB 1, for older NAS units such as the Drobo."""

    def __init__(self, settings: NasSettings, port: int, ntlm_v2: bool):
        self._share = settings.share
        domain, _, user = settings.user.rpartition("\\")
        self._conn = SMBConnection(user, settings.password, "photoserve", "*SMBSERVER", domain=domain,
                                   use_ntlm_v2=ntlm_v2, is_direct_tcp=port == 445)
        try:
            accepted = self._conn.connect(settings.host, port, timeout=TIMEOUT_SEC)
        except Exception:
            self.close()
            raise
        if not accepted:
            self.close()
            raise LoginError("The NAS refused the login")

    def list(self, folder: str) -> list[tuple[str, bool]]:
        return [(e.filename, e.isDirectory) for e in self._conn.listPath(self._share, folder)]

    def read(self, path: str) -> bytes:
        buf = io.BytesIO()
        self._conn.retrieveFile(self._share, path, buf)
        return buf.getvalue()

    def close(self):
        self._conn.close()


_METHODS = {
    "SMB 2/3": ModernConnection,
    "SMB 1": lambda s: LegacyConnection(s, 445, True),
    "SMB 1, old login": lambda s: LegacyConnection(s, 445, False),
    "SMB 1 over NetBIOS": lambda s: LegacyConnection(s, 139, True),
    "SMB 1 over NetBIOS, old login": lambda s: LegacyConnection(s, 139, False),
}
_working: tuple[NasSettings, str] | None = None  # What worked last time, to skip the search


def _is_open(host: str, port: int) -> bool:
    try:
        socket.create_connection((host, port), TIMEOUT_SEC).close()
        return True
    except OSError:
        return False


def connect(settings: NasSettings | None = None) -> ModernConnection | LegacyConnection:
    """Raises LoginError if the NAS refuses the login, or another exception if it can't be reached."""
    return _connect(settings or get())[0]


def _connect(settings: NasSettings) -> tuple[ModernConnection | LegacyConnection, str]:
    global _working
    if settings == NOT_SET_UP:
        raise ConnectionError("The NAS isn't set up yet. Go to Settings > NAS on the dashboard")
    working = _working
    if working and working[0] == settings:
        try:
            return _METHODS[working[1]](settings), working[1]
        except Exception:
            _working = None  # Search again, in case the NAS was upgraded

    if _is_open(settings.host, 445):
        names = ["SMB 2/3", "SMB 1", "SMB 1, old login"]
    elif _is_open(settings.host, 139):
        names = ["SMB 1 over NetBIOS", "SMB 1 over NetBIOS, old login"]
    else:
        raise ConnectionError(f"Could not reach the NAS at {settings.host} (ports 445/139)")

    error = None
    for name in names:
        try:
            conn = _METHODS[name](settings)
        except Exception as e:
            print(f"[NAS] {name} didn't work: {e}")
            error = e
            if name == "SMB 2/3" and isinstance(e, LoginError):
                break  # It speaks the modern protocol, so the login itself is wrong
            continue
        print(f"[NAS] Connected to {settings.host} using {name}")
        _working = (settings, name)
        return conn, name
    raise error
