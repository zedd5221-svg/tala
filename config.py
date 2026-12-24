"""The few names you may want to change."""
import os
import sys
from pathlib import Path

ASSISTANT_NAME = "Tala"
WAKE_PHRASE = "Hey Tala"
# How the same words sound with other accents. The model knows American English, where a soft T is a D.
WAKE_SOUNDS = ["Hey Dala", "Hey Dolla", "Hey Dulla", "Hey Tulla", "Hey Tolla", "Hey Talla"]
NOT_THE_NAME = ["Talaga", "Dalaga"]        # everyday words that begin like it

# No screenshot while one of these is in the title of a window you can see. Big or small letters are the same.
BLOCKED_TITLES = ["bank", "GCash", "Maya", "password", "Bitwarden", "1Password"]

FROZEN = getattr(sys, "frozen", False)      # she runs as Tala.exe, made by build.py
ROOT = Path(__file__).resolve().parent
# Everything she writes is here: next to Tala.exe, or in this folder.
HOME = Path(os.environ.get("TALA_HOME") or (Path(sys.executable).parent if FROZEN else ROOT))
WEB = ROOT / "web"
PROMPTS = ROOT / "prompts"
DATA = HOME / "data"          # written by the app: sound settings, request counts and cooldowns
AIS_FILE = HOME / "ais.json"  # your AIs. Settings writes the address, the model, `sees` and your order here
MODELS = HOME / "models" if FROZEN else Path(sys.prefix) / "models"     # what she hears with, about 400 MB


def helper(name):
    """What starts speaker.py or listen.py in a process of its own, after sys.executable."""
    return f"--{name}" if FROZEN else str(ROOT / f"{name}.py")
