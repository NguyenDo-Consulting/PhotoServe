"""Liked photos, saved by NAS path to DATA_DIR/likes.json. Liked photos are picked more often."""
import json
import os
import random
import threading
from pathlib import Path

import config
import storage

LIKES_FILE = Path(config.DATA_DIR) / "likes.json"

_lock = threading.Lock()


def _load() -> set[str]:
    try:
        data = json.loads(LIKES_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, list) or not all(isinstance(p, str) for p in data):
            raise ValueError("expected a list of paths")
        return set(data)
    except FileNotFoundError:
        return set()
    except (OSError, ValueError) as e:
        print(f"[WARN] Could not read {LIKES_FILE}, starting with no likes: {e}")
        try:
            # Keep the unreadable file so the next like doesn't overwrite it.
            os.replace(LIKES_FILE, LIKES_FILE.with_suffix(".bad"))
        except OSError:
            pass
        return set()


_liked = _load()


def is_liked(path: str) -> bool:
    with _lock:
        return path in _liked


def set_liked(path: str, liked: bool):
    """Raises OSError if the change can't be saved."""
    global _liked
    with _lock:
        updated = _liked | {path} if liked else _liked - {path}
        storage.write_json(LIKES_FILE, sorted(updated))
        _liked = updated


def choose(paths: list[str]) -> str:
    """Pick at random. A liked photo is LIKE_WEIGHT times as likely as any other."""
    with _lock:
        liked = _liked
    weights = [config.LIKE_WEIGHT if p in liked else 1 for p in paths]
    return random.choices(paths, weights=weights)[0]
