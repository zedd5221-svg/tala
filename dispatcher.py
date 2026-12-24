"""Decides who works, and is the only source of truth for the office.

A job goes to the first AI on your list that is free and can do it. When that AI hits its limit
it rests until the service lets it work again, and the next one takes the job.
"""
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime

from PySide6.QtCore import QObject, QTimer, Signal

import ai
import ais as ai_list
import keys
import limits
import store
from config import ASSISTANT_NAME, PROMPTS

NOT_RUNNING = "Not running"
STOPPED = "Stopped."
BAD_MODEL = "This model did not work"
USAGE_FILE = "usage.json"
KINDS = ("ask", "coding", "writing")        # each has its own order in ais.json
# What a restart must not lose, and what each must look like in the file.
REMEMBERED = {"day": str, "used": int, "limit": int, "back": int, "reason": str, "tries": int, "break": bool}


def now_ms():
    return int(time.time() * 1000)


def at(ms):
    """"at 4:05 PM", "tomorrow at 8:00 AM" or "on Dec 27 at 8:00 AM"."""
    when = datetime.fromtimestamp(ms / 1000)
    days = (when.date() - datetime.now().date()).days
    day = "" if days <= 0 else "tomorrow " if days == 1 else f"on {when:%b} {when.day} "
    return f"{day}at {when.strftime('%I:%M %p').lstrip('0')}"


@dataclass
class Job:
    kind: str                       # ask, coding or writing: whose order counts
    task: str                       # what the office shows
    call: object                    # call(client, url, key, model, sent) gives the coroutine that asks
    needs_eyes: bool = False        # there is a picture, so only an AI that can see
    pretend: str = ""               # the test button: this AI pretends to hit its limit
    tried: set = field(default_factory=set)
    report: object = None           # for a check by Guide: report(ai_id, answer, why there is none)
    stopped: bool = False
    running: object = None          # the request, so it can be cancelled


