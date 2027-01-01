"""Builds the sample streams in backend/samples.

python scripts/prepare_data.py elec.csv weather.csv bank-additional-full.csv

elec.csv and weather.csv: https://github.com/scikit-multiflow/streaming-datasets
bank-additional-full.csv: https://archive.ics.uci.edu/dataset/222/bank+marketing
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "backend" / "samples"


def electricity(path: str) -> pd.DataFrame:
    """Power market of New South Wales, 1996 to 1998, one row for every half hour. This version of the data has no dates, so the days are numbered."""
    d = pd.read_csv(path)
    assert len(d) % 48 == 0 and (d.period.to_numpy().reshape(-1, 48) == d.period.to_numpy()[:48]).all()  # whole days, no gaps inside
    return pd.DataFrame(
        {
            "day": np.arange(len(d)) // 48 + 1,
            "time_of_day": (d.period * 23.5).round(1),
            "price_nsw": d.nswprice.round(6),
            "demand_nsw": d.nswdemand.round(6),
            "price_victoria": d.vicprice.round(6),
            "demand_victoria": d.vicdemand.round(6),
            "transfer": d.transfer.round(6),
            "price_goes": d["class"].map({1: "up", 0: "down"}),
        }
    )


def weather(path: str) -> pd.DataFrame:
    """One row for every measured day at Offutt Air Force Base, Nebraska, 1949 to 1999, in order."""
    d = pd.read_csv(path)
    d.columns = ["temperature", "dew_point", "pressure", "visibility", "wind", "wind_max", "warmest", "coldest", "rain"]
    d["rain"] = d.rain.map({1: "yes", 0: "no"})
    return d


def deposits(path: str) -> pd.DataFrame:
    """Phone calls of a Portuguese bank in order of date, May 2008 to November 2010.

    The length of the call is left out, because it is only known when the call is over."""
    d = pd.read_csv(path, sep=";").drop(columns="duration")
    d.columns = [c.replace(".", "_") for c in d.columns]
    return d.rename(columns={"y": "subscribed"})


def machines(n: int = 24_000, seed: int = 18) -> pd.DataFrame:
    """Invented machines with three known changes, to check the alarms.

    Row  8,000: the rule changes at once. Vibration no longer breaks the machines, heat does.
    Row 14,000 to 16,000: the rule changes slowly. Old machines become fragile.
    Row 20,000: the machines run under more load. The rule stays the same."""
    r = np.random.default_rng(seed)
    at = np.arange(n)
    load = r.normal(60, 12, n) + 18 * (at >= 20_000)
    heat, shake, age, oil = r.normal(70, 8, n), r.gamma(4, 1.2, n), r.uniform(0, 15, n), r.normal(3.2, 0.4, n)
    line = r.choice(["A", "B", "C"], n)
    z = lambda v, m, s: (v - m) / s  # noqa: E731
    first = 2.4 * z(shake, 4.8, 2.4) + 0.8 * z(oil, 3.2, 0.4)
    second = 2.4 * z(heat, 70, 8) + 0.8 * z(oil, 3.2, 0.4)
    third = 2.6 * z(age, 7.5, 4.3) - 1.2 * z(oil, 3.2, 0.4)
    slow = np.clip((at - 14_000) / 2_000, 0, 1)
    score = np.where(at < 8_000, first, np.where(r.random(n) < slow, third, second))
    fails = r.random(n) < 1 / (1 + np.exp(-(1.3 * score - 0.3)))
    return pd.DataFrame({"load": load.round(1), "temperature": heat.round(1), "vibration": shake.round(2), "age_years": age.round(1), "oil_pressure": oil.round(2), "line": line, "fails": np.where(fails, "yes", "no")})


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, t in (("electricity", electricity(sys.argv[1])), ("weather", weather(sys.argv[2])), ("deposits", deposits(sys.argv[3])), ("machines", machines())):
        t.to_parquet(OUT / f"{name}.parquet", index=False, compression="zstd")
        print(name, t.shape, t.iloc[:, -1].value_counts(normalize=True).round(3).to_dict())
