"""Tala's ears, in a process of their own: the microphone, her name, and your question as text.

ears.py runs this only while the microphone is on, so ending it turns the microphone off for certain.
Sound stays in the memory of this process, and only text goes back. It reads lines of JSON:
first the settings, then {"do": "listen" | "wait" | "practice"}. It prints lines like: woken "".
"""
import json
import os
import queue
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import models
from hearing import BLOCK, RATE, Listener, Writer

KEEP = 180          # seconds that Whisper stays in memory after your last question
MISSING = "Her speech files are not on this computer yet."
NO_MICROPHONE = "I cannot use the microphone. Check that it is plugged in, and that Windows allows apps to use it (Privacy, Microphone)."
GONE = "The microphone stopped. I will try again in a moment."
_one_at_a_time = threading.Lock()


def tell(what, value=""):
    with _one_at_a_time:
        print(what, json.dumps(value), flush=True)


def microphones():
    """Full names, as Windows shows them, and the number to open. The short names are cut off after 31 letters."""
    import sounddevice
    kinds = [api["name"] for api in sounddevice.query_hostapis()]
    inputs = [(kinds[d["hostapi"]], d["name"], d["index"]) for d in sounddevice.query_devices() if d["max_input_channels"]]
    short = {name: index for kind, name, index in inputs if kind == "MME"}
    return {name: short[name[:31]] for kind, name, _ in inputs if kind == "Windows WASAPI" and name[:31] in short}


class Ears:
    def __init__(self, settings, todo):
        self._todo = todo
        self._size, self._languages = settings["size"], settings["languages"]
        self._listener, self._writer = Listener(settings["sensitivity"]), Writer()
        self._worker = ThreadPoolExecutor(1)        # Whisper works here, so she keeps hearing you meanwhile
        self._turn, self._practice, self._used = 0, False, None

    def do(self, job):
        if job["do"] == "practice":
            self._practice = job["on"]
        else:
            if job.get("turn", self._turn) != self._turn:
                return                  # a doubt about an earlier call
            self._turn += 1             # what is still being written down does not count any more
            if "turn" in job:
                tell("nothing")
            if job["do"] == "listen":
                self._start()
                self._listener.listen()
            else:
                self._listener.wait()

    def hear(self, block):
        if self._practice:
            tell("level", round(min(1.0, float(np.abs(block).max()) * 1.6), 2))
        for what, value in self._listener.feed(block):
            if what == "question":
                tell("writing")
                self._worker.submit(self._write, value, self._turn)
            elif what == "name":
                if not self._practice:
                    self._worker.submit(self._doubt, value, self._turn)
            elif what == "level":
                if not self._practice:
                    tell("level", round(value, 2))
            else:
                tell(what)
                if what == "woken" and not self._practice:
                    self._start()
        if self._used and time.monotonic() - self._used > KEEP:
            self._used = None
            self._worker.submit(self._writer.let_go)

    def _start(self):
        self._turn, self._used = self._turn + 1, time.monotonic()
        self._worker.submit(self._writer.load, self._size)      # while you are still talking

    def _doubt(self, sound, turn):
        """While you are still talking."""
        if turn == self._turn and self._writer.other_word(sound, self._size):
            self._todo.put({"do": "wait", "turn": turn})

    def _write(self, sound, turn):
        try:
            text = self._writer.write(sound, self._size, self._languages) if turn == self._turn else ""
        except Exception as error:
            print(f"writing failed: {type(error).__name__}: {error}", file=sys.stderr)
            text = ""
        if turn == self._turn:
            tell("text", text)


def main():
    line = sys.stdin.readline()
    if not line.strip():
        return 0
    settings, todo = json.loads(line), queue.Queue()
    if not (models.here("wake") and models.here(settings["size"])):
        tell("problem", MISSING)
        return 2
    ears = Ears(settings, todo)

    def orders():
        for line in sys.stdin:
            todo.put(json.loads(line))
        todo.put(None)          # Tala quit

    import sounddevice
    try:
        found = microphones()
        tell("microphones", list(found))
        for _ in range(3):          # just after the computer slept, a microphone can open and still give no sound
            first = threading.Event()
            stream = sounddevice.InputStream(samplerate=RATE, blocksize=BLOCK, channels=1, dtype="float32", device=found.get(settings["microphone"]),
                                             callback=lambda sound, *_, first=first: (first.set(), todo.put(sound[:, 0].copy())))
            stream.start()
            if first.wait(2):
                break
            print("microphone: no sound yet, opening it again", file=sys.stderr)
            stream.close()
    except (sounddevice.PortAudioError, ValueError) as error:
        print(f"microphone: {error}", file=sys.stderr)
        tell("problem", NO_MICROPHONE)
        return 1
    if not first.is_set():
        tell("problem", GONE)
        return 1
    threading.Thread(target=orders, daemon=True).start()
    with stream:
        tell("ready")
        while True:
            try:
                item = todo.get(timeout=4)
            except queue.Empty:
                print("microphone: it stopped giving sound", file=sys.stderr)
                tell("problem", GONE)
                return 1
            if item is None:
                return 0
            ears.do(item) if isinstance(item, dict) else ears.hear(item)


def run():
    code = main()
    sys.stdout.flush()
    os._exit(code)          # do not wait for Whisper


if __name__ == "__main__":
    run()
