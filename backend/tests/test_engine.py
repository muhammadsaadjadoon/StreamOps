import numpy as np
import pandas as pd
import pytest

from streamops.config import SAMPLES
from streamops.engine.data import DataError, defaults, describe, table, tidy
from streamops.engine.detect import DETECTORS, Adwin, bench
from streamops.engine.measure import compare, moved, reference, right_share
from streamops.engine.models import Columns, Model
from streamops.engine.stream import WAYS, Engine


def sample(name: str) -> pd.DataFrame:
    return tidy(pd.read_parquet(SAMPLES / f"{name}.parquet"))


def setup(rows: int, **more) -> dict:
    return defaults(rows) | {"delay": 0, "family": "trees", "detector": "adwin", "level": "normal", "score": "right"} | more


def play(d: pd.DataFrame, target: str, order: str | None = None, steps: int | None = None, **more) -> Engine:
    s = setup(len(d), **more)
    t = table(d, target, order, [], s["start"])
    e = Engine(t.X, t.y, t.classes, s)
    for i in range(min(steps or e.steps, e.steps)):
        a = s["start"] + i * s["batch"]
        e.step(t.X.iloc[a : a + s["batch"]].reset_index(drop=True), t.y[a : a + s["batch"]], last=i == e.steps - 1)
    return e


@pytest.fixture(scope="module")
def machines() -> Engine:
    return play(sample("machines"), "fails", family="line")


@pytest.mark.parametrize("name", DETECTORS)
def test_detectors_find_a_clear_change_and_stay_quiet_without_one(name):
    r = np.random.default_rng(1)
    d = DETECTORS[name]("normal")
    hits = [d.push((r.random(100) < 0.15).astype(float)) for _ in range(25)]
    if name != "ddm":  # DDM is known for false alarms, the bench shows them
        assert not any(hits)
    else:
        d = DETECTORS[name]("normal")
        d.push((r.random(2000) < 0.15).astype(float))
    later = [d.push((r.random(100) < 0.5).astype(float)) for _ in range(10)]
    found = next(i for i, a in enumerate(later) if a)
    assert found <= 5 and later[found].after > later[found].before


def test_adwin_places_the_change_and_ignores_improvement():
    r = np.random.default_rng(2)
    d = Adwin()
    d.push((r.random(2000) < 0.1).astype(float))
    a = None
    for _ in range(10):
        a = a or d.push((r.random(100) < 0.5).astype(float))
    assert abs(a.since - 2000) <= 64
    d = Adwin()
    d.push((r.random(2000) < 0.5).astype(float))
    assert d.push((r.random(2000) < 0.1).astype(float)) is None
    assert sum(d.sizes) < 2200  # the old, worse part was dropped


def test_bench_is_plausible():
    b = bench(0.2, 0.35, 0, "normal", runs=30)["detectors"]
    assert b["adwin"]["found"] == 1 and b["adwin"]["false"] < 0.2
    assert b["ddm"]["false"] > b["adwin"]["false"]
    eager = bench(0.2, 0.35, 0, "eager", runs=30)["detectors"]
    assert eager["adwin"]["delay"]["middle"] < b["adwin"]["delay"]["middle"]


def test_alarms_come_at_the_known_changes(machines):
    alarms = [e for e in machines.events if e["kind"] == "alarm"]
    first = alarms[0]
    assert 8000 < first["row"] < 8600 and abs(first["since"] - 8000) < 100 and first["after"] > first["before"]
    assert any(14_000 < e["row"] < 17_500 for e in alarms)
    assert not [e for e in alarms if e["row"] > 20_300]  # more load does not change the rule
    assert machines.history[-1]["gaps"]["load"] > 0.3 or machines.versions[-1]["to"] > 20_000


def test_training_again_beats_a_frozen_model(machines):
    c = compare(machines.history, 2, False, list(WAYS))
    assert c["versus"]["watch-frozen"]["low"] > 0.1 and c["versus"]["grow-frozen"]["low"] > 0.1
    assert machines.cost["frozen"]["trained"] == 1 and machines.cost["watch"]["trained"] < machines.cost["plan"]["trained"] < machines.cost["grow"]["trained"]
    assert c["rows"] == 24_000 - machines.s["start"] == len(machines.truth)


