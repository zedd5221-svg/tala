"""What Tala does with sound: hear her name, hear where your question ends, and write it down.

All of it runs on this computer. Nothing here saves or sends sound. No Qt, so it can be tested alone.
"""
import os
import re
import tempfile
from collections import deque
from difflib import SequenceMatcher

import numpy as np

import models
from config import NOT_THE_NAME, WAKE_PHRASE, WAKE_SOUNDS

RATE = 16000
BLOCK = RATE // 10          # a tenth of a second
PAUSE = 1.2                 # this much silence ends your question
LONGEST = 20
PATIENCE = {True: 6, False: 8}      # how long to wait for a first word, after "Hey Tala" and after the keys
BEFORE = 20                 # blocks from before she noticed her name: the name itself, and maybe your first words
LEAD, EVERY, LIVES = 5, 8, 32   # blocks: heard before the speech began, between two spotters, and until one is dropped
NAME = 6                    # blocks after she woke, until the word that woke her is complete
LAST = 0.12                 # seconds from where the model hears the last syllable to its end
ANYONE, SCORE = 0.2, 3.0           # both measured, see how she hears you in noise
THRESHOLDS = {1: 0.3, 2: 0.2, 3: 0.1, 4: 0.06, 5: 0.03}     # sensitivity, from strict to eager
LANGUAGES = {"both": "en,tl", "english": "en"}


class Listener:
    """Gets the sound in blocks and gives back what happened: woken, name (its sound), level, question or nothing."""

    def __init__(self, sensitivity):
        import sentencepiece
        import sherpa_onnx
        wake = models.path("wake") + "/"
        pieces = sentencepiece.SentencePieceProcessor(model_file=wake + "bpe.model")
        tail = "-epoch-12-avg-2-chunk-16-left-64"
        with tempfile.TemporaryDirectory() as box:
            name = os.path.join(box, "phrases.txt")
            with open(name, "w", encoding="utf-8") as file:
                file.writelines(f"{' '.join(pieces.encode(phrase.upper(), out_type=str))} :{SCORE} #{THRESHOLDS[sensitivity]}\n"
                                for phrase in (WAKE_PHRASE, *WAKE_SOUNDS))
            self._spotter = sherpa_onnx.KeywordSpotter(
                tokens=wake + "tokens.txt", encoder=f"{wake}encoder{tail}.int8.onnx", decoder=f"{wake}decoder{tail}.onnx",
                joiner=f"{wake}joiner{tail}.int8.onnx", keywords_file=name, num_threads=1)

        def detector(threshold):
            vad = sherpa_onnx.VadModelConfig()
            vad.silero_vad.model = wake + "silero_vad.onnx"
            vad.silero_vad.threshold = threshold
            vad.silero_vad.min_silence_duration = 0.1       # short, because the pause is counted here
            vad.silero_vad.min_speech_duration = 0.1
            vad.sample_rate = RATE
            return sherpa_onnx.VoiceActivityDetector(vad, buffer_size_in_seconds=30)

        self._anyone, self._vad = detector(ANYONE), detector(0.5)     # maybe someone speaks, and surely someone speaks
        self._loud, self._time = 0.02, 0.0
        self.wait()

    def wait(self):
        """Only her name counts."""
        self._streams, self._recent, self._parts = [], deque(maxlen=BEFORE), None
        self._voice = -9.0

    def listen(self, called=0):
        """Now everything you say is the question. `called`: her name ended this many seconds ago."""
        self._called, self._since, self._spoke = bool(called), self._time, None
        self._vad.reset()
        self._parts = list(self._recent) if called else []
        self._cut, self._name = 0, 0
        if called:
            self._cut = max(0, sum(map(len, self._parts)) - round(called * RATE))
            self._name = len(self._parts) + NAME
        for block in self._parts[-4:]:          # you may have gone straight on to your question
            self._speech(block)

    def feed(self, block):
        self._time += len(block) / RATE
        block = self._louder(block)
        if self._parts is None:
            self._recent.append(block)
            if ago := self._called_me(block):
                self.listen(called=ago)
                return [("woken", None)]
            return []
        self._parts.append(block)
        self._speech(block)
        events = [("level", min(1.0, float(np.abs(block).max()) * 1.6))]
        if len(self._parts) == self._name:
            events.append(("name", np.concatenate(self._parts)[max(0, self._cut - RATE):]))
        silent, long = self._time - (self._spoke or 0), self._time - self._since
        if self._spoke and silent >= PAUSE or long >= LONGEST:
            events.append(("question", np.concatenate(self._parts)[self._cut:]) if self._spoke else ("nothing", None))
            self.wait()
        elif not self._spoke and long >= PATIENCE[self._called]:
            events.append(("nothing", None))
            self.wait()
        return events

    def _called_me(self, block):
        """The spotter forgets everything after 1.5 s without words, even when you are just saying her name.
        So a fresh one starts shortly before you speak, and the next one before the first can forget.
        Returns how many seconds ago her name ended, or 0."""
        for item in self._streams:
            item[0] += 1
            item[1].accept_waveform(RATE, block)
        self._streams = [item for item in self._streams if item[0] < LIVES]
        if self._hears(self._anyone, block):
            self._voice = self._time
        if self._time - self._voice < 0.3 and (not self._streams or self._streams[-1][0] >= EVERY):
            stream = self._spotter.create_stream()
            before = list(self._recent)[-LEAD - 1:]
            stream.accept_waveform(RATE, np.concatenate(before))
            self._streams.append([0, stream, len(before)])
        while ready := [item for item in self._streams if self._spotter.is_ready(item[1])]:
            self._spotter.decode_streams([stream for _, stream, _ in ready])
            for age, stream, before in ready:
                found = self._spotter.keyword_spotter.get_result(stream)
                if found.keyword:
                    ago = (age + before) * BLOCK / RATE - found.timestamps[-1] - LAST if found.timestamps else 0
                    return ago if 0.1 <= ago <= 1.5 else 0.4
        return 0

    def _speech(self, block):
        if self._hears(self._vad, block):
            self._spoke = self._time

    @staticmethod
    def _hears(vad, block):
        vad.accept_waveform(block)
        while not vad.empty():
            vad.pop()
        return vad.is_speech_detected()

    def _louder(self, block):
        """A quiet microphone, or a seat further away, is turned up."""
        self._loud = max(float(np.sqrt(np.mean(block * block))), self._loud * 0.98, 0.004)
        return np.clip(block * max(1.0, 0.1 / self._loud), -1, 1).astype(np.float32)


