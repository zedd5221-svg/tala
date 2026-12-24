"""Reads the text in a picture on this computer, without the internet. Guide only looks for error words in it."""
import threading

import numpy as np
from PIL import Image, ImageDraw

_engine, _lock = None, threading.Lock()


def load():
    """Loads the models, which takes a few seconds. lines() does it too, if nobody did before."""
    global _engine
    with _lock:
        if _engine is None:
            from rapidocr import RapidOCR       # takes 2 seconds, and only Guide needs it
            engine = RapidOCR(params={
                "Global.log_level": "error", "Global.use_cls": False,       # text on a screen is never upside down
                "EngineConfig.onnxruntime.intra_op_num_threads": 2,         # leave the rest of the computer to you
                "EngineConfig.onnxruntime.inter_op_num_threads": 1})
            word = Image.new("RGB", (320, 80), "white")         # its models load when it reads its first word
            ImageDraw.Draw(word).text((20, 20), "error", fill="black", font_size=32)
            engine(np.asarray(word))
            _engine = engine


def lines(image):
    """Slow: about 2 seconds for a full window."""
    load()
    with _lock:
        found = _engine(np.asarray(image)[:, :, ::-1])
    return list(found.txts or ())
