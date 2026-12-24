"""Small JSON files in data/. A broken or missing file gives the default back."""
import json
import os

from config import DATA


def write_text(path, text):
    """Write to the side first, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def load(name, default):
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(name, value):
    write_text(DATA / name, json.dumps(value, indent=2, ensure_ascii=False))
