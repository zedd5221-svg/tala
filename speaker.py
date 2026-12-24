"""Says one text and ends. voice.py runs this in a process of its own, so that stopping is ending it.

It loads the voices first and then waits, so that it can speak at once. It reads one line of JSON
{"text", "voice", "speed", "volume"} and prints: voices [...], then "word" for each word.
"""
import json
import sys


def tell(what, value=""):
    print(what, json.dumps(value), flush=True)      # plain ASCII, so any code page will do


def choose(voices, wanted):
    """The voice you picked. Without one a female voice, because Tala is a woman's name."""
    return next((v for v in voices if v["id"] == wanted), None) or next((v for v in voices if v["gender"] == "Female"), None) or (voices or [None])[0]


def main():
    import pyttsx3
    engine = pyttsx3.init("sapi5")
    voices = [{"id": v.id, "name": v.name.split(" - ")[0], "gender": v.gender or "", "language": (v.languages or [""])[0]}
              for v in engine.getProperty("voices")]
    tell("voices", voices)
    line = sys.stdin.readline()
    if not line.strip():
        return                  # Tala quit
    job = json.loads(line)
    chosen = choose(voices, job["voice"])
    if chosen:
        engine.setProperty("voice", chosen["id"])
    engine.setProperty("rate", job["speed"])
    engine.setProperty("volume", job["volume"])
    engine.connect("started-word", lambda name=None, location=0, length=0: name and tell("word"))
    engine.say(job["text"])
    engine.runAndWait()


if __name__ == "__main__":
    main()