class Dispatcher(QObject):
    changed = Signal(str, dict)             # an AI's state, for the office
    settings_changed = Signal(str)          # something Settings shows about this AI
    models_ready = Signal(str, list, str)   # ai id, models, or why there are none
    asking = Signal(bool)                   # a question is on its way
    given = Signal(str)                     # the AI that has it now
    answered = Signal(str, str)             # ai id, answer
    said = Signal(str)                      # a question ended without an answer, and why
    news = Signal(str)                      # something happened, but the question goes on

    def __init__(self, rows, order, background, parent=None):
        super().__init__(parent)
        self._rows, self._order, self._net = rows, order, background
        self._jobs = {}                     # "ask": the running question, "check": Guide's running check
        self._next = None                   # your question, while a check makes room for it
        self._break_after_job = set()
        self._ais = {}
        remembered = self._load()
        for row in rows:
            local = bool(row["base_url"]) and ai_list.is_local(row["base_url"])
            self._ais[row["id"]] = {
                "row": row, "tested": "",
                # What the office shows. Only _work and _settle change the state.
                "state": "off", "task": "", "until": 0, "why": "", "manual": False,
                # The facts that decide the state.
                "trouble": NOT_RUNNING if local else "",    # until it answers
                # Requests today and the most a day allows; when it may work again and why not
                # before; guesses in a row about that; a break that you gave it.
                "day": "", "used": 0, "limit": None, "back": 0, "reason": "", "tries": 0, "break": False,
                **remembered.get(row["id"], {}),
            }
            self._new_day(row["id"])
            self._settle(row["id"])
        self._clock = QTimer(self, interval=500)
        self._clock.timeout.connect(self._end_cooldowns)
        self._look = QTimer(self, interval=20000)
        self._look.timeout.connect(self._look_around)

    def start(self):
        self._clock.start()
        self._look.start()
        self._look_around()
        # A model that was chosen but never passed its test gets it now.
        for ai_id, a in self._ais.items():
            if a["state"] == "idle" and a["row"]["sees"] is None:
                self.test(ai_id)

    # ---------------------------------------------------------------- what others may see

    def snapshot(self):
        shown = ("state", "task", "until", "why", "manual", "used", "limit")
        return [{"id": i, "name": a["row"]["name"], **{k: a[k] for k in shown}} for i, a in self._ais.items()]

    def settings_row(self, ai_id):
        """Never the key, only whether there is one."""
        a = self._ais[ai_id]
        row = a["row"]
        return {**{k: row[k] for k in ("id", "name", "note", "base_url", "model", "sees")},
                "needs_key": self._needs_key(row), "has_key": bool(keys.get(ai_id)), "key_page": bool(row["key_page"]),
                "own_address": ai_id == "custom" or not row["key_page"], "state": a["state"], "why": a["why"],
                "manual": a["manual"], "tested": a["tested"],
                "turns": {kind: self._turns(kind).index(ai_id) + 1 for kind in KINDS}, "of": len(self._ais)}

    def ids(self):
        return list(self._ais)

    def name(self, ai_id):
        return self._ais[ai_id]["row"]["name"]

    # ---------------------------------------------------------------- a question

    @property
    def busy(self):
        return "ask" in self._jobs or self._next is not None

    def ask(self, question, ai_id="", image=None):
        """`image` is a screenshot. It goes only to an AI that can see, and is gone when the question ends."""
        question = question.strip()
        if not question:
            return
        system = (PROMPTS / "ask.txt").read_text(encoding="utf-8").replace("{ASSISTANT_NAME}", ASSISTANT_NAME)
        text = question
        if image is None:       # or the AI would look for one
            text += "\n\n(There is no screenshot with this question. Answer from the question alone.)"
        self._start(Job("ask", f"Ask: {question}", lambda client, url, key, model, sent:
                        ai.chat(client, url, key, model, system, text, image, sent),
                        needs_eyes=image is not None), ai_id)

    def pretend_limit(self, ai_id):
        """The test button: this AI gets a small job and a pretend 429. The next one really does the job."""
        self._start(Job("ask", "Limit test: say hello", lambda client, url, key, model, sent:
                        ai.chat(client, url, key, model, "", "Say hello in one short, cheerful sentence.", sent=sent),
                        pretend=ai_id), ai_id)

    def check(self, kind, prompt, image, report):
        """One look for Guide. It does not show up in the talk with the assistant."""
        self._start(Job(kind, f"Guide: a look at your {'code' if kind == 'coding' else 'text'}", lambda client, url, key, model, sent:
                        ai.chat(client, url, key, model, prompt, "This is the window now. Reply with JSON only.", image, sent),
                        needs_eyes=True, report=report))

    def stop(self):
        self._cancel("ask")

    def stop_check(self):
        self._cancel("check")

    def _cancel(self, what):
        job = self._jobs.get(what)
        if job:
            job.stopped = True
            job.running.cancel()

    def on_asked(self, what, ai_id):
        """The buttons on an AI in the office. A question arrives through ask()."""
        a = self._ais.get(ai_id)
        if not a:
            return
        if what == "rest" and a["state"] == "idle":
            self._break(ai_id, True)
        elif what == "rest" and a["state"] == "working":
            self._break_after_job.add(ai_id)        # it finishes first
        elif what == "wake" and a["manual"]:
            self._break(ai_id, False)               # a real limit goes on
        elif what == "limit":
            self.pretend_limit(ai_id)

    # ---------------------------------------------------------------- who takes the job

    def _start(self, job, ai_id=""):
        what = "check" if job.report else "ask"
        if what in self._jobs or self._next or ai_id and ai_id not in self._ais:
            return
        if what == "ask" and "check" in self._jobs and (
                self._ais[ai_id]["state"] == "working" if ai_id else not self._choose(job)):
            self._next = job, ai_id         # you go first: the check stops, then _end starts this
            self.stop_check()
            return
        if ai_id and self._ais[ai_id]["state"] != "idle":
            self.said.emit(self._not_free(ai_id))
            return
        ai_id = ai_id or self._choose(job)
        if not ai_id:
            why = self._nobody(job.needs_eyes)
            job.report("", None, why) if job.report else self.said.emit(why)
            return
        self._jobs[what] = job
        self._give(job, ai_id)
        if not job.report:
            self.asking.emit(True)

    def _give(self, job, ai_id):
        job.tried.add(ai_id)

        def then(answer, error):
            if error is None:
                self._end(job, ai_id, answer, "")
            elif isinstance(error, str):
                self._end(job, ai_id, None, error)
            elif error.kind != "limit" or job.stopped:
                self._end(job, ai_id, None, self._explain(ai_id, error))
            elif other := self._choose(job):
                self._give(job, other)
                if not job.report:
                    self.news.emit(f"{self._explain(ai_id, error)} {self.name(other)} takes the job.")
            else:
                self._end(job, ai_id, None, f"{self.name(ai_id)} {self._limit_words(error)}. {self._nobody(job.needs_eyes)}")

        call = (lambda *_: ai.pretend_limit()) if job.pretend == ai_id else job.call
        job.running = self._work(ai_id, job.task, call, then)
        if not job.report:
            self.given.emit(ai_id)

    def _end(self, job, ai_id, answer, why):
        if job.report:
            del self._jobs["check"]
            job.report(ai_id, answer, "" if job.stopped else why)
            if self._next:
                waiting, self._next = self._next, None
                self._start(*waiting)
            return
        del self._jobs["ask"]
        self.asking.emit(False)
        if answer is None:
            self.said.emit(why)
        else:
            self.answered.emit(ai_id, answer)

    def _choose(self, job):
        """The highest on your list that is free and can do it. Nobody gets the same job twice."""
        for ai_id in self._turns(job.kind):
            a = self._ais[ai_id]
            if a["state"] == "idle" and ai_id not in job.tried and (a["row"]["sees"] or not job.needs_eyes):
                return ai_id
        return None

    def _turns(self, kind):
        """Your order for this kind of job. An AI that the order leaves out comes last."""
        order = [i for i in dict.fromkeys(self._order.get(kind, [])) if i in self._ais]
        return order + [i for i in self._ais if i not in order]

    def move(self, ai_id, kind, step):
        """One place earlier (-1) or later (1) in your order."""
        if ai_id not in self._ais or kind not in KINDS or step not in (-1, 1):
            return
        order = self._turns(kind)
        here = order.index(ai_id)
        there = here + step
        if 0 <= there < len(order):
            order[here], order[there] = order[there], order[here]
            self._order[kind] = order
            ai_list.save(self._rows, self._order)
            self.settings_changed.emit(ai_id)
            self.settings_changed.emit(order[here])

    # ---------------------------------------------------------------- settings

    def key_changed(self, ai_id):
        a = self._ais[ai_id]
        a["trouble"] = a["tested"] = ""
        self._settle(ai_id)                 # a limit goes on: a new key is no way around it
        self.settings_changed.emit(ai_id)
        if keys.get(ai_id):
            self.load_models(ai_id)
            if a["row"]["model"]:
                self.test(ai_id)

    def set_address(self, ai_id, text):
        """Returns words for the user when the address cannot be used."""
        a = self._ais[ai_id]
        if a["state"] == "working":
            return "It is working right now. Try again when it is done."
        try:
            url = ai_list.clean_address(text)
        except ValueError as error:
            return str(error)
        if url != a["row"]["base_url"]:
            a["row"].update(base_url=url, model="", sees=None)
            ai_list.save(self._rows, self._order)
            self._forget_limit(ai_id)
        a["trouble"] = NOT_RUNNING if url and ai_list.is_local(url) else ""
        a["tested"] = ""
        self._settle(ai_id)
        self.settings_changed.emit(ai_id)
        if url and (keys.get(ai_id) or not self._needs_key(a["row"])):
            self.load_models(ai_id)
        return ""

    def set_model(self, ai_id, model):
        a, model = self._ais[ai_id], model.strip()
        if a["state"] == "working" or not model:
            return
        if model != a["row"]["model"]:
            a["row"].update(model=model, sees=None)
            ai_list.save(self._rows, self._order)
            if a["trouble"] != NOT_RUNNING:
                a["trouble"] = ""           # another model may be free, or may exist
            self._forget_limit(ai_id)
        self._settle(ai_id)
        self.settings_changed.emit(ai_id)
        self.test(ai_id)

    def load_models(self, ai_id):
        a = self._ais[ai_id]
        row = a["row"]
        if not row["base_url"]:
            self.models_ready.emit(ai_id, [], "Type its address first.")
            return
        if self._needs_key(row) and not keys.get(ai_id):
            self.models_ready.emit(ai_id, [], "Add its key first.")
            return

        def then(done):
            error = self._error_of(done)
            self._heard_from(ai_id, error)
            self.models_ready.emit(ai_id, [] if error else done.result(), self._explain(ai_id, error) if error else "")
        self._net.run(ai.models(self._net.client, row["base_url"], keys.get(ai_id)), then)

    def test(self, ai_id):
        """One small picture of a word, so we know whether this AI can see."""
        a = self._ais[ai_id]
        row = a["row"]
        if a["state"] in ("working", "cooldown") or not row["base_url"] or not row["model"] \
                or self._needs_key(row) and not keys.get(ai_id):
            return
        model = row["model"]

        def then(sees, error):
            if error is None:
                row["sees"] = sees
                ai_list.save(self._rows, self._order)
                a["tested"] = "It works, and it can see pictures." if sees else "It works, with text only."
            else:
                a["tested"] = error if isinstance(error, str) else self._explain(ai_id, error)
                if not isinstance(error, str) and error.kind in ("refused", "empty"):
                    a["trouble"] = BAD_MODEL        # until another one is chosen, or a new test works
                    self._settle(ai_id)
            self.settings_changed.emit(ai_id)

        a["tested"] = "Testing..."
        self._work(ai_id, f"Test: can {model} see?", ai.test, then)
        self.settings_changed.emit(ai_id)

    # ---------------------------------------------------------------- one real request

    def _work(self, ai_id, task, call, then):
        """`working` lasts exactly as long as the request. then(result, error) runs afterwards."""
        a = self._ais[ai_id]
        row = a["row"]
        self._set(ai_id, state="working", task=task, why="", until=0, manual=False)

        def sent():     # called on the network thread
            self._net.call_soon(lambda: self._count(ai_id))

        def finished(done):
            stopped = done.cancelled()
            error = None if stopped else self._error_of(done)
            if ai_id in self._break_after_job:
                self._break_after_job.discard(ai_id)
                a["break"] = True
            if not stopped:
                if error is None:
                    a.update(trouble="", tries=0)       # it answered, so key, credit and limit are fine
                self._heard_from(ai_id, error)
            self._save()
            self._settle(ai_id, done=True)
            self.settings_changed.emit(ai_id)
            if stopped:
                then(None, STOPPED)
            else:
                then(None if error else done.result(), error)

        return self._net.run(call(self._net.client, row["base_url"], keys.get(ai_id), row["model"], sent), finished)

    def _error_of(self, done):
        if done.cancelled():
            return ai.AIError("refused", STOPPED)
        error = done.exception()
        if error is None or isinstance(error, ai.AIError):
            return error
        traceback.print_exception(error)
        return ai.AIError("refused", f"Something went wrong ({type(error).__name__}).")

    def _heard_from(self, ai_id, error):
        """What an answer, or a missing one, says about this AI."""
        a = self._ais[ai_id]
        if error is None:
            # A list of models proves that it runs, not that the key or the credit is good.
            if a["trouble"] == NOT_RUNNING:
                a["trouble"] = ""
        elif error.kind in ("key", "credit"):
            a["trouble"] = str(error)
        elif error.kind == "offline" and ai_list.is_local(a["row"]["base_url"]):
            a["trouble"] = NOT_RUNNING
        elif error.kind == "limit":
            self._limited(ai_id, error)
        self._settle(ai_id)

    # ---------------------------------------------------------------- limits

    def _limited(self, ai_id, error):
        """HTTP 429: when may it work again?"""
        a, limit = self._ais[ai_id], error.limit
        seconds, guessed = limits.rest(limit, a["row"]["day_ends"], a["tries"])
        a.update(back=now_ms() + int(seconds * 1000), reason=str(error), tries=a["tries"] + guessed)
        if limit.most:
            self._set(ai_id, limit=limit.most, used=limit.most)     # all used, maybe also by other programs
        self._save()

    def _forget_limit(self, ai_id):
        """Another model or another address has a limit of its own."""
        self._ais[ai_id].update(back=0, reason="", tries=0)
        self._set(ai_id, limit=None)
        self._save()

    def _end_cooldowns(self):
        for ai_id, a in self._ais.items():
            if a["until"] and now_ms() >= a["until"]:
                self._settle(ai_id)

    # ---------------------------------------------------------------- states

    def _set(self, ai_id, **fields):
        a = self._ais[ai_id]
        news = {k: v for k, v in fields.items() if a[k] != v}
        a.update(news)
        if news:
            self.changed.emit(ai_id, news)

    def _needs_key(self, row):
        return row["needs_key"] and not (row["base_url"] and ai_list.is_local(row["base_url"]))

    def _why_off(self, ai_id):
        a = self._ais[ai_id]
        row = a["row"]
        if not row["base_url"]:
            return "Type its address in Settings"
        if self._needs_key(row) and not keys.get(ai_id):
            return "Add an API key in Settings"
        if a["trouble"]:
            return a["trouble"]
        return "" if row["model"] else "Choose a model in Settings"

    def _settle(self, ai_id, done=False):
        """Works out the state from the facts. A running request stays `working` until it is done."""
        a = self._ais[ai_id]
        if a["state"] == "working" and not done:
            return
        state, why, until = "idle", self._why_off(ai_id), 0
        if why:
            state = "off"
        elif a["break"]:
            state, why = "cooldown", "On a break until you wake it"
        elif a["back"] > now_ms():
            state, why, until = "cooldown", a["reason"], a["back"]
        self._set(ai_id, state=state, why=why, until=until, task="", manual=state == "cooldown" and a["break"])

    def _break(self, ai_id, on):
        self._ais[ai_id]["break"] = on
        self._save()
        self._settle(ai_id)

    def _look_around(self):
        """Has a new day started? Is an AI on this computer running by now?"""
        for ai_id, a in self._ais.items():
            self._new_day(ai_id)
            if a["trouble"] == NOT_RUNNING:
                def then(done, ai_id=ai_id):
                    error = self._error_of(done)
                    self._heard_from(ai_id, error)
                    if error is None:
                        self.settings_changed.emit(ai_id)
                self._net.run(ai.models(self._net.client, a["row"]["base_url"], keys.get(ai_id)), then)

    # ---------------------------------------------------------------- counts and cooldowns, on disk

    @staticmethod
    def _load():
        saved, good = store.load(USAGE_FILE, {}), {}
        if not isinstance(saved, dict):
            return good
        if isinstance(saved.get("used"), dict):         # the file as phase 2 wrote it
            saved = {ai_id: {"day": saved.get("day"), "used": used} for ai_id, used in saved["used"].items()}
        for ai_id, facts in saved.items():
            if isinstance(facts, dict):
                good[ai_id] = {k: facts[k] for k, kind in REMEMBERED.items() if type(facts.get(k)) is kind}
        return good

    def _save(self):
        store.save(USAGE_FILE, {i: {k: a[k] for k in REMEMBERED} for i, a in self._ais.items()})

    def _new_day(self, ai_id):
        """The count starts again when the service starts its new day, because its limit does too."""
        a = self._ais[ai_id]
        day = limits.today(a["row"]["day_ends"])
        if a["day"] != day:
            a["day"] = day
            self._set(ai_id, used=0)

    def _count(self, ai_id):
        self._new_day(ai_id)
        self._set(ai_id, used=self._ais[ai_id]["used"] + 1)
        self._save()

    # ---------------------------------------------------------------- words

    def _explain(self, ai_id, error):
        name = self.name(ai_id)
        if error.kind == "key":
            return f"{name} refused the key. Check it in Settings."
        if error.kind == "credit":
            return f"{name} has no credit left. Choose a free model, or ask another AI."
        if error.kind == "limit":
            return f"{name} {self._limit_words(error)} and rests until {self._back(ai_id)}."
        if error.kind == "offline" and ai_list.is_local(self._ais[ai_id]["row"]["base_url"]):
            return f"{name} is not running. Start it first."
        if error.kind == "refused":
            return f"{name}: {error} Try another model in Settings."
        return f"{name}: {error}"

    @staticmethod
    def _limit_words(error):
        if error.limit.never:
            return "gives no free requests with this model"
        return "used up its limit for today" if error.limit.daily else "hit its limit"

    def _back(self, ai_id):
        return at(self._ais[ai_id]["back"]).removeprefix("at ")

    def _not_free(self, ai_id):
        a, name = self._ais[ai_id], self.name(ai_id)
        if a["state"] == "working":
            return f"{name} is still busy."
        if a["state"] == "off":
            return f"{name} is off. {a['why']}."
        return f"{name} is on a break. Wake it up first." if a["manual"] else f"{name} rests until {self._back(ai_id)}."

    def _nobody(self, needs_eyes=False):
        every = [a for a in self._ais.values() if a["row"]["sees"] or not needs_eyes]
        if needs_eyes and all(a["state"] == "off" for a in every):
            return "No AI that can see pictures is ready. Choose a model that can see in Settings."
        busy = next((a for a in every if a["state"] == "working"), None)
        if busy:
            return f"{busy['row']['name']} is still busy. Try again in a moment."
        resting = [a for a in every if a["state"] == "cooldown" and not a["manual"]]
        if resting:
            first = min(resting, key=lambda a: a["until"])
            name, when = first["row"]["name"], at(first["until"])
            if sum(a["state"] != "off" for a in every) == 1:
                return f"No other AI is ready. {name} is back {when}."
            return f"Everyone is resting. {name} is back first, {when}."
        if any(a["state"] == "cooldown" for a in every):
            return "Everyone is on a break. Wake someone up first."
        return "None of your AIs is ready yet. Pick one on the right and press Add key."
