"""Saving JSON files to DATA_DIR."""
import json
import os
from pathlib import Path


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, ensure_ascii=False)
    # Write to a temp file first so a crash can't leave a half-written file.
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        os.replace(tmp, path)
    except OSError:
        # Some mounted host folders don't allow replacing an existing file, so overwrite it.
        path.write_text(text, encoding="utf-8")
        tmp.unlink(missing_ok=True)
