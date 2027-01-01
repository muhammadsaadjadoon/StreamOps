"""Five ways to notice that a model gets worse. Written for this project.

Each one reads the mistakes of the model in order (1 wrong, 0 right) and raises an alarm when they become more frequent.
``push`` takes the newest mistakes and returns an Alarm or None. Row numbers count from the last reset."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

BLOCK = 32  # ADWIN looks for a change after every 32 rows, like the usual implementations


@dataclass
class Alarm:
    at: int  # rows seen when the alarm came
    since: int | None  # row at which the change probably began
    before: float
    after: float
    start: int = 0  # the first row that the detector compared


class Adwin:
    """Adaptive windowing (Bifet and Gavaldà, 2007): keeps a window and tests every way to cut it into old and new.

    When the two parts differ by more than chance allows, the old part is dropped. An alarm is raised only when the new part is worse."""

    levels = {"calm": 2e-5, "normal": 2e-3, "eager": 5e-2}

    def __init__(self, level: str = "normal") -> None:
        self.delta = self.levels[level]
        self.reset()

    def reset(self) -> None:
        self.sums, self.sizes, self.rest, self.seen, self.start = [], [], [], 0, 0
        self.state = {"now": None, "usual": None, "heat": 0.0}

    def push(self, errors: np.ndarray) -> Alarm | None:
        found = None
        for e in np.asarray(errors, float):
            self.rest.append(e)
            self.seen += 1
            if len(self.rest) == BLOCK:
                self.sums.append(sum(self.rest))
                self.sizes.append(BLOCK)
                self.rest = []
                found = self._cut() or found
        return found

    def _cut(self) -> Alarm | None:
        if len(self.sums) > 400:  # old blocks are joined in pairs, so the window can grow without limit
            self.sums = [a + b for a, b in zip(self.sums[:200:2], self.sums[1:200:2])] + self.sums[200:]
            self.sizes = [a + b for a, b in zip(self.sizes[:200:2], self.sizes[1:200:2])] + self.sizes[200:]
        out = None
        while len(self.sums) > 1:
            s, n = np.cumsum(self.sums), np.cumsum(self.sizes)
            total, rows = s[-1], n[-1]
            n0, n1 = n[:-1], rows - n[:-1]
            old, new = s[:-1] / n0, (total - s[:-1]) / n1
            p = total / rows
            d = np.log(2 * np.log(max(rows, 3)) / self.delta)
            m = 1 / n0 + 1 / n1
            limit = np.sqrt(2 * m * p * (1 - p) * d) + 2 / 3 * m * d
            over = np.abs(new - old) / limit
            self.state["heat"] = float(np.max((new - old) / limit))
            if over.max() <= 1:
                break
            k = int(over.argmax())
            if new[k] > old[k]:
                out = Alarm(self.seen, self.start + int(n[k]), float(old[k]), float(new[k]), self.start)
            self.start += int(n[k])
            self.sums, self.sizes = self.sums[k + 1 :], self.sizes[k + 1 :]
        return out


class Ddm:
    """Drift detection method (Gama and others, 2004): the error since the start against its lowest value so far."""

    levels = {"calm": 4.0, "normal": 3.0, "eager": 2.5}

    def __init__(self, level: str = "normal") -> None:
        self.k = self.levels[level]
        self.reset()

    def reset(self) -> None:
        self.n, self.wrong, self.best, self.p_min, self.s_min, self.at_min = 0, 0.0, np.inf, 0.0, 0.0, 0
        self.state = {"now": None, "usual": None, "heat": 0.0}

    def push(self, errors: np.ndarray) -> Alarm | None:
        for e in np.asarray(errors, float):
            self.n += 1
            self.wrong += e
            if self.n < 30:
                continue
            p = self.wrong / self.n
            s = (p * (1 - p) / self.n) ** 0.5
            if p + s < self.best and s > 0:
                self.best, self.p_min, self.s_min, self.at_min, self.wrong_min = p + s, p, s, self.n, self.wrong
            if not self.s_min:
                continue
            self.state["heat"] = (p + s - self.p_min) / (self.k * self.s_min)
            if self.state["heat"] > 1:
                n = self.n - self.at_min
                out = Alarm(self.n, self.at_min, self.p_min, (self.wrong - self.wrong_min) / max(1, n))
                self.reset()
                return out
        return None


class PageHinkley:
    """Page-Hinkley test (Page, 1954): adds up how far the error is above its mean, minus a small allowance."""

    levels = {"calm": 60.0, "normal": 35.0, "eager": 20.0}
    allow = 0.01

    def __init__(self, level: str = "normal") -> None:
        self.limit = self.levels[level]
        self.reset()

    def reset(self) -> None:
        self.n, self.total, self.up, self.low, self.at_low, self.total_low = 0, 0.0, 0.0, 0.0, 0, 0.0
        self.state = {"now": None, "usual": None, "heat": 0.0}

    def push(self, errors: np.ndarray) -> Alarm | None:
        for e in np.asarray(errors, float):
            self.n += 1
            self.total += e
            self.up += e - self.total / self.n - self.allow
            if self.up < self.low:
                self.low, self.at_low, self.total_low = self.up, self.n, self.total
            self.state["heat"] = (self.up - self.low) / self.limit
            if self.state["heat"] > 1 and self.n >= 30:
                n = self.n - self.at_low
                out = Alarm(self.n, self.at_low, self.total_low / max(1, self.at_low), (self.total - self.total_low) / n)
                self.reset()
                return out
        return None


class Limit:
    """The simple rule of many teams: the error of the last 500 rows is some points above the error of the first 500."""

    levels = {"calm": 0.12, "normal": 0.08, "eager": 0.05}
    size = 500

    def __init__(self, level: str = "normal") -> None:
        self.gap = self.levels[level]
        self.reset()

    def reset(self) -> None:
        self.e = np.zeros(0)
        self.n, self.first = 0, None
        self.state = {"now": None, "usual": None, "heat": 0.0}

    def push(self, errors: np.ndarray) -> Alarm | None:
        e = np.asarray(errors, float)
        self.e = np.concatenate([self.e, e])
        self.n += len(e)
        if self.first is None:
            if self.n < self.size:
                return None
            self.first = float(self.e[: self.size].mean())
        if self.n < 2 * self.size:
            self.e = self.e[-2 * self.size :]
            return None
        # the mean of the last 500 rows after each of the newest rows
        c = np.cumsum(np.concatenate([[0.0], self.e]))
        k = min(len(e), len(self.e) - self.size + 1, self.n - 2 * self.size + 1)
        ends = np.arange(len(self.e) - k + 1, len(self.e) + 1)
        means = (c[ends] - c[ends - self.size]) / self.size
        self.state["heat"] = float((means[-1] - self.first) / self.gap)
        hit = np.flatnonzero(means - self.first > self.gap)
        last_start = self.n
        self.e = self.e[-2 * self.size :]
        if len(hit):
            at = last_start - k + 1 + int(hit[0])
            out = Alarm(at, None, self.first, float(means[hit[0]]))
            self.reset()
            return out
        return None


DETECTORS = {"adwin": Adwin, "ddm": Ddm, "ph": PageHinkley, "limit": Limit}
NAMES = {"adwin": "ADWIN", "ddm": "DDM", "ph": "Page-Hinkley", "limit": "Fixed limit", "inputs": "Watch the inputs"}
INPUT_LEVELS = {"calm": 0.4, "normal": 0.3, "eager": 0.2}


def bench(before: float, after: float, slow: int, level: str, runs: int = 150, warm: int = 2000, room: int = 4000, calm: int = 10_000, seed: int = 0) -> dict:
    """Streams of mistakes with a change at a known row: how soon is it noticed, and how often is there an alarm for nothing?"""
    r = np.random.default_rng(seed)
    at = np.arange(warm + room)
    p = before + (after - before) * np.clip((at - warm) / max(1, slow), 0, 1)
    streams = (r.random((runs, warm + room)) < p).astype(float)
    quiet = (r.random((max(20, runs // 3), calm)) < before).astype(float)
    out = {}
    for key, make in DETECTORS.items():
        late, early = [], 0
        for s in streams:
            d = make(level)
            a = d.push(s[:warm])
            if a:  # an alarm before the change is counted below; here the detector starts again like a new one
                early += 1
                d = make(level)
                d.push(s[warm - 1000 : warm])
            hit = None
            for i in range(warm, warm + room, 100):
                seen = d.n if hasattr(d, "n") else d.seen
                a = d.push(s[i : i + 100])
                if a:
                    hit = i - warm + max(1, min(100, a.at - seen))
                    break
            late.append(hit)
        false = 0
        for s in quiet:
            d = make(level)
            for i in range(0, calm, 100):
                if d.push(s[i : i + 100]):
                    false += 1
                    d.reset()
        hits = sorted(x for x in late if x is not None)
        out[key] = {
            "name": NAMES[key], "found": len(hits) / runs, "false": false / len(quiet), "early": early / runs,
            "delay": {q: float(np.quantile(hits, v)) for q, v in (("low", 0.1), ("middle", 0.5), ("high", 0.9))} if hits else None,
        }  # fmt: skip
    one = streams[0]
    c = np.cumsum(np.concatenate([[0.0], one]))
    ends = np.arange(200, len(one) + 1, 50)
    return {"detectors": out, "runs": runs, "warm": warm, "room": room, "example": {"x": (ends).tolist(), "error": ((c[ends] - c[ends - 200]) / 200).round(4).tolist()}}
