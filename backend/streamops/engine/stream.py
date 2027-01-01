"""The stream itself. Every step takes the next batch of rows, predicts them first, and learns from the answers later.

Four ways to keep a model alive run side by side on exactly the same rows:

  frozen     trained once at the start, never touched again
  grow       updated a little after every batch
  plan       trained again after a fixed number of rows
  watch      trained again only when a detector says that the model got worse

The engine can be stopped after any step, saved, and continued."""

from __future__ import annotations

import time

import numpy as np
import pandas as pd

from .data import DataError, is_text, show
from .detect import DETECTORS, INPUT_LEVELS
from .measure import many, moved, reference, right_share
from .models import Model

WAYS = {"frozen": "Never updated", "grow": "Small updates", "plan": "On a schedule", "watch": "On an alarm"}
TRIES = 4  # a rejected model gets this many more chances while new rows arrive


class Engine:
    def __init__(self, X: pd.DataFrame, y: np.ndarray, classes: list[str], setup: dict) -> None:
        self.s, self.classes, self.k = setup, classes, len(classes)
        self.texts = [c for c in X if is_text(X[c])]
        self.fair = setup["score"] == "fair"
        n = setup["start"]
        self.size, self.delay, self.window = setup["batch"], setup["delay"], setup["window"]
        self.steps = int(np.ceil((len(X) - n) / self.size))
        if self.steps < 10:
            raise DataError(f"Only {max(0, self.steps)} batches are left after the start. Use smaller batches or fewer rows to start with.")
        self.at = 0  # the next step
        self.span = max(3, round(1000 / self.size))  # the lines on the screen show the last thousand rows or so
        self.total = len(X)
        self.recent_X, self.recent_y = X.iloc[:n].copy(), y[:n].copy()  # the newest rows whose answers are known
        self.recent_row = np.arange(n)
        self.waiting: list[dict] = []  # predicted, but the answers are not here yet
        self.history: list[dict] = []
        self.events: list[dict] = []
        self.versions: list[dict] = []
        self.faults: list[dict] = []
        self.cost = {w: {"seconds": 0.0, "trained": 0, "rows": 0} for w in WAYS}
        self.models: dict[str, Model] = {}
        self.old: dict[int, Model] = {}
        self.guesses = {w: [] for w in WAYS}
        self.truth: list[int] = []
        self.wrong: list[bool] = []  # mistakes of the watched model since it took over
        self.arrived = n  # rows that have come in so far
        self.serving = "watch"
        self.inbox: dict[int, dict] = {}  # rows that another program sent, until their answers are here
        self.sent = 0
        self.extra: list[pd.DataFrame] = []
        self.detector = None if setup["detector"] == "inputs" else DETECTORS[setup["detector"]](setup["level"])
        self.detector_at = n  # the row at which the detector was reset
        self.open: dict | None = None  # an alarm that has not led to a better model yet
        self.follow: dict | None = None  # a model that was trained on few rows gets better ones while rows arrive
        self.lost: dict | None = None  # after an alarm: how good the model was before, and when to try again
        self.input_runs = 0
        self.touched = False  # True as soon as the user changes something by hand
        for w in WAYS:
            t = time.perf_counter()
            self.models[w] = Model(setup["family"], self.k, self.texts, self.fair).fit(self.recent_X, self.recent_y, grow=w == "grow")
            self._pay(w, time.perf_counter() - t, n)
        self._version("start", "Trained on the first rows", 0, n, None)
        self.ref = reference(self.recent_X, self.texts)

    # Small helpers -----------------------------------------------------------

    def _pay(self, way: str, seconds: float, rows: int) -> None:
        c = self.cost[way]
        c["seconds"] += seconds
        c["trained"] += 1
        c["rows"] += rows

    def _event(self, kind: str, text: str, **more) -> dict:
        e = {"id": len(self.events) + 1, "step": self.at, "row": self.arrived, "kind": kind, "text": text, **more}
        self.events.append(e)
        return e

    def _version(self, why: str, text: str, a: int, b: int, test: dict | None) -> None:
        v = len(self.versions) + 1
        for q in self.versions:
            if q["until"] is None:
                q["until"] = self.at
        self.versions.append({"version": v, "why": why, "text": text, "from": int(a), "to": int(b), "step": self.at, "until": None, "test": test, "looks_at": self.models["watch"].looks_at()[:8]})
        self.old[v] = self.models["watch"]
        for gone in sorted(self.old)[:-8]:  # the last eight can be taken back
            del self.old[gone]

    def _keep(self, X: pd.DataFrame, y: np.ndarray, rows: np.ndarray) -> None:
        self.recent_X = pd.concat([self.recent_X, X], ignore_index=True).iloc[-self.window :]
        self.recent_y = np.concatenate([self.recent_y, y])[-self.window :]
        self.recent_row = np.concatenate([self.recent_row, rows])[-self.window :]

    def _break(self, X: pd.DataFrame, y: np.ndarray) -> tuple[pd.DataFrame, np.ndarray]:
        """What the user has broken by hand in the coming rows."""
        for f in self.faults:
            if not f["from"] <= self.at < f["until"]:
                continue
            X, y = X.copy(), y.copy()
            if f["kind"] == "shift":
                X[f["column"]] = pd.to_numeric(X[f["column"]], errors="coerce") + f["by"]
            elif f["kind"] == "empty":
                X[f["column"]] = None if f["column"] in self.texts else np.nan
            else:
                y = (self.k - 1) - y  # the rule turns round
        return X, y

    # One step ----------------------------------------------------------------

    def step(self, X: pd.DataFrame, y: np.ndarray, last: bool = False, outside: bool = False) -> dict:
        """Takes the next rows. ``last`` lets all waiting answers arrive, ``outside`` marks rows that another program sent."""
        rows = np.arange(len(self.truth), len(self.truth) + len(y)) + self.s["start"]
        if not outside:
            X, y = self._break(X, y)
        t = time.perf_counter()
        guess = {w: self.models[w].chance(X).argmax(1) for w in WAYS}
        took = time.perf_counter() - t
        for w in WAYS:
            self.guesses[w] += guess[w].tolist()
        self.truth += y.tolist()
        self.arrived = int(rows[-1]) + 1
        gaps = moved(self.ref, pd.concat([*(q["X"] for q in self.waiting[-2:]), X], ignore_index=True) if len(X) < 500 else X)
        now = {
            "step": self.at, "rows": [int(rows[0]), int(rows[-1]) + 1], "gaps": {c: round(v, 4) for c, v in gaps.items()}, "ms": round(took / len(WAYS) / max(1, len(y)) * 1e6, 1),
            "version": self.versions[-1]["version"], "share": (np.bincount(y, minlength=self.k) / len(y)).round(4).tolist(), "score": None, "roll": None, "heat": None, "broken": any(f["from"] <= self.at < f["until"] for f in self.faults) and not outside,
        }  # fmt: skip
        self.history.append(now)
        self.waiting.append({"at": self.at, "X": X, "y": y, "guess": guess, "rows": rows})
        if self.detector is None:
            self._inputs(gaps)
        while self.waiting and (last or outside or self.waiting[0]["at"] <= self.at - self.delay):
            self._answers(self.waiting.pop(0))
        if len(self.history) > 3 and self.detector is None:
            now["heat"] = round(max(gaps.values()) / INPUT_LEVELS[self.s["level"]], 3)
        self.at += 1
        return now

    def _answers(self, q: dict) -> None:
        """The true answers of an earlier batch arrive: score it, look for decay, and learn."""
        y, at = q["y"], q["at"]
        h = self.history[at]
        h["score"] = {w: np.bincount(y * self.k + q["guess"][w], minlength=self.k**2).tolist() for w in WAYS}
        h["known"] = self.at
        near = [x["score"] for x in self.history[max(0, at + 1 - self.span) : at + 1] if x["score"]]
        h["roll"] = {w: round(float(v), 4) for w, v in zip(WAYS, many(np.array([[x[w] for x in near] for w in WAYS]).sum(1), self.k, self.fair))}
        self._keep(q["X"], y, q["rows"])

        t = time.perf_counter()
        few = min(len(self.recent_y), max(1000, 2 * self.size))
        self.models["grow"].learn(q["X"], y, (self.recent_X.iloc[-few:], self.recent_y[-few:]))
        self._pay("grow", time.perf_counter() - t, len(y))

        if (at + 1) % self.s["every"] == 0:
            t = time.perf_counter()
            self.models["plan"] = Model(self.s["family"], self.k, self.texts, self.fair, seed=at).fit(self.recent_X, self.recent_y)
            self._pay("plan", time.perf_counter() - t, len(self.recent_y))

        alarm = None
        if self.detector is not None:
            miss = q["guess"]["watch"] != y
            self.wrong += miss.tolist()
            alarm = self.detector.push(miss)
            h["heat"] = round(float(self.detector.state["heat"]) if not alarm else 1.0, 3)
        if alarm and not self.open:
            since = self.detector_at + (alarm.since if alarm.since is not None else max(0, alarm.at - self.detector.size))
            seen = self.wrong[alarm.start :]
            last = min(len(seen) // 2, max(100, self.detector_at + len(self.wrong) - since))
            before, after = float(np.mean(seen[:-last])), float(np.mean(seen[-last:]))
            self._alarm(since, *((before, after) if after > before else (alarm.before, alarm.after)))
        elif self.open and self.open["left"] > 0 and self.at > self.open["tried"]:
            self._retrain("alarm")
        elif self.open and self.open["left"] <= 0:
            self.open = None
            self._rest()
        elif self.follow and not self.open and (self.recent_row >= self.follow["since"]).sum() >= self.follow["next"]:
            self._retrain("more")
        elif self.lost and not self.open and not self.follow:
            self._recover()

    def _recover(self) -> None:
        """A detector sees only a fall. A model that stays bad never falls again, so it would be forgotten.

        Until the old level is back, a new model is tried from time to time. The pauses become twice as long each time."""
        q = self.lost
        if int(self.recent_row[-1]) + 1 < q["due"]:
            return
        last = self.wrong[-500:]
        if last and np.mean(last) <= q["goal"] + 0.03:
            self.lost = None
            return
        self._retrain("again")
        q["wait"] *= 2
        q["due"] = self.arrived + q["wait"]

    def _rest(self) -> None:
        if self.detector is not None:
            self.detector.reset()
        self.wrong = []
        self.detector_at = int(self.recent_row[-1]) + 1
        self.input_runs = 0

    def _inputs(self, gaps: dict[str, float]) -> None:
        """Without answers: has any column left its usual range, twice in a row?"""
        worst = max(gaps, key=gaps.get)
        self.input_runs = self.input_runs + 1 if gaps[worst] > INPUT_LEVELS[self.s["level"]] else 0
        if self.input_runs >= 2 and not self.open and len(self.recent_y):
            self._alarm(int(self.history[max(0, self.at - 1)]["rows"][0]), None, None)

    def _alarm(self, since: int | None, before: float | None, after: float | None) -> None:
        gaps = self.history[self.at]["gaps"]
        top = sorted(gaps, key=gaps.get, reverse=True)[:5]
        inputs = [{"name": c, "gap": gaps[c]} for c in top]
        strong = [c for c in top if gaps[c] > 0.3]
        text = f"{100 * before:.0f}% of the answers were wrong before, {100 * after:.0f}% now." if before is not None else f"“{top[0]}” has left its usual range."
        e = self._event("alarm", text, since=since, before=before, after=after, inputs=inputs, moved=strong, detector=self.s["detector"], result="open")
        self.open = {"event": e, "since": since, "left": TRIES, "tried": -1}
        if before is not None:
            wait = max(self.window // 2, 2 * self.size)
            self.lost = {"goal": min(before, self.lost["goal"]) if self.lost else before, "wait": wait, "due": self.arrived + wait}
        self._retrain("alarm")

    def _retrain(self, why: str) -> bool:
        """Trains a new model on recent rows. ``why`` is alarm, more, again or hand. It replaces the old one only if it is better on the newest rows, which it has not seen."""
        o, n = self.open, len(self.recent_y)
        least = min(n, max(500, 2 * self.size))
        use = n
        since = o["since"] if o else self.follow["since"] if why == "more" else None
        if since is not None:  # only rows from after the change, as far as there are enough
            use = int(np.clip((self.recent_row >= since).sum(), least, n))
        X, y, rows = self.recent_X.iloc[-use:], self.recent_y[-use:], self.recent_row[-use:]
        fresh = int((rows >= self.versions[-1]["to"]).sum())  # rows that the model in use has not learned from
        hold = min(fresh, max(min(self.size, use // 3), use // 4))
        if hold < min(30, self.size):
            if why == "hand":
                raise DataError("The model in use already knows the newest rows. Let some new batches arrive first.")
            if o:
                o["tried"] = self.at
            return False
        t = time.perf_counter()
        make = lambda a, b: Model(self.s["family"], self.k, self.texts, self.fair, seed=self.at).fit(a, b)  # noqa: E731
        test, good = None, True
        if len(np.unique(y[:-hold])) > 1:
            new = make(X.iloc[:-hold], y[:-hold])
            score = lambda m: right_share(np.bincount(y[-hold:] * self.k + m.chance(X.iloc[-hold:]).argmax(1), minlength=self.k**2), self.k, self.fair)  # noqa: E731
            a, b = score(self.models["watch"]), score(new)
            test, good = {"rows": int(hold), "old": a, "new": b}, b > a
        elif why == "alarm":
            good = False
        if good:
            self.models["watch"] = make(X, y)
        self._pay("watch", time.perf_counter() - t, use)
        if o:
            o["tried"], o["left"] = self.at, o["left"] - 1
        if why == "more" or (good and why == "alarm" and since is not None):
            # right after a change there are few rows: train again when there are twice as many, until the window is full
            self.follow = {"since": since, "next": min(2 * use, self.window)} if use < self.window else None
        elif good:
            self.follow = None
        if good:
            if o:
                o["event"]["result"], o["event"]["fixed"] = "replaced", self.at
            self._version(why, {"alarm": "Trained after an alarm", "more": "Trained again with more rows", "again": "Trained again, because the old level was not back", "hand": "Trained by hand"}[why], rows[0], rows[-1] + 1, test)
            v = self.versions[-1]["version"]
            self._event("new", f"Version {v} took over, trained on {use:,} rows." + (f" On the newest {hold:,} rows it was right in {100 * test['new']:.0f}%, the old one in {100 * test['old']:.0f}%." if test else ""), version=v, by="you" if why == "hand" else "app")
            self.ref = reference(X, self.texts)
            self.open = None
            if self.lost:  # the new model gets time to show what it can do
                self.lost["due"] = max(self.lost["due"], self.arrived + self.lost["wait"])
            self._rest()
        elif why in ("more", "again"):
            pass  # the model in use is still the better one
        elif not o or o["left"] <= 0 or o["event"]["result"] == "open":
            if o:
                o["event"]["result"] = "kept"
            self._event("kept", "The new model was not better on the newest rows, so the old one stays." + (" The app tries again with the next rows." if o and o["left"] > 0 else ""), test=test, by="you" if why == "hand" else "app")
        return good

    # What the user can do ----------------------------------------------------

    def retrain(self) -> bool:
        good = self._retrain("hand")
        self.touched = True
        return good

    def back(self, version: int) -> None:
        if version not in self.old:
            raise DataError("This version is too old. The last eight can be taken back.")
        self.touched = True
        self.models["watch"] = self.old[version]
        v = self.versions[version - 1]
        self._version("back", f"Version {version} again", v["from"], v["to"], None)
        self._event("back", f"You brought back version {version} as version {len(self.versions)}.", version=len(self.versions), by="you")
        self.open = self.follow = self.lost = None
        self._rest()

    def fault(self, kind: str, column: str | None, size: float, length: int, X: pd.DataFrame) -> None:
        if self.at >= self.steps:
            raise DataError("The stream has ended. Start it again to break something.")
        if kind != "turn" and column not in X:
            raise DataError("Choose a column.")
        by = None
        if kind == "shift":
            if column in self.texts:
                raise DataError(f"“{column}” is a text. Only numbers can be shifted.")
            by = float(size * (np.nanstd(self.recent_X[column].to_numpy(float)) or 1.0))
        self.touched = True
        until = min(self.steps, self.at + length)
        self.faults.append({"kind": kind, "column": column, "by": by, "from": self.at, "until": until})
        name = (column or "").replace("_", " ")
        text = {"shift": f"“{name}” is {'raised' if (by or 0) > 0 else 'lowered'} by {show(round(abs(by or 0), 3))}", "empty": f"“{name}” arrives empty", "turn": "The answers are turned round"}[kind]
        self._event("fault", f"{text} for {until - self.at} batches.", until=until, by="you")

    def mend(self) -> None:
        """Ends everything that was broken by hand."""
        if any(f["from"] <= self.at < f["until"] for f in self.faults):
            for f in self.faults:
                f["until"] = min(f["until"], self.at)
            self._event("mended", "You repaired the stream.", by="you")

    def chance(self, X: pd.DataFrame) -> np.ndarray:
        return self.models[self.serving].chance(X)

    # Rows from another program ----------------------------------------------

    def receive(self, X: pd.DataFrame, y: list[int | None]) -> list[dict]:
        """Predicts rows at once and remembers them, so that their answers can arrive later."""
        p = self.chance(X)
        out = []
        for i, row in enumerate(X.to_dict("records")):
            self.sent += 1
            self.inbox[self.sent] = {"row": row, "y": y[i]}
            out.append({"id": self.sent, "prediction": self.classes[int(p[i].argmax())], "chances": {c: round(float(v), 4) for c, v in zip(self.classes, p[i])}})
        for old in list(self.inbox)[:-20_000]:
            del self.inbox[old]
        return out

    def answer(self, answers: dict[int, int]) -> int:
        known = {i: v for i, v in answers.items() if i in self.inbox}
        for i, v in known.items():
            self.inbox[i]["y"] = v
        return len(known)

    def digest(self) -> int:
        """Once the recorded rows are through, answered rows become new batches. Returns the number of batches."""
        n = 0
        while self.at >= self.steps:
            ready = [i for i, q in self.inbox.items() if q["y"] is not None][: self.size]
            if len(ready) < self.size:
                break
            q = [self.inbox.pop(i) for i in ready]
            X = pd.DataFrame([a["row"] for a in q])[list(self.recent_X.columns)]
            self.extra.append(X)
            self.step(X, np.array([a["y"] for a in q]), outside=True)
            n += 1
        return n