def test_scores_match_the_stored_predictions(machines):
    for w in WAYS:
        conf = np.array([h["score"][w] for h in machines.history]).sum(0)
        assert right_share(conf, 2, False) == pytest.approx(np.mean(np.array(machines.guesses[w]) == machines.truth))


def test_every_row_is_predicted_before_it_is_learned():
    """Answers that cannot be predicted: a model that peeked would be right more often than chance."""
    r = np.random.default_rng(0)
    d = pd.DataFrame(r.normal(size=(6000, 4)), columns=list("abcd")).assign(y=r.choice(["p", "q"], 6000))
    for fam in ("trees", "line"):
        e = play(d, "y", family=fam)
        c = compare(e.history, 2, False, list(WAYS))
        assert all(abs(v["value"] - 0.5) < 0.03 for v in c["ways"].values())


def test_versions_only_learn_from_the_past(machines):
    for v in machines.versions:
        assert v["to"] <= machines.s["start"] + (v["step"] + 1) * machines.s["batch"] and v["from"] < v["to"]
    for v in machines.versions[1:]:
        assert v["test"]["new"] > v["test"]["old"]
    assert [v["until"] for v in machines.versions[:-1]] == [v["step"] for v in machines.versions[1:]]


def test_late_answers():
    e = play(sample("machines"), "fails", family="line", delay=4, steps=60)
    assert [h["score"] is None for h in e.history] == [False] * 56 + [True] * 4
    assert all(h["known"] == h["step"] + 4 for h in e.history[:56])
    full = play(sample("machines").head(8000), "fails", family="line", delay=4)
    assert all(h["score"] for h in full.history)  # at the end everything arrives


def test_watching_inputs_needs_no_answers():
    e = play(sample("machines"), "fails", family="line", detector="inputs")
    alarms = [x for x in e.events if x["kind"] == "alarm"]
    assert 20_000 < alarms[0]["row"] < 20_900 and alarms[0]["inputs"][0]["name"] == "load"


def test_faults_by_hand():
    d = sample("machines").head(7900)
    s = setup(len(d), family="line")
    t = table(d, "fails", None, [], s["start"])
    e = Engine(t.X, t.y, t.classes, s)
    b = s["batch"]

    def go(n):
        for _ in range(n):
            a = s["start"] + e.at * b
            e.step(t.X.iloc[a : a + b].reset_index(drop=True), t.y[a : a + b])

    go(40)
    with pytest.raises(DataError):
        e.fault("shift", "line", 2, 10, t.X)
    e.fault("turn", None, 0, 60, t.X)
    go(50)
    assert any(x["kind"] == "alarm" for x in e.events) and len(e.versions) > 1 and e.touched
    assert e.history[45]["broken"] and not e.history[39]["broken"]
    e.mend()
    go(1)
    assert not e.history[-1]["broken"]
    e.fault("empty", "vibration", 0, 5, t.X)
    go(2)
    assert e.history[-1]["gaps"]["vibration"] > 0.8
    n = len(e.versions)
    e.back(1)
    assert len(e.versions) == n + 1 and e.models["watch"] is e.old[1]
    with pytest.raises(DataError):
        e.back(99)


def test_small_updates_learn_new_texts():
    r = np.random.default_rng(0)
    X = pd.DataFrame({"a": r.normal(size=600), "c": r.choice(["x", "z"], 600)})
    new = pd.DataFrame({"a": r.normal(size=600), "c": r.choice(["new", "z"], 600)})
    y, yn = r.integers(0, 2, 600), (new.c == "new").astype(int).to_numpy()
    for fam in ("trees", "line"):
        m = Model(fam, 2, ["c"], False).fit(X, y, grow=True)
        for i in range(0, 600, 50):
            m.learn(new.iloc[i : i + 50], yn[i : i + 50], (new.iloc[: i + 50], yn[: i + 50]))
        assert (m.chance(new).argmax(1) == yn).mean() > 0.9, fam
        assert sum(x["share"] for x in m.looks_at()) == pytest.approx(1)


