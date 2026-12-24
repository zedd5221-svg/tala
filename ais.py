"""Reads and writes ais.json. One AI is one row. API keys are never in here."""
import ipaddress
import json
from urllib.parse import urlsplit

import store
from config import AIS_FILE, ROOT

DEFAULTS = {"base_url": "", "needs_key": True, "note": "", "key_page": "", "day_ends": "", "model": "", "sees": None}


def load():
    if not AIS_FILE.exists():       # the first start of Tala.exe
        store.write_text(AIS_FILE, (ROOT / "ais.json").read_text(encoding="utf-8"))
    data = json.loads(AIS_FILE.read_text(encoding="utf-8"))
    rows = data["ais"]
    for row in rows:
        row["id"], row["name"]        # a row without these is a mistake worth hearing about
        for field, value in DEFAULTS.items():
            row.setdefault(field, value)
    return rows, data.get("order", {})


def save(rows, order):
    """Keeps one AI on one line, so the file stays easy to edit by hand."""
    def lines(items):
        return ",\n    ".join(items)
    text = "{\n  \"ais\": [\n    %s\n  ],\n  \"order\": {\n    %s\n  }\n}\n" % (
        lines(json.dumps(row, ensure_ascii=False) for row in rows),
        lines(f"{json.dumps(kind)}: {json.dumps(ids)}" for kind, ids in order.items()))
    json.loads(text)
    store.write_text(AIS_FILE, text)


def is_local(base_url):
    """True for this PC or the home network. Those need no key, and http is fine there."""
    host = urlsplit(base_url).hostname or ""
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private


def clean_address(text):
    """The address as typed -> a base_url. Raises ValueError with words for the user."""
    text = text.strip()
    if not text:
        return ""
    if "://" not in text:
        text = ("http://" if is_local("http://" + text) else "https://") + text
    for ending in ("/", "/chat/completions", "/models", "/"):
        text = text.removesuffix(ending)
    try:
        parts = urlsplit(text)
        parts.port
    except ValueError:
        raise ValueError("That is not a web address.") from None
    if parts.scheme not in ("http", "https") or not parts.hostname or any(c.isspace() for c in text):
        raise ValueError("That is not a web address.")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("Leave keys and extras out of the address. The key has its own box.")
    if parts.scheme == "http" and not is_local(text):
        raise ValueError("Use https. With http, others could read your key on the way.")
    return text
