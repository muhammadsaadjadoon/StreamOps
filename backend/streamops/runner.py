"""Keeps streams moving. Every playing stream has its own thread, and its engine is saved so it can continue after a restart."""

from __future__ import annotations

import datetime as dt
import logging
import secrets
import threading
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import delete, select, update

from .config import GUEST_DAYS, STORAGE
from .db import Dataset, Login, Notice, SessionLocal, Stream, User, now
from .engine.data import DataError, Table, table, tidy
from .engine.measure import many
from .engine.stream import WAYS, Engine

log = logging.getLogger("streamops")
FILES = STORAGE / "files"
FILES.mkdir(parents=True, exist_ok=True)
SPEEDS = {"slow": 1.0, "normal": 4.0, "fast": 15.0, "max": None}  # batches in one second
MAX_PLAYING = 4


def new_id() -> str:
    return secrets.token_hex(8)


def file_of(dataset_id: str) -> Path:
    return FILES / f"{dataset_id}.parquet"


def engine_of(stream_id: str) -> Path:
    return FILES / f"{stream_id}.engine"


def load(dataset_id: str) -> pd.DataFrame:
    f = file_of(dataset_id)
    if not f.exists():
        raise DataError("The file behind this stream is gone. Upload it again.")
    return tidy(pd.read_parquet(f))


def open_table(dataset_id: str, setup: dict) -> Table:
    return table(load(dataset_id), setup["target"], setup["order"], setup["leave"], setup["start"])


