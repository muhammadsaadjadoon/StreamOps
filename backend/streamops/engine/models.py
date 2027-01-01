"""Two kinds of model. Both can be trained from the beginning, and both can learn from a few new rows."""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.tree import DecisionTreeClassifier

from .data import show

FAMILIES = {"trees": "Forest of trees", "line": "Logistic regression"}


class Columns:
    """Fills gaps, scales numbers and turns texts into yes/no columns. It knows only the rows it was fitted on."""

    def fit(self, X: pd.DataFrame, texts: list[str]) -> Columns:
        self.numbers = [c for c in X if c not in texts]
        v = self._raw(X)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # a column can be empty in these rows
            self.mid = np.nan_to_num(np.nanmedian(v, axis=0)) if len(self.numbers) else np.zeros(0)
        v = np.where(np.isfinite(v), v, self.mid)
        self.mean, self.var = v.mean(0), v.var(0)
        self.levels: dict[str, dict[str, int]] = {c: {} for c in texts}
        self.source = list(self.numbers)  # the column of the table behind every column of the model
        self.discover(X)
        return self

    def discover(self, X: pd.DataFrame) -> int:
        """Adds texts that were not known yet as new columns at the end. Returns how many there are."""
        new = 0
        for c, known in self.levels.items():
            count = X[c].map(show, na_action="ignore").value_counts()
            for v in count[count >= max(5, 0.005 * len(X))].index:
                if v not in known and len(known) < 30:
                    known[v] = len(self.source)
                    self.source.append(c)
                    new += 1
        return new

    def _raw(self, X: pd.DataFrame) -> np.ndarray:
        return np.column_stack([pd.to_numeric(X[c], errors="coerce").to_numpy(float) for c in self.numbers]) if self.numbers else np.zeros((len(X), 0))

    def follow(self, X: pd.DataFrame, rate: float) -> None:
        """Lets the scale of the numbers move slowly with the new rows."""
        v = self._raw(X)
        v = np.where(np.isfinite(v), v, self.mid)
        if len(v):
            self.mean += rate * (v.mean(0) - self.mean)
            self.var += rate * (((v - self.mean) ** 2).mean(0) - self.var)

    def turn(self, X: pd.DataFrame, limit: float | None = None) -> np.ndarray:
        v = self._raw(X)
        size = np.sqrt(self.var)
        v = (np.where(np.isfinite(v), v, self.mid) - self.mean) / np.where(size > 1e-9, size, 1.0)
        out = np.zeros((len(X), len(self.source)))
        out[:, : len(self.numbers)] = v if limit is None else np.clip(v, -limit, limit)
        for c, known in self.levels.items():
            code = X[c].map(lambda q, m=known: -1 if q is None or q != q else m.get(show(q), -1)).to_numpy(int)
            hit = np.flatnonzero(code >= 0)
            out[hit, code[hit]] = 1
        return out


def weights(y: np.ndarray, k: int, fair: bool) -> np.ndarray | None:
    """Every class counts the same in the training, if the user wants that."""
    if not fair:
        return None
    n = np.bincount(y, minlength=k)
    return (len(y) / (np.count_nonzero(n) * np.maximum(n, 1)))[y]


