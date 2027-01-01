"""Scores of a stream, how far columns have moved, and a fair comparison of the four ways."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data import show


def right_share(conf: np.ndarray, k: int, fair: bool) -> float:
    """From counts of (truth, guess): the share of right answers, or its average over the classes."""
    c = np.asarray(conf, float).reshape(k, k)
    if not fair:
        return float(np.trace(c) / max(1, c.sum()))
    rows = c.sum(1)
    return float(np.mean(np.diag(c)[rows > 0] / rows[rows > 0])) if rows.any() else 0.0


def many(conf: np.ndarray, k: int, fair: bool) -> np.ndarray:
    """The same for an array of count tables with shape (..., k * k)."""
    c = np.asarray(conf, float).reshape(*conf.shape[:-1], k, k)
    d = np.diagonal(c, axis1=-2, axis2=-1)
    if not fair:
        return d.sum(-1) / np.maximum(1, c.sum((-1, -2)))
    rows = c.sum(-1)
    return np.divide(d, rows, out=np.zeros_like(d), where=rows > 0).sum(-1) / np.maximum(1, (rows > 0).sum(-1))


def reference(X: pd.DataFrame, texts: list[str]) -> dict:
    """How every column looked in the rows that the model learned from."""
    out = {}
    for c in X:
        if c in texts:
            out[c] = ("text", X[c].map(show, na_action="ignore").fillna("(empty)").value_counts(normalize=True).to_dict())
        else:
            v = pd.to_numeric(X[c], errors="coerce").to_numpy(float)
            out[c] = ("number", np.sort(v[np.isfinite(v)]), float(np.mean(~np.isfinite(v))))
    return out


def moved(ref: dict, X: pd.DataFrame) -> dict[str, float]:
    """For each column the largest gap between old and new: 0 means the same values, 1 means no overlap.

    Numbers use the Kolmogorov-Smirnov distance, texts the share that would have to change. Empty cells count as a value of their own."""
    out = {}
    for c, r in ref.items():
        if r[0] == "text":
            now = X[c].map(show, na_action="ignore").fillna("(empty)").value_counts(normalize=True).to_dict()
            out[c] = 0.5 * sum(abs(now.get(v, 0.0) - r[1].get(v, 0.0)) for v in {*now, *r[1]})
            continue
        v = pd.to_numeric(X[c], errors="coerce").to_numpy(float)
        gone = float(np.mean(~np.isfinite(v)))
        v = np.sort(v[np.isfinite(v)])
        gap = 0.0
        if len(v) and len(r[1]):
            at = np.concatenate([r[1], v])
            gap = float(np.abs(np.searchsorted(r[1], at, side="right") / len(r[1]) - np.searchsorted(v, at, side="right") / len(v)).max())
        out[c] = float(max(gap, abs(gone - r[2])))
    return out


def compare(history: list[dict], k: int, fair: bool, ways: list[str], block: int = 8, draws: int = 1000, seed: int = 0) -> dict:
    """The result of the whole stream with ranges. Neighbouring batches are alike, so whole blocks of batches are redrawn."""
    done = [h for h in history if h["score"]]
    if len(done) < 2:
        return {}
    conf = np.array([[h["score"][w] for h in done] for w in ways], float)  # ways, steps, k*k
    n = conf.shape[1]
    block = max(1, min(block, n // 5))
    r = np.random.default_rng(seed)
    starts = r.integers(0, n - block + 1, (draws, int(np.ceil(n / block))))
    at = (starts[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :n]
    runs = many(conf[:, at].sum(2), k, fair)  # ways, draws
    full = many(conf.sum(1), k, fair)
    span = lambda v, x: {"value": float(v), "low": float(np.quantile(x, 0.025)), "high": float(np.quantile(x, 0.975))}  # noqa: E731
    out = {"ways": {w: span(full[i], runs[i]) | {"classes": [float(a) for a in np.diag(conf[i].sum(0).reshape(k, k)) / np.maximum(1, conf[i].sum(0).reshape(k, k).sum(1))], "counts": conf[i].sum(0).astype(int).tolist()} for i, w in enumerate(ways)}, "versus": {}}
    for i, a in enumerate(ways):
        for j, b in enumerate(ways):
            if i != j:
                out["versus"][f"{a}-{b}"] = span(full[i] - full[j], runs[i] - runs[j])
    late = conf[:, -max(1, n // 4) :].sum(1)  # the last quarter shows how the models end up
    for i, w in enumerate(ways):
        out["ways"][w]["late"] = float(many(late[i], k, fair))
    counts = late[0].reshape(k, k).sum(1)
    out["simple_late"] = 1 / int((counts > 0).sum()) if fair else float(counts.max() / counts.sum())
    counts = conf[0].sum(0).reshape(k, k).sum(1)
    out["simple"] = 1 / int((counts > 0).sum()) if fair else float(counts.max() / counts.sum())
    out["rows"] = int(counts.sum())
    return out
