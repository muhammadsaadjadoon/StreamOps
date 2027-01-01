"""Computes every number of docs/REPORT.md and writes docs/results.json. Run it inside the folder backend."""

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from streamops.config import SAMPLES
from streamops.engine.data import defaults, table, tidy
from streamops.engine.detect import bench
from streamops.engine.measure import compare
from streamops.engine.stream import WAYS, Engine

STREAMS = {"electricity": ("price_goes", "day"), "weather": ("rain", None), "deposits": ("subscribed", None), "machines": ("fails", None)}


def play(name: str, **more) -> tuple[Engine, dict]:
    d = tidy(pd.read_parquet(SAMPLES / f"{name}.parquet"))
    s = defaults(len(d)) | {"delay": 0, "family": "trees", "detector": "adwin", "level": "normal", "score": "right"} | more
    t = table(d, *STREAMS[name], [], s["start"])
    e = Engine(t.X, t.y, t.classes, s)
    for i in range(e.steps):
        a = s["start"] + i * s["batch"]
        e.step(t.X.iloc[a : a + s["batch"]].reset_index(drop=True), t.y[a : a + s["batch"]], last=i == e.steps - 1)
    return e, compare(e.history, e.k, e.fair, list(WAYS))


def short(e: Engine, c: dict) -> dict:
    last = np.array(e.truth)[:-1] == np.array(e.truth)[1:]
    return {
        "setup": e.s, "rows": e.total, "steps": e.steps, **{k: c[k] for k in ("ways", "versus", "simple", "simple_late")}, "cost": e.cost, "versions": len(e.versions), "same_as_last": float(last.mean()),
        "alarms": [{k: x[k] for k in ("row", "since", "before", "after", "result", "moved")} for x in e.events if x["kind"] == "alarm"],
    }  # fmt: skip


if __name__ == "__main__":
    out, start = {"streams": {}, "line": {}, "detectors": {}, "delay": {}, "bench": {}}, time.time()
    for n in STREAMS:
        out["streams"][n] = short(*play(n))
        out["line"][n] = short(*play(n, family="line"))
        out["detectors"][n] = {"adwin": out["streams"][n]} | {d: short(*play(n, detector=d)) for d in ("ph", "ddm", "limit", "inputs")}
        print(n, {w: round(v["value"], 3) for w, v in out["streams"][n]["ways"].items()}, round(time.time() - start), "s", flush=True)
    for k in (0, 2, 5, 10):
        out["delay"][k] = short(*play("machines", delay=k))
    for level in ("calm", "normal", "eager"):
        out["bench"][level] = {f"{a}-{b}-{s}": {k: {q: v[q] for q in ("found", "false", "delay")} for k, v in bench(a, b, s, level, runs=200)["detectors"].items()} for a, b, s in ((0.2, 0.3, 0), (0.2, 0.25, 0), (0.2, 0.3, 2000))}
    (ROOT / "docs" / "results.json").write_text(json.dumps(out, indent=1))