def test_columns_fill_gaps_and_keep_the_order():
    X = pd.DataFrame({"n": [1.0, np.nan, 3.0] * 10, "t": ["a", None, "b"] * 10, "flat": [7.0] * 30})
    c = Columns().fit(X, ["t"])
    Z = c.turn(X)
    assert np.isfinite(Z).all() and Z.shape == (30, 4) and c.source == ["n", "flat", "t", "t"]
    assert c.turn(pd.DataFrame({"n": [None], "t": ["?"], "flat": [9.0]}))[0].tolist() == [0.0, 2.0, 0.0, 0.0]


def test_moved_columns():
    a = pd.DataFrame({"n": np.arange(1000.0), "t": ["x"] * 1000})
    ref = reference(a, ["t"])
    assert max(moved(ref, a).values()) == 0
    b = pd.DataFrame({"n": np.arange(1000.0) + 500, "t": ["x"] * 500 + [None] * 500})
    assert moved(ref, b) == {"n": pytest.approx(0.5), "t": pytest.approx(0.5)}


def test_fair_score_counts_classes_the_same():
    assert right_share([90, 0, 10, 0], 2, False) == 0.9 and right_share([90, 0, 10, 0], 2, True) == 0.5


def test_table_sorts_and_explains():
    n = 600
    r = np.random.default_rng(0)
    d = tidy(pd.DataFrame({"id": range(n), "on": pd.date_range("2024-01-01", periods=n).strftime("%d.%m.%Y")[::-1], "v": r.normal(size=n), "price": r.normal(100, 9, n).round(2)}))
    assert describe(d)["suggested"]["order"] == "on"
    t = table(d, "price", "on", [], 100)
    assert t.when[0] == "2024-01-01" and t.when == sorted(t.when) and list(t.X) == ["v"]
    assert t.cut == pytest.approx(np.median(d.price[::-1][:100])) and len(t.notes) == 3
    with pytest.raises(DataError):
        table(d.assign(price="same"), "price", None)
    with pytest.raises(DataError):
        table(d, "price", "nothing")


@pytest.mark.parametrize("name,target,order", [("electricity", "price_goes", "day"), ("weather", "rain", None), ("deposits", "subscribed", None), ("machines", "fails", None)])
def test_suggestions_for_the_samples(name, target, order):
    assert describe(sample(name))["suggested"] == {"target": target, "order": order}


def test_three_classes_and_gaps():
    r = np.random.default_rng(4)
    n = 3000
    x = r.normal(size=(n, 3))
    d = pd.DataFrame(x, columns=list("abc")).assign(k=np.array(["lo", "mid", "hi"])[np.digitize(x[:, 0], [-0.5, 0.5])])
    d.loc[r.random(n) < 0.2, "b"] = np.nan
    for fam in ("trees", "line"):
        e = play(tidy(d), "k", family=fam, score="fair")
        c = compare(e.history, 3, True, list(WAYS))
        assert c["ways"]["watch"]["value"] > 0.8 and c["simple"] == pytest.approx(1 / 3)


def test_a_bad_model_is_not_forgotten():
    """Broken from the first rows on: the model never falls again, so a detector alone would leave it bad forever."""
    r = np.random.default_rng(3)
    n = 5200
    x = r.normal(size=(n, 3))
    k = np.where(np.arange(n) >= 2600, x[:, 1], x[:, 0]) + r.normal(0, 0.2, n)
    d = pd.DataFrame(x, columns=list("abc")).assign(y=np.array(["lo", "mid", "hi"])[np.digitize(k, [-0.5, 0.5])])
    s = setup(n, delay=2)
    t = table(d, "y", None, [], s["start"])
    e = Engine(t.X, t.y, t.classes, s)
    for i in range(e.steps):
        if i == 1:
            e.fault("empty", "a", 0, 30, t.X)
        a = s["start"] + i * s["batch"]
        e.step(t.X.iloc[a : a + s["batch"]].reset_index(drop=True), t.y[a : a + s["batch"]], last=i == e.steps - 1)
    assert np.mean([h["roll"]["watch"] for h in e.history[-10:]]) > 0.75
