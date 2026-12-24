"""One question from the dock, from the hotkey to the answer.

    sleeping -> listening (you talk or type) -> looking (an AI works) -> speaking (the answer)

In the state "guiding" the dock belongs to guide.py. A question comes first: Guide holds still
until it is done.

The screenshot is taken when you call, before the dock takes the keyboard, so menus are still open
in it. It lives only in memory, and it is gone when the question is answered, stopped or cancelled.
"""
import asyncio
import traceback

import win32gui
from PySide6.QtCore import QObject

import ai
import eyes
import store
from dispatcher import STOPPED
from config import WAKE_PHRASE
from office_window import SOUND_FILE

SEEN_FILE = "seen.json"         # what you have been shown once


class Assistant(QObject):
    def __init__(self, dock, dispatcher, background, office, guide, voice, ears, parent=None):
        super().__init__(parent)
        self._guide, self._voice, self._ears = guide, voice, ears
        self._dock, self._dispatcher, self._net, self._office = dock, dispatcher, background, office
        self._state = "sleeping"
        self._shot = None
        self._question = ""
        self._again = ""        # a question that got no answer waits here for the next try
        self._called = False    # by voice, so the keyboard stays where it is
        self._early = None      # what you said before the screenshot was ready
        self._before = 0

        bridge = dock.bridge
        bridge.woken.connect(self.wake)
        bridge.sent.connect(self._ask)
        bridge.chosen.connect(self._first_seen)
        bridge.stopped.connect(dispatcher.stop)
        bridge.stopped.connect(voice.stop)
        bridge.typing.connect(self._type)
        bridge.talk.connect(self._talk)
        bridge.page_ready.connect(self._can_hear)
        ears.changed.connect(self._can_hear)
        ears.woken.connect(self._call)
        ears.level.connect(bridge.level)
        ears.writing.connect(lambda: bridge.hears.emit("writing"))
        ears.heard.connect(self._heard)
        ears.nothing.connect(lambda: self._heard(""))
        voice.talking.connect(bridge.talking)
        voice.word.connect(bridge.word)
        dispatcher.asking.connect(lambda on: on and voice.stop())       # a new question ends the old answer
        bridge.closed.connect(self._closed)
        guide.over.connect(self._guide_over)
        dispatcher.given.connect(self._given)
        dispatcher.news.connect(self._news)
        dispatcher.answered.connect(self._answered)
        dispatcher.said.connect(self._said)

    def wake(self):
        """The hotkey, or a click on the dock."""
        self._wake(False)

    def _call(self):
        """You said "Hey Tala", and are already saying your question."""
        if self._state == "listening":
            self._dock.bridge.hears.emit("hearing")
        elif self._state in ("opening", "first", "looking"):
            self._ears.wait()
        else:
            self._wake(True)

    def _wake(self, called):
        if self._state in ("opening", "looking"):
            return
        if self._state in ("listening", "first"):
            self.sleep()
            return
        self._voice.stop()
        self._dock.give_keyboard_back()     # it still has it on the start screen of Guide
        self._guide.hold()
        if self._dispatcher.busy:
            self._ears.wait()
            text = "I am still busy with another question. Try again in a moment."
            self._show("speaking", text=text, voice=self._voice.answers)
            self._say(text)
            return
        self._state = "opening"
        self._called, self._early = called, None
        if not called:
            self._ears.listen()
        before, front = win32gui.GetForegroundWindow(), eyes.front_window()
        self._dock.go_to(front)
        self._net.run(asyncio.to_thread(eyes.look, front), lambda done: self._looked(done, before))

    def guide_me(self):
        """The other hotkey, or the menu: pick a window to watch, or stop watching."""
        if self._state in ("opening", "looking"):
            return
        if self._state == "guiding" or self._guide.on:
            self._guide.stop()
            self.sleep()
            return
        self._shot = None
        self._ears.wait()
        self._voice.stop()
        self._dock.give_keyboard_back()
        self._state = "guiding"
        self._guide.choose(win32gui.GetForegroundWindow(), eyes.front_window())

    def _guide_over(self, why):
        if self._state == "guiding":
            self._show("speaking", text=why) if why else self.sleep()

    def _looked(self, done, before):
        note = ""
        try:
            self._shot = done.result()
        except eyes.NoLook as why:
            note = str(why)
        except Exception as error:      # for example the screen was locked just now
            traceback.print_exception(error)
            note = "The screenshot failed, so I did not look."
        self._before = before
        hears = "hearing" if self._ears.hearing else "off" if self._ears.ready else ""
        self._show("listening", title=self._shot.title if self._shot else "", note=note, question="" if self._called else self._again,
                   called=self._called, hears=hears)
        if not self._called:
            self._dock.take_keyboard(before)
        if self._early is not None:
            self._heard(self._early)

    def _type(self):
        """You rather type."""
        if self._state == "listening":
            self._ears.wait()
            self._dock.bridge.hears.emit("off" if self._ears.ready else "")
            if self._called:
                self._called = False
                self._dock.take_keyboard(self._before)

    def _talk(self):
        if self._state == "listening" and self._ears.listen():
            self._dock.bridge.hears.emit("hearing")

    def _heard(self, text):
        """What you said. Empty when you said nothing."""
        if self._state == "opening":
            self._early = text
        elif self._state != "listening":
            return
        elif text:
            self._ask(text)
        elif self._called:
            self.sleep()
        else:
            self._dock.bridge.hears.emit("off" if self._ears.ready else "")

    def _can_hear(self):
        self._dock.bridge.can_hear.emit(WAKE_PHRASE if self._ears.ready else "")
        if self._state == "listening" and not self._ears.hearing:
            self._dock.bridge.hears.emit("off" if self._ears.ready else "")

    def _ask(self, question):
        if self._state != "listening" or not question.strip():
            return
        self._ears.wait()           # you typed it, so she need not listen any more
        self._question = question
        if self._shot is None:
            self._send(None)
        elif store.load(SEEN_FILE, {}).get("screenshot"):
            self._send(self._shot.image)
        else:
            # Exactly what would be sent, not another version of it.
            self._state = "opening"
            self._net.run(asyncio.to_thread(ai.data_url, self._shot.image, ai.LONGEST),
                          lambda done: self._show("first", picture=done.result()))

    def _first_seen(self, choice):
        if self._state != "first":
            return
        if choice == "picture":
            store.save(SEEN_FILE, {**store.load(SEEN_FILE, {}), "screenshot": True})
        self._send(self._shot.image if choice == "picture" else None)

    def _send(self, image):
        self._shot = None
        self._dock.give_keyboard_back()
        self._show("looking", id="", text="One moment...", question=self._question)
        self._dispatcher.ask(self._question, image=image)

    def _closed(self):
        if self._state == "looking":
            self._dispatcher.stop()
        elif self._state != "opening":
            self.sleep()

    def sleep(self):
        """Back to what was before the question: watching, or asleep."""
        self._ears.wait()
        self._shot = None
        self._voice.stop()
        self._dock.give_keyboard_back()
        if self._guide.go_on():
            self._state = "guiding"
        else:
            self._show("sleeping")

    # ---------------------------------------------------------------- from the dispatcher

    def _given(self, ai_id):
        if self._state == "looking":
            name = self._dispatcher.name(ai_id)
            self._show("looking", id=ai_id, text=f"{name} is on it...", question=self._question)

    def _news(self, text):
        if self._state == "looking":
            self._show("looking", id=self._dock.shown("id"), text=text, question=self._question)

    def _answered(self, ai_id, text):
        if self._state == "looking":
            self._again = ""
            self._show("speaking", by=self._dispatcher.name(ai_id), text=text, voice=self._voice.answers)
        self._say(text)

    def _said(self, text):
        if self._state == "looking":
            self._again = self._question
            self._show("speaking", text=text, voice=self.aloud(text))
        self._say(text)

    def aloud(self, text):
        """Nobody who presses Stop wants to hear "Stopped"."""
        return self._voice.answers and text != STOPPED

    def _say(self, text):
        """Out loud, also when the question came from the office."""
        if self.aloud(text):
            self._voice.say(text)

    def _show(self, state, **more):
        self._state = state
        sound = None
        if self._office.isHidden() or self._office.isMinimized():      # otherwise the office makes the sounds
            saved = store.load(SOUND_FILE, {})
            sound = {"effects": saved.get("effects", True), "volume": saved.get("volume", 0.5)}
        self._dock.show_scene(state, sound=sound, guiding=self._guide.on, **more)