class Model:
    def __init__(self, family: str, k: int, texts: list[str], fair: bool, seed: int = 0) -> None:
        self.family, self.k, self.texts, self.fair, self.seed = family, k, texts, fair, seed

    def fit(self, X: pd.DataFrame, y: np.ndarray, grow: bool = False) -> Model:
        """``grow`` prepares the model for small updates."""
        self.cols = Columns().fit(X, self.texts)
        self.grow, Z, w = grow, self._turn(X), weights(y, self.k, self.fair)
        if self.family == "trees":
            self.rng = np.random.default_rng(self.seed)
            self.trees = [(t, 1.0) for t in self._plant(Z, y, w, 30)]
        elif grow:
            self.est = SGDClassifier(loss="log_loss", alpha=1e-4, learning_rate="constant", eta0=0.01, random_state=self.seed)
            for _ in range(8):
                p = np.random.default_rng(self.seed).permutation(len(y))
                self.est.partial_fit(Z[p], y[p], classes=np.arange(self.k), sample_weight=None if w is None else w[p])
        elif len(np.unique(y)) > 1:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # newer versions of scikit-learn rename the setting C
                self.est = LogisticRegression(C=1.0, max_iter=500).fit(Z, y, sample_weight=w)
        else:
            self.est = int(y[0])  # one class only
        return self

    def _turn(self, X: pd.DataFrame) -> np.ndarray:
        return self.cols.turn(X, 8.0 if self.family == "line" else None)  # one wild value must not break a straight line

    def _plant(self, Z: np.ndarray, y: np.ndarray, w: np.ndarray | None, n: int) -> list[DecisionTreeClassifier]:
        """Each tree sees its own random draw of the rows. If all classes count the same, it draws equally many rows of each."""
        out = []
        groups = [g for g in (np.flatnonzero(y == c) for c in range(self.k)) if len(g)]
        each = max(30, min(len(g) for g in groups))
        for _ in range(n):
            i = self.rng.integers(0, len(y), len(y)) if w is None else np.concatenate([self.rng.choice(g, each) for g in groups])
            out.append(DecisionTreeClassifier(max_features="sqrt", min_samples_leaf=5, max_depth=14, random_state=int(self.rng.integers(1 << 31))).fit(Z[i], y[i]))
        return out

    def learn(self, X: pd.DataFrame, y: np.ndarray, recent: tuple[pd.DataFrame, np.ndarray]) -> None:
        """A small update from the newest rows, without starting again.

        Logistic regression takes a few steps downhill. The forest plants three young trees on the last few thousand rows,
        weighs every tree by how well it did on the newest rows, and removes the worst."""
        Xr, yr = recent
        new = self.cols.discover(Xr)
        if self.family == "line":
            self.cols.follow(X, 0.05)
            if new:
                self.est.coef_ = np.hstack([self.est.coef_, np.zeros((len(self.est.coef_), new))])
                self.est.n_features_in_ += new
            Z, w = self._turn(X), weights(y, self.k, self.fair)
            for _ in range(3):
                self.est.partial_fit(Z, y, sample_weight=w)
            return
        Z = self._turn(X)
        w = weights(y, self.k, self.fair)
        w = np.ones(len(y)) if w is None else w
        right = lambda t: float(w[t.predict(Z[:, : t.n_features_in_]) == y].sum() / w.sum())  # noqa: E731
        old = [(t, 0.7 * v + 0.3 * right(t) ** 3) for t, v in self.trees]
        new = self._plant(self._turn(Xr), yr, weights(yr, self.k, self.fair), 3)
        start = float(np.mean([v for _, v in old]))
        self.trees = sorted(old, key=lambda q: q[1])[max(0, len(old) + 3 - 40) :] + [(t, max(start, 1e-6)) for t in new]

    def chance(self, X: pd.DataFrame) -> np.ndarray:
        Z = self._turn(X)
        out = np.zeros((len(Z), self.k))
        if self.family == "trees":
            for t, v in self.trees:
                out[:, t.classes_] += v * t.predict_proba(Z[:, : t.n_features_in_])
            return out / sum(v for _, v in self.trees)
        if isinstance(self.est, int):
            out[:, self.est] = 1
            return out
        p = self.est.predict_proba(Z)
        out[:, self.est.classes_] = p
        return out

    def looks_at(self) -> list[dict]:
        """How much each column of the table counts in this model. The shares add up to 1."""
        if self.family == "trees":
            v = np.zeros(len(self.cols.source))
            for t, w in self.trees:
                v[: t.n_features_in_] += t.feature_importances_ * w
        else:
            v = np.zeros(len(self.cols.source)) if isinstance(self.est, int) else np.abs(self.est.coef_).sum(0)
            at = len(self.cols.numbers)
            v[:at] = np.where(self.cols.var[:at] > 1e-18, v[:at], 0)
        by: dict[str, float] = {}
        for c, x in zip(self.cols.source, v):
            by[c] = by.get(c, 0.0) + float(x)
        total = sum(by.values()) or 1.0
        return [{"name": c, "share": x / total} for c, x in sorted(by.items(), key=lambda q: -q[1])]
