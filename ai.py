"""One adapter for every AI: the OpenAI-style /models and /chat/completions calls. No Qt in here."""
import asyncio
import base64
import io
import random
import re

import httpx
from PIL import Image, ImageDraw, ImageFont

import limits

TIMEOUT = 30
LONGEST, SMALLER = 1600, 1024       # pixels on the long side of a picture; the second when the first is too large
WORDS = ["MANGO", "RIVER", "TIGER", "CANDLE", "GUITAR", "PLANET", "BASKET", "WINTER"]
# Models that do not chat. Only used to keep the list short; any name can still be typed.
NOT_CHAT = re.compile(r"embed|whisper|tts|transcri|moderat|guard|rerank|imagen|veo|lyria|genie|aqa|nano-banana|native-audio"
                      r"|antigravity|deep-research|computer-use|robotics|gemini-omni|(^|-)live(-|$)|-image(-|$)", re.I)
# Models that refused separate instructions, so the next question does not waste a request on it.
_no_system = set()
# "Developer instruction is not enabled for models/..." (Gemini), "System role not supported" (others)
NO_SYSTEM = re.compile(r"(developer|system).{0,3}(instruction|message|role|prompt).{0,40}(not|n't|un)|(not|n't|un)\s*support.{0,40}(developer|system)", re.I)


class AIError(Exception):
    """kind: key, credit, limit, large, refused, server, empty, offline or slow."""

    def __init__(self, kind, message, limit=None):
        super().__init__(message)
        self.kind, self.limit = kind, limit         # limit: a limits.Limit, only for "limit"


# ---------------------------------------------------------------- calls

async def models(client, base_url, key):
    """[{"id": ..., "free": True}, ...], free ones first."""
    data = await _send(client, "GET", f"{base_url}/models", key)
    rows = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise AIError("refused", "It gave no list of models. Type the model name.")
    found = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            continue
        name = row["id"].removeprefix("models/")
        about, can = row.get("architecture"), row.get("capabilities")      # OpenRouter, Mistral
        makes = about.get("output_modalities") or ["text"] if isinstance(about, dict) else ["text"]
        if not (isinstance(can, dict) and can.get("completion_chat") is False) and "text" in makes and not NOT_CHAT.search(name):
            found[name] = {"id": name, "free": name.endswith(":free")}
    return sorted(found.values(), key=lambda m: (not m["free"], m["id"].lower()))


async def chat(client, base_url, key, model, system, question, image=None, sent=lambda: None):
    """The answer as text. `sent` is called once for each request that goes out."""
    longest = LONGEST
    while True:
        apart = bool(system) and (base_url, model) not in _no_system
        text = question if apart or not system else f"{system}\n\n{question}"
        content = text
        if image:
            content = [{"type": "text", "text": text},
                       {"type": "image_url", "image_url": {"url": data_url(image, longest)}}]
        messages = [{"role": "system", "content": system}] if apart else []
        messages.append({"role": "user", "content": content})
        sent()
        try:
            data = await _send(client, "POST", f"{base_url}/chat/completions", key,
                               {"model": model, "messages": messages})
            return _answer(data)
        except AIError as error:
            # Each of these is tried once more, in a way that the model may accept.
            if error.kind == "large" and image and longest > SMALLER:
                longest = SMALLER
            elif error.kind == "refused" and apart and NO_SYSTEM.search(str(error)):
                _no_system.add((base_url, model))
            else:
                raise


async def test(client, base_url, key, model, sent=lambda: None):
    """Shows the AI a picture of a word. True if it read it, False if it only does text."""
    word = random.choice(WORDS)
    system = "Answer in one word."      # real questions have instructions too, so the test needs them
    try:
        answer = await chat(client, base_url, key, model, system, "What word is in this picture?", picture(word), sent)
        return word in answer.upper()
    except AIError as error:
        if error.kind not in ("refused", "large", "server", "empty"):
            raise
    # It may only dislike pictures, so ask again in plain text.
    await chat(client, base_url, key, model, system, "Reply with the word OK.", sent=sent)
    return False


async def pretend_limit():
    """For the test button: the same error as a real 429, but nobody is asked."""
    await asyncio.sleep(1.5)        # long enough to see who had the job
    raise AIError("limit", "Pretend limit, only a test", limits.read({"retry-after": "60"}, None))


async def _send(client, method, url, key, body=None):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        async with asyncio.timeout(TIMEOUT):
            response = await client.request(method, url, headers=headers, json=body, timeout=TIMEOUT)
    except (TimeoutError, httpx.TimeoutException):
        raise AIError("slow", f"No answer after {TIMEOUT} seconds.") from None
    except httpx.TransportError:
        raise AIError("offline", "Could not reach it. Check your internet.") from None
    except httpx.InvalidURL:
        raise AIError("refused", "Its address is not a web address.") from None
    try:
        data = response.json()
    except ValueError:
        data = None
    # OpenRouter can answer 200 with the real error inside.
    inner = data.get("error") if isinstance(data, dict) and "choices" not in data else None
    status = response.status_code
    if response.is_success and inner:
        status = inner.get("code") if isinstance(inner, dict) and isinstance(inner.get("code"), int) else 500
    if status < 200 or status >= 300:
        raise _error(status, _words(data, key), response.headers, data)
    if data is None:
        raise AIError("refused", "That address does not answer like an AI service.")
    return data


# ---------------------------------------------------------------- reading answers and errors

def _answer(data):
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        content = None
    if isinstance(content, list):       # some services answer in parts
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    text = re.sub(r"<think>.*?</think>", "", content or "", flags=re.S).strip()
    if not text:
        raise AIError("empty", "It sent an empty answer. Try again, or choose another model.")
    return text


def _words(data, key):
    """The service's own message, on one short line, without the key."""
    if isinstance(data, list) and data:     # Gemini wraps its error in a list
        data = data[0]
    message = ""
    if isinstance(data, dict):
        error = data.get("error", data.get("detail", data.get("message", "")))
        message = error.get("message", "") if isinstance(error, dict) else error
    message = " ".join(str(message).split())
    if key:
        message = message.replace(key, "***")
    return message[:200]


def _error(status, words, headers, data):
    # Gemini answers 400 for a wrong key, the others 401.
    if status == 401 or status == 400 and re.search(r"api.?key", words, re.I):
        return AIError("key", "Key was refused")
    if status == 402:
        return AIError("credit", "No credit left")
    if status == 429:
        limit = limits.read(headers, data)
        return AIError("limit", "No free requests with this model" if limit.never else
                       "Used up for today" if limit.daily else "Hit its limit", limit)
    if status == 413 or status == 400 and re.search(r"too large|too big|exceeds.{0,30}(size|limit)", words, re.I):
        return AIError("large", "That was too large for it.")
    if status >= 500:
        return AIError("server", f"The service has a problem right now ({status}).")
    return AIError("refused", f"It said no ({status}). {words}".strip())


# ---------------------------------------------------------------- pictures

def data_url(image, longest):
    image = image.convert("RGB")
    image.thumbnail((longest, longest), Image.Resampling.LANCZOS)      # only ever makes it smaller
    out = io.BytesIO()
    image.save(out, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def picture(word):
    image = Image.new("RGB", (480, 200), "white")
    ImageDraw.Draw(image).text((240, 100), word, "black", ImageFont.load_default(80), anchor="mm")
    return image
