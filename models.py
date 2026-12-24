"""The speech models: where they come from, and getting them. After that, listening needs no internet.

Every file is checked against its fingerprint before it is used.
"""
import hashlib
import os
import tarfile
import tempfile
from dataclasses import dataclass

import httpx

from config import MODELS

GITHUB = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
WHISPER = "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-{0}/resolve/main/{0}-{1}"
WAKE = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
WAKE_FILES = ("tokens.txt", "bpe.model", "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
              "decoder-epoch-12-avg-2-chunk-16-left-64.onnx", "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx")


@dataclass
class File:
    name: str               # in MODELS
    url: str
    size: int
    sha256: str
    unpack: tuple = ()      # for an archive: only these files, next to it


def _whisper(size, encoder, decoder, tokens):
    return [File(f"whisper/{size}-{end}", WHISPER.format(size, end), length, sha)
            for end, (length, sha) in {"encoder.int8.onnx": encoder, "decoder.int8.onnx": decoder, "tokens.txt": tokens}.items()]


PARTS = {
    "wake": [File("wake/model.tar.bz2", f"{GITHUB}/kws-models/{WAKE}.tar.bz2", 17626723, "f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a", WAKE_FILES),
             File("wake/silero_vad.onnx", f"{GITHUB}/asr-models/silero_vad.onnx", 643854,
                  "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6")],
    "small": _whisper("small", (112442483, "4cbe7b22fa9026b843b60a68640c747de05bafb1a11b57edc0e66c232d9f33a9"),
                      (262226114, "acad50b5c782696e91b55914cc5ab4f756f1532f76e22aa6fc615f39fb69a8ee"), (816730, "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126")),
    "base": _whisper("base", (29120534, "0b8fb1304b6109976038efff5ace81720e00386f3ff6b54ee8c75291ca0a1e11"),
                     (130672026, "9759d217388a01b3a4c7c15533201067b48ae819c4daafc8624e64b9409dc02d"), (816730, "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126")),
}


class NoModels(Exception):
    """The text says why, for the user."""


def path(name):
    return str(MODELS / name)


def here(part):
    return all((MODELS / name).is_file() for file in PARTS[part]
               for name in ([os.path.dirname(file.name) + "/" + f for f in file.unpack] or [file.name]))


def size_mb(part):
    return round(sum(file.size for file in PARTS[part]) / 1e6)


def fetch(parts, progress=lambda done, total: None):
    """Slow. Gets what is missing. progress() gets bytes, and may raise to stop."""
    files = [file for part in parts if not here(part) for file in PARTS[part]]
    total, before = sum(file.size for file in files), 0
    try:
        with httpx.Client(follow_redirects=True, timeout=30) as client:
            for file in files:
                _get(client, file, lambda done, before=before: progress(before + done, total))
                before += file.size
    except httpx.HTTPError as error:
        raise NoModels(f"The download failed ({type(error).__name__}). Check your internet, then try again.") from None
    except OSError as error:
        raise NoModels(f"The speech files could not be saved: {error.strerror or error}.") from None


def _get(client, file, progress):
    goal = MODELS / file.name
    goal.parent.mkdir(parents=True, exist_ok=True)
    part, seen, done = goal.with_name(goal.name + ".part"), hashlib.sha256(), 0
    try:
        with client.stream("GET", file.url) as answer, open(part, "wb") as out:
            answer.raise_for_status()
            for piece in answer.iter_bytes(1 << 18):
                out.write(piece)
                seen.update(piece)
                done += len(piece)
                progress(done)
        if done != file.size or seen.hexdigest() != file.sha256:
            raise NoModels(f"{goal.name} did not arrive as expected, so I threw it away. Try again.")
        if not file.unpack:
            os.replace(part, goal)
            return
        with tempfile.TemporaryDirectory(dir=goal.parent) as box, tarfile.open(part) as archive:
            for member in archive:
                name = os.path.basename(member.name)
                if member.isfile() and name in file.unpack and member.name.count("/") == 1:
                    member.name = name          # never anywhere but in this box
                    archive.extract(member, box, filter="data")
            for name in file.unpack:
                os.replace(os.path.join(box, name), goal.parent / name)
    finally:
        part.unlink(missing_ok=True)
