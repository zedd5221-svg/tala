"""Guide: watches the one window you picked and speaks up only when a tip is worth it.

Every 2 seconds it looks at that window, on this computer only. watch.py says when an AI should look
too; then one picture of the window goes out. The dock and a thin frame always show what is watched.
"""
import asyncio
import json
import time
import traceback
from datetime import date

from PySide6.QtCore import QObject, QTimer, Signal

import ai
import eyes
import reader
import store
import watch
from config import ASSISTANT_NAME, PROMPTS
from frame import Frame

FILE = "guide.json"
SEEN_FILE = "seen.json"
STALE = 60              # a tip that waited this long for you to stop typing is thrown away


class Guide(QObject):
    changed = Signal(bool)          # on or off, for the menu
    over = Signal(str)              # it stopped by itself or by your click, and why if you should know

    def __init__(self, dock, dispatcher, background, hotkey, voice, parent=None):
        super().__init__(parent)
        self._dock, self._dispatcher, self._net, self._hotkey, self._voice = dock, dispatcher, background, hotkey, voice
        saved = store.load(FILE, {})
        saved = saved if isinstance(saved, dict) else {}
        self._mode = "writing" if saved.get("mode") == "writing" else "coding"
        self._minutes = _between(saved.get("minutes"), 1, 15, 3)
        self._cap = _between(saved.get("cap"), 1, 500, 40)
        self._aloud = saved.get("aloud") is True        # say tips out loud; silent unless you want it
        self._day, self._used = saved.get("day"), _between(saved.get("used"), 0, 10 ** 6, 0)
        self._goal = ""                 # not saved: it may be private
        self.on = False
        self._offered = {}              # the windows you can pick from
        self._window, self._title = 0, ""
        self._watch = self._tips = None
        self._round = 0                 # answers for an earlier round are too late
        self._held = False              # while you ask something, nothing is watched
        self._looking = False
        self._reason = ""               # why the watching is paused
        self._covered = False           # the window is not the one in front
        self._place = None
        self._note = ""                 # what the last check brought
        self._image = None              # the window as it was a moment ago
        self._checking = ""             # the trigger of the check that runs
        self._soon = False              # you pressed Check now before there was a picture
        self._first = None              # the first picture, waiting for your yes
        self._tip, self._open, self._waiting = None, False, None

        dock.bridge.guided.connect(self._pressed)
        self._looks = QTimer(self, interval=2000)
        self._looks.timeout.connect(self._look)
        self._follow = QTimer(self, interval=120)
        self._follow.timeout.connect(self._keep_up)
        self._frame = Frame()

    # ---------------------------------------------------------------- choosing a window

    def choose(self, before, front):
        """Shows the start screen. The dock takes the keyboard, because you called it."""
        windows = [w for w in eyes.choices() if not eyes.blocked(w.title)]
        windows.sort(key=lambda w: w.handle != front)       # the one you work in comes first
        self._offered = {str(w.handle): w.handle for w in windows}
        if windows and front not in self._offered.values():
            front = windows[0].handle
        self._dock.go_to(front)
        self._dock.show_scene("start", windows=[{"id": str(w.handle), "title": w.title} for w in windows],
                              goal=self._goal, mode=self._mode, minutes=self._minutes, cap=self._cap, aloud=self._aloud)
        self._dock.take_keyboard(before)
        self._warm_up()                 # while you type your goal

    def _warm_up(self):
        """Loads the text reader early, so that an error in the first seconds is not missed."""
        def then(done):
            if done.exception():        # reading tries again
                traceback.print_exception(done.exception())
        if self._mode == "coding":
            self._net.run(asyncio.to_thread(reader.load), then)

    def _start(self, choice):
        window = self._offered.get(str(choice.get("window")))
        if not window:
            return
        self._goal = " ".join(str(choice.get("goal", "")).split())[:300]
        self._mode = "writing" if choice.get("mode") == "writing" else "coding"
        self._minutes = _between(choice.get("minutes"), 1, 15, self._minutes)
        self._cap = _between(choice.get("cap"), 1, 500, self._cap)
        self._aloud = choice.get("aloud") is True
        self._save()
        self._window, self._title = window, eyes.title(window)
        self._watch, self._tips = watch.Watch(self._minutes, self._mode == "coding"), watch.Tips()
        self._offered = {}
        self._reason = self._note = ""
        self._covered, self._place = False, None
        self._round += 1
        self.on = True
        self._dock.give_keyboard_back(window)
        self.show()
        self._warm_up()
        self._looks.start()
        self._follow.start()
        self._keep_up()
        self._look()
        self.changed.emit(True)

    def stop(self):
        """Nothing is watched any more, and what was seen is gone."""
        was_on, self.on = self.on, False
        self._round += 1
        self._looks.stop()
        self._follow.stop()
        self._frame.hide()
        self._dispatcher.stop_check()
        self._image = self._first = self._tip = self._waiting = self._watch = None
        self._checking, self._held, self._soon, self._offered = "", False, False, {}
        if was_on:
            self._voice.stop()
            self.changed.emit(False)

    def close(self):
        self.stop()
        self._frame.close()

    # ---------------------------------------------------------------- you ask something meanwhile

    def hold(self):
        """Your own question comes first: no watching until it is done."""
        if self.on:
            self._held = True
            self._image = self._first = self._waiting = None
            self._frame.hide()
            self._dispatcher.stop_check()
            self._watch.look_away(time.monotonic())

    def go_on(self):
        """Back to watching. False when Guide is off."""
        if self.on:
            self._held = False
            self.show()
        return self.on

    # ---------------------------------------------------------------- watching

    def _keep_up(self):
        """Several times a second: the frame follows the window, and a tip waits until you stop typing."""
        if self._held:
            return
        reason = eyes.why_not_visible(self._window)
        if reason == eyes.GONE:
            self.stop()
            self.over.emit("The window closed, so I stopped watching.")
            return
        if reason:
            self._covered = True
            self._pause(reason)
        else:
            if self._covered:
                self._covered, self._reason = False, ""
                self.show()
                self._looks.start()
                self._look()
            place = eyes.place(self._window)
            if place and not self._reason:
                self._frame.show(place)
            if place != self._place:
                self._place = place
                self._dock.go_to(self._window)
        if self._waiting:
            tip, since = self._waiting
            if time.monotonic() - since > STALE:
                self._waiting = None
            elif not reason and not self._typing():
                self._waiting = None
                self._tip, self._open = tip, False
                self._tips.give(tip)
                self.show()
                if self._aloud:
                    self._voice.say(tip["hint"])

    def _pause(self, reason):
        self._frame.hide()
        self._image, self._soon = None, False
        self._watch.look_away(time.monotonic())
        if reason != self._reason:
            self._reason = reason
            self.show()

    def _look(self):
        if self._held or self._looking or eyes.why_not_visible(self._window):
            return
        self._looking = True
        this = self._round

        def look():
            shot = eyes.look(self._window, only=True)
            return shot, watch.shrink(shot.image)

        def then(done):
            self._looking = False
            if this != self._round or self._held or self._covered:
                return
            try:
                shot, small = done.result()
            except eyes.NoLook as why:
                self._pause(str(why))
                return
            except Exception as error:
                traceback.print_exception(error)
                self._pause("The picture failed.")
                return
            if self._reason:            # say so and show the frame first, then look again
                self._reason = ""
                self.show()
                return
            now = time.monotonic()
            self._image = shot.image
            self._watch.see(small, now)
            if shot.title != self._title:
                self._title = shot.title
                self.show()
            if self._watch.should_read(now):
                self._read(shot.image, this)
            if self._soon:
                self._soon = False
                self._check("asked")
            else:
                self._maybe_check()
        self._net.run(asyncio.to_thread(look), then)

    def _read(self, image, this):
        self._watch.reading(time.monotonic())

        def then(done):
            if this != self._round:
                return
            try:
                self._watch.read(done.result())
            except Exception as error:          # watching goes on without the error words
                traceback.print_exception(error)
        self._net.run(asyncio.to_thread(reader.lines, image), then)

    def _typing(self):
        return time.monotonic() - self._hotkey.last_key < watch.TYPING

    # ---------------------------------------------------------------- asking an AI

    def _maybe_check(self):
        if self._checking or self._tip or self._waiting or self._first:
            return
        why = self._watch.trigger(time.monotonic(), self._hotkey.last_key)
        if why and self._left() > 0:
            self._check(why)
        elif why:
            self._watch.checked(time.monotonic(), True)
            self._say(self._used_up())

    def _check(self, why):
        if self._image is None:
            self._soon = True           # the next look is less than 2 seconds away
            self._say("One moment...")
            return
        self._watch.checked(time.monotonic(), why != "asked")
        self._note = ""
        if store.load(SEEN_FILE, {}).get("guide"):
            self._send(self._image, why)
            return
        image, this = self._image, self._round
        self._first = image, why

        def then(done):
            if this == self._round and self._first and not self._held:
                self._dock.show_scene("first", guide=True, title=self._title, picture=done.result())
        self._net.run(asyncio.to_thread(ai.data_url, image, ai.LONGEST), then)

    def _send(self, image, why):
        self._first, self._checking = None, why
        prompt = watch.fill((PROMPTS / "guide.txt").read_text(encoding="utf-8"), ASSISTANT_NAME=ASSISTANT_NAME,
                            MODE=self._mode, GOAL=self._goal or "not said", TRIGGER=watch.TRIGGERS[why], LAST_TIPS=self._tips.last())
        this = self._round

        def report(ai_id, answer, problem):
            if ai_id:
                self._count()
            if this != self._round:
                return
            self._checking = ""
            if self._held:
                return
            tip = watch.read_reply(answer) if answer else None
            if tip and self._tips.wanted(tip):
                self._waiting = tip, time.monotonic()
                self._keep_up()
            elif problem:
                self._say(problem)
            elif answer is None:        # broken off for a question of yours
                self._say("Your question came first, so I stopped this check." if why == "asked" else "")
            else:
                self._say("I see nothing to fix." if why == "asked" else "")
        self.show()
        self._dispatcher.check(self._mode, prompt, image, report)

    # ---------------------------------------------------------------- the buttons

    def _pressed(self, what, text):
        if what == "start":
            try:
                choice = json.loads(text)
            except ValueError:
                return
            if isinstance(choice, dict) and not self.on:
                self._start(choice)
        elif not self.on:
            return
        elif what == "check" and not (self._soon or self._reason or self._checking or self._first or self._tip or self._waiting):
            if self._left() <= 0:
                self._say(self._used_up())
            else:
                self._check("asked")
        elif what == "stop":
            self.stop()
            self.over.emit("")
        elif what == "send" and self._first:
            store.save(SEEN_FILE, {**store.load(SEEN_FILE, {}), "guide": True})
            self._send(*self._first)
        elif what == "skip" and self._first:
            self._first = None
            self._say("Nothing was sent.")
        elif self._tip and what == "show":
            self._open = True
            self._voice.stop()
            self.show()
        elif self._tip and what in ("got", "bad"):
            tip, self._tip = self._tip, None
            self._voice.stop()
            hidden = self._tips.close(tip, what == "got")
            self._say(f"No more \"{watch.KINDS[tip['kind']]}\" tips this time." if hidden else "")

    # ---------------------------------------------------------------- what the dock shows

    def _say(self, note):
        self._note = note
        self.show()

    def show(self):
        if self._held or not self.on or self._first:
            return
        paused = bool(self._reason)
        if self._tip:
            tip = self._tip
            self._dock.show_scene("tip", title=self._title, paused=paused, kind=watch.KINDS[tip["kind"]], where=tip["where"],
                                  hint=tip["hint"], fix=tip["fix"] if self._open else "", more=bool(tip["fix"]) and not self._open)
        else:
            status = "Checking..." if self._checking else f"Paused: {self._reason}" if paused else self._note
            self._dock.show_scene("watching", title=self._title, status=status, busy=bool(self._checking), paused=paused)

    # ---------------------------------------------------------------- counting

    def _left(self):
        if self._day != date.today().isoformat():
            self._day, self._used = date.today().isoformat(), 0
        return self._cap - self._used

    def _used_up(self):
        return f"All {self._cap} checks for today are used."

    def _count(self):
        self._left()
        self._used += 1
        self._save()

    def _save(self):
        store.save(FILE, {"mode": self._mode, "minutes": self._minutes, "cap": self._cap, "aloud": self._aloud, "day": self._day, "used": self._used})


def _between(value, least, most, otherwise):
    try:
        return max(least, min(most, int(value)))
    except (TypeError, ValueError, OverflowError):
        return otherwise
