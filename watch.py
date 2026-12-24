"""Guide's rules: when is a check worth it, and which tips may be shown. No windows, no AI, no Qt.

Times are in seconds, from any clock that only goes forward.
"""
import json
import re
from collections import Counter
from difflib import SequenceMatcher

import numpy as np
from PIL import Image

SIZE = (320, 180)
STEP = 12               # a grey pixel that changed by more than this has changed
ALMOST_NOTHING = 6      # a blinking cursor changes 4 or 5 of them, three typed letters 8 or more
SETTLED = 1.5           # nothing moves any more: two looks in a row are the same
TYPING = 3              # a key was pressed this short ago
PAUSED = 8
STUCK = 4 * 60
READ_EVERY = 10

ERROR = re.compile(r"error|exception|fail(ed|ure)|undefined|not defined|traceback|fatal", re.I)
NO_ERROR = re.compile(r"\b(0|no|without) (errors?|failed|failures?|exceptions?)\b", re.I)
KINDS = {"error": "Error", "bug": "Possible bug", "security": "Security", "grammar": "Grammar",
         "clarity": "Unclear", "source": "Needs a source"}
TRIGGERS = {"error": "a new error word appeared in the window", "paused": "they changed something and then paused",
            "stuck": "they have been at the same spot for 4 minutes", "asked": "they pressed Check now"}


def shrink(image):
    """Small and grey, enough to see that something changed but not what."""
    return np.asarray(image.convert("L").resize(SIZE, Image.Resampling.BOX), dtype=np.int16)


def differ(a, b):
    return int((np.abs(a - b) > STEP).sum()) > ALMOST_NOTHING


class Watch:
    """Sees the small pictures and the error lines, and says when to ask an AI."""

    def __init__(self, minutes, coding):
        self.gap, self.coding = minutes * 60, coding
        self._still = self._checked = None      # the picture since it last moved, and at the last check
        self._moved = self._checked_at = 0.0
        self._last = None                       # the last automatic check
        self._read_at, self._unread = None, True
        self._lines = None                      # error lines seen so far
        self._error = False                     # a new one is on the screen
        self._asked_here = False                # this spot had its check
        self._away = None

    def see(self, small, now):
        if self._away is not None:              # time in another window does not count
            self._moved += now - self._away
            self._away = None
        if self._still is None:
            self._still = self._checked = small
            self._moved = self._checked_at = now
        elif differ(small, self._still):
            self._still, self._moved = small, now
            self._unread, self._asked_here = True, False

    def look_away(self, now):
        if self._away is None and self._still is not None:
            self._away = now

    def should_read(self, now):
        """Reading is slow, so only at the start, and after a change that settled, but not too often."""
        if not self.coding or self._still is None:
            return False
        if self._read_at is None:
            return True
        return self._unread and now - self._moved >= SETTLED and now - self._read_at >= READ_EVERY

    def reading(self, now):
        self._unread, self._read_at = False, now

    def read(self, lines):
        """The lines of the window. Only error words count, and what they say goes nowhere."""
        found = [re.sub(r"\W+", " ", line).strip().casefold() for line in lines
                 if ERROR.search(NO_ERROR.sub("", line))]
        if self._lines is None:
            self._lines = found                 # what was there before you started is not new
        new = [line for line in found if not any(_alike(line, old) > 0.85 for old in self._lines)]
        self._lines = (self._lines + new)[-300:]
        self._error = bool(new) or self._error and bool(found)

    def trigger(self, now, last_key):
        """Why an AI should look now, or None."""
        if self._still is None or self._away is not None or now - last_key < TYPING:
            return None
        if self._last is not None and now - self._last < self.gap:
            return None
        if self._error:
            return "error"
        quiet = now - max(self._moved, last_key)
        if quiet >= PAUSED and last_key > self._checked_at and differ(self._still, self._checked):
            return "paused"
        if now - self._moved >= STUCK and not self._asked_here:
            return "stuck"
        return None

    def checked(self, now, automatic):
        self._checked, self._checked_at = self._still, now
        self._error, self._asked_here = False, True
        if automatic:
            self._last = now


class Tips:
    """What was said in this session, so that nothing comes twice."""

    def __init__(self):
        self._given = []                # [tip, how it ended], the newest last
        self._not_useful = Counter()

    def wanted(self, tip):
        return self._not_useful[tip["kind"]] < 2 and not any(self._same(tip, old) for old, _ in self._given)

    def give(self, tip):
        self._given.append([tip, "still open"])

    def close(self, tip, useful):
        """Returns True when this kind of tip is hidden from now on."""
        for entry in self._given:
            if entry[0] is tip:
                entry[1] = "closed" if useful else "not useful"
        if not useful:
            self._not_useful[tip["kind"]] += 1
        return self._not_useful[tip["kind"]] == 2 and not useful

    def last(self, count=5):
        return "; ".join(f"{n}. {tip['kind']}{', ' + tip['where'] if tip['where'] else ''}: {tip['hint']} ({end})"
                         for n, (tip, end) in enumerate(self._given[-count:], 1)) or "none"

    @staticmethod
    def _same(a, b):
        if a["kind"] != b["kind"]:
            return False
        place = bool(a["where"]) and a["where"].casefold() == b["where"].casefold()
        return _alike(a["hint"].casefold(), b["hint"].casefold()) >= (0.4 if place else 0.6)


def read_reply(text):
    """The tip in an AI's reply, or None. Anything that is not the JSON we asked for is silence."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        reply = json.loads(text)
    except ValueError:
        return None
    if not isinstance(reply, dict) or reply.get("speak") is not True:
        return None
    if not isinstance(reply.get("kind"), str) or reply["kind"] not in KINDS:
        return None
    tip = {"kind": reply["kind"]}
    for part, most in (("where", 80), ("hint", 500), ("fix", 1500)):
        value = reply.get(part)
        tip[part] = value.strip()[:most] if isinstance(value, str) else ""
    return tip if tip["hint"] else None


def fill(prompt, **words):
    """Puts the words in all at once, so a goal with {TRIGGER} in it stays a goal."""
    return re.sub(r"\{([A-Z_]+)\}", lambda m: str(words.get(m.group(1), m.group(0))), prompt)


def _alike(a, b):
    return SequenceMatcher(None, a, b, autojunk=False).ratio()
