"""When may an AI work again? Reads what a service says in a 429 answer. No Qt in here."""
import math
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from datetime import time as clock_time
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

FIRST, LONGEST = 60, 3600           # without any hint: 60 s, then doubled each time, up to 1 hour
MONTH = 31 * 86400
UNITS = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400}
PIECE = r"(\d+(?:\.\d+)?)\s*(ms|[dhms])"
AGAIN = re.compile(r"(?:retry|again) (?:in|after):?\s+((?:\d+(?:\.\d+)?\s*(?:ms|[dhms])[a-z]*[\s,]*)+)", re.I)
PER_DAY = re.compile(r"per.?day|daily|\b[RT]PD\b", re.I)


@dataclass
class Limit:
    told: float | None = None       # seconds, from the Retry-After or the reset headers
    hint: float | None = None       # seconds, from the words of the error
    daily: bool = False             # the whole day is used up, not just this minute
    most: int | None = None         # requests a day, if the service said so
    never: bool = False             # this model has no free requests at all


def read(headers, data):
    """`data` is the body of the answer, `headers` any mapping with lower-case lookups."""
    if isinstance(data, list) and data:         # Gemini wraps its error in a list
        data = data[0]
    error = data.get("error", data) if isinstance(data, dict) else {}
    error = error if isinstance(error, dict) else {"message": error}
    words = str(error.get("message") or "")

    # OpenRouter also puts the headers in the body, when it passes on an error.
    about = error.get("metadata")
    extra = about.get("headers") if isinstance(about, dict) else None
    heads = {str(k).lower(): str(v) for k, v in (extra.items() if isinstance(extra, dict) else ())}
    heads.update({k.lower(): v for k, v in headers.items()})

    limit = Limit(told=_seconds(heads.get("retry-after", "")) or _reset(heads))
    limit.daily = bool(PER_DAY.search(words))
    again = AGAIN.search(words)
    limit.hint = _seconds(again.group(1)) if again else None

    # Gemini explains itself in "details".
    details = error.get("details")
    for part in details if isinstance(details, list) else ():
        if not isinstance(part, dict):
            continue
        limit.hint = _seconds(str(part.get("retryDelay", ""))) or limit.hint
        broken = part.get("violations")
        for rule in broken if isinstance(broken, list) else ():
            name = str(rule.get("quotaId", "")) if isinstance(rule, dict) else ""
            if "PerDay" in name:
                limit.daily = True
                if "Requests" in name:
                    limit.most = _whole(rule.get("quotaValue"))

    if limit.daily and not limit.most:
        said = re.search(r"requests per day \(RPD\): Limit (\d+)", words)       # Groq
        limit.most = _whole(said.group(1) if said else heads.get("x-ratelimit-limit") if "per-day" in words else None)
    limit.never = bool(re.search(r"\blimit: 0\b", words))
    return limit


def rest(limit, day_ends, tries, now=None):
    """How many seconds to rest, and whether that is only a guess."""
    if limit.told:
        return limit.told, False
    # For a used-up day Gemini still says "retry in 30 s". Its own midnight is the truth.
    if (limit.daily or limit.never) and day_ends:
        return until_midnight(day_ends, now), False
    if limit.hint:
        return limit.hint, False
    return min(LONGEST, FIRST * 2 ** min(tries, 10)), True


def today(day_ends, now=None):
    """The date where this service starts its new day. Without a place, the date here."""
    return _there(day_ends, now).date().isoformat()


def until_midnight(day_ends, now=None):
    there = _there(day_ends, now)
    midnight = datetime.combine(there.date() + timedelta(days=1), clock_time(), there.tzinfo)
    return midnight.timestamp() - there.timestamp() + 1       # surely past it


def _there(day_ends, now):
    try:
        zone = ZoneInfo(day_ends) if day_ends else None
    except (KeyError, ValueError, OSError):     # a typing mistake in ais.json
        zone = None
    return datetime.fromtimestamp(time.time() if now is None else now, zone).astimezone(zone)


def _reset(heads):
    """The reset headers. Groq sends one for requests and one for tokens, so look which ran out."""
    every, empty = [], []
    for name, value in heads.items():
        if re.fullmatch(r"(x-)?ratelimit-reset(-.+)?", name):
            seconds = _seconds(value)
            if seconds:
                every.append(seconds)
                if _whole(heads.get(name.replace("reset", "remaining"))) == 0:
                    empty.append(seconds)
    return max(empty) if empty else min(every, default=None)


def _seconds(text):
    """Seconds from now: "60", "2m59.5s", "5 minutes", a date, or a moment since 1970. None if unclear."""
    text = text.strip()
    try:
        number = float(text)
        if number > 1e11:           # milliseconds since 1970
            number = number / 1000 - time.time()
        elif number > 1e9:          # seconds since 1970
            number -= time.time()
    except ValueError:
        if re.match(PIECE + r"[a-z]*([\s,]*\d|[\s,]*$)", text, re.I):
            number = sum(float(n) * UNITS[unit.lower()] for n, unit in re.findall(PIECE, text, re.I))
        else:
            number = _date(text)
    if number is None or not math.isfinite(number) or number > MONTH:
        return None
    return max(1.0, number)


def _date(text):
    for reader in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            when = reader(text)
        except (ValueError, TypeError):
            continue
        return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).timestamp() - time.time()
    return None


def _whole(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