class Runner:
    def __init__(self, stream_id: str, dataset_id: str, setup: dict, fresh: bool = False) -> None:
        self.id, self.setup = stream_id, setup
        self.lock = threading.RLock()
        self.table = open_table(dataset_id, setup)
        f = engine_of(stream_id)
        if fresh or not f.exists():
            t = self.table
            self.engine = Engine(t.X, t.y, t.classes, setup)
            self.save()
        else:
            try:
                self.engine: Engine = joblib.load(f)  # only files that this app wrote itself
            except Exception as e:  # made by another version of a package
                raise DataError("The saved models do not fit the installed packages. Start the stream again from the beginning.") from e
        self.playing, self.speed, self.thread, self.used, self.gone = False, "normal", None, time.monotonic(), False

    @property
    def status(self) -> str:
        return "playing" if self.playing else "done" if self.engine.at >= self.engine.steps else "paused"

    def step(self) -> None:
        with self.lock:
            e, s = self.engine, self.setup
            if e.at >= e.steps:
                return
            a = s["start"] + e.at * s["batch"]
            e.step(self.table.X.iloc[a : a + s["batch"]].reset_index(drop=True), self.table.y[a : a + s["batch"]], last=e.at == e.steps - 1)
            if e.at >= e.steps:
                e.digest()

    def play(self, speed: str) -> None:
        self.speed = speed
        with self.lock:
            if self.playing or self.engine.at >= self.engine.steps:
                return
            self.playing = True
            self.thread = threading.Thread(target=self._play, name=f"stream-{self.id}", daemon=True)
            self.thread.start()
        self._mark("playing")

    def pause(self) -> None:
        self.playing = False
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=30)

    def _play(self) -> None:
        saved, problem = time.monotonic(), ""
        try:
            while self.playing and self.engine.at < self.engine.steps:
                t, seen = time.monotonic(), len(self.engine.events)
                self.step()
                if self.speed != "max":  # at full speed there is one message at the end
                    for e in self.engine.events[seen:]:
                        if e["kind"] == "alarm":
                            tell(self.id, "alarm", e["text"])
                if time.monotonic() - saved > 20:
                    self.save()
                    saved = time.monotonic()
                wait = SPEEDS[self.speed]
                until = t + (1 / wait if wait else 0)
                while self.playing and time.monotonic() < until:
                    time.sleep(min(0.05, max(0.0, until - time.monotonic())))
                if not wait:
                    time.sleep(0.001)  # lets requests through
        except Exception:
            log.exception("Stream %s failed", self.id)
            problem = "Something in this file could not be processed. Check the columns, then start the stream again."
        if self.gone:
            self.playing = False
            return
        self.save()
        if problem:
            self._mark("failed", problem)
            tell(self.id, "failed", problem)
            self.playing = False
            return
        done = self.engine.at >= self.engine.steps
        self._mark("done" if done else "paused")
        if done:
            s = self.summary()
            n = s["alarms"]
            tell(self.id, "done", f"The stream is through: {n} {'alarm' if n == 1 else 'alarms'}, {s['versions']} versions. Most often right: {WAYS[s['best']].lower()}, {s['values'][s['best']]:.1%}.")
        # Only now may the status turn done or paused: the summary is saved
        # and the notice is written, so nothing a reader sees is stale.
        self.playing = False

    def _mark(self, status: str, problem: str = "") -> None:
        with SessionLocal() as db:
            db.execute(update(Stream).where(Stream.id == self.id).values(status=status, problem=problem))
            db.commit()

    def summary(self) -> dict:
        e = self.engine
        done = [h for h in e.history if h["score"]]
        values = None
        if done:
            total = np.array([[h["score"][w] for h in done] for w in WAYS]).sum(1)
            values = {w: float(v) for w, v in zip(WAYS, many(total, e.k, e.fair))}
        line = [h["roll"]["watch"] for h in done]
        flat = [h["roll"]["frozen"] for h in done]
        few = max(1, len(line) // 60)
        return {
            "at": min(e.at, e.steps), "steps": e.steps, "rows": e.total, "classes": e.classes, "values": values, "best": max(values, key=values.get) if values else None, "line": line[::few], "flat": flat[::few],
            "alarms": sum(x["kind"] == "alarm" for x in e.events), "versions": len(e.versions), "now": line[-1] if line else None,
        }  # fmt: skip

    def save(self) -> None:
        with self.lock:
            if getattr(self, "gone", False):
                return
            part = engine_of(self.id).with_suffix(".part")
            joblib.dump(self.engine, part, compress=1)
            part.replace(engine_of(self.id))
            s = self.summary()
        with SessionLocal() as db:
            db.execute(update(Stream).where(Stream.id == self.id).values(summary=s))
            db.commit()


RUNNERS: dict[str, Runner] = {}
_lock = threading.Lock()


def runner(s: Stream) -> Runner:
    with _lock:
        r = RUNNERS.get(s.id)
        if not r:
            r = RUNNERS[s.id] = Runner(s.id, s.dataset_id, s.setup)
            idle = sorted((x for x in RUNNERS.values() if not x.playing and x is not r), key=lambda x: x.used)
            for x in idle[:-5]:  # the newest five stay in memory
                x.save()
                del RUNNERS[x.id]
        r.used = time.monotonic()
        return r


def restart(s: Stream) -> Runner:
    """Back to the first row, with the settings that the stream has now."""
    with _lock:
        old = RUNNERS.pop(s.id, None)
        if old:
            old.gone = True
            old.pause()
        r = RUNNERS[s.id] = Runner(s.id, s.dataset_id, s.setup, fresh=True)
        return r


def forget(stream_id: str) -> None:
    with _lock:
        r = RUNNERS.pop(stream_id, None)
    if r:
        r.gone = True
        r.pause()
    engine_of(stream_id).unlink(missing_ok=True)


def tell(stream_id: str, kind: str, text: str) -> None:
    with SessionLocal() as db:
        s = db.get(Stream, stream_id)
        if s:
            db.add(Notice(user_id=s.user_id, stream_id=s.id, kind=kind, text=text[:300]))
            db.commit()


def drop_dataset(dataset_id: str) -> None:
    file_of(dataset_id).unlink(missing_ok=True)


def close() -> None:
    for r in list(RUNNERS.values()):
        r.pause()
        r.save()
    RUNNERS.clear()


def tidy_up() -> None:
    """On start: streams that were playing wait for their user, and old guests, expired logins and unused files are removed."""
    with SessionLocal() as db:
        db.execute(update(Stream).where(Stream.status == "playing").values(status="paused"))
        db.execute(delete(Login).where(Login.expires < now()))
        db.execute(delete(User).where(User.is_guest, User.created < now() - dt.timedelta(days=GUEST_DAYS)))
        db.execute(delete(Dataset).where(Dataset.id.not_in(select(Stream.dataset_id)), Dataset.created < now() - dt.timedelta(days=1)))
        db.commit()
        known = {*(f"{i}.parquet" for i in db.scalars(select(Dataset.id))), *(f"{i}.engine" for i in db.scalars(select(Stream.id)))}
    for f in FILES.iterdir():
        if f.suffix in {".parquet", ".engine", ".part"} and f.name not in known:
            f.unlink(missing_ok=True)