class Writer:
    """Whisper. It needs up to 800 MB, so it is only here while you talk with her."""

    def __init__(self):
        self._whisper, self._size = None, ""

    def load(self, size):
        if self._size != size:
            import sherpa_onnx
            self._whisper = sherpa_onnx.OfflineRecognizer.from_whisper(
                *(models.path(f"whisper/{size}-{end}") for end in ("encoder.int8.onnx", "decoder.int8.onnx", "tokens.txt")),
                language="", num_threads=4)
            self._size = size

    def write(self, sound, size, languages):
        """Your question as text. Empty when there are no words in it."""
        return question(self._text(sound, size, languages))

    def other_word(self, sound, size):
        """What woke her was a longer word, for example in "Hay, talaga?"."""
        return sounds_like_another(self._text(sound, size, "both"))

    def _text(self, sound, size, languages):
        self.load(size)
        stream = self._whisper.create_stream()
        stream.set_option("language_candidates", LANGUAGES[languages])
        stream.set_option("max_tokens_per_second", "15")        # Tagalog needs more of them than English
        stream.accept_waveform(RATE, sound)
        self._whisper.decode_stream(stream)
        return stream.result.text

    def let_go(self):
        self._whisper, self._size = None, ""


def sounds_like_another(text):
    """Whisper may write "Talaga" as "Tallaga" or "Telaga", or glue the next word to it."""
    return any(len(said) > 5 and SequenceMatcher(None, said[:len(word) + 1], word.casefold(), autojunk=False).ratio() >= 0.75
               for said in re.findall(r"\w+", text.casefold()) for word in NOT_THE_NAME)


def question(text):
    """What Whisper wrote, without the notes that it adds itself, like [Music] or (static)."""
    text = " ".join(re.sub(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*", " ", text).split()).lstrip(" ,.!?;:-")
    return text if re.search(r"[^\W\d_]{2}", text) else ""
