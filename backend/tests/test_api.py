import io
import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from streamops.api import app
from streamops.config import SAMPLES

H = {"X-StreamOps": "1"}


@pytest.fixture(scope="module")
def web():
    with TestClient(app, headers=H) as c:
        yield c


def guest(web) -> None:
    web.cookies.clear()
    assert web.post("/api/auth/guest").status_code == 201


def small(rows=3000):
    return pd.read_parquet(SAMPLES / "machines.parquet").iloc[6000 : 6000 + rows]


def upload(web, d, name="a.csv"):
    return web.post("/api/datasets", files={"file": (name, d.to_csv(index=False).encode())})


def make(web, d=None, **more) -> dict:
    up = upload(web, small() if d is None else d).json()
    r = web.post("/api/streams", json={"dataset_id": up["id"], "name": "Test", **up["setup"], "target": up["suggested"]["target"], "order": up["suggested"]["order"], "family": "line", **more})
    assert r.status_code == 201, r.text
    return r.json()


def wait(web, i, status="done", seconds=60):
    for _ in range(seconds * 20):
        x = web.get(f"/api/streams/{i}/live").json()
        if x["status"] == status:
            return x
        time.sleep(0.05)
    raise AssertionError(x["status"])


def test_a_whole_stream(web):
    guest(web)
    s = make(web)
    i = s["id"]
    assert s["status"] == "paused" and s["summary"]["steps"] > 50
    assert web.post(f"/api/streams/{i}/step").status_code == 204
    x = web.get(f"/api/streams/{i}/live").json()
    assert x["at"] == 1 and x["history"][0]["score"]["watch"]
    web.post(f"/api/streams/{i}/play", json={"speed": "max"})
    x = wait(web, i)
    assert x["at"] == x["steps"] == len(x["history"]) and [e for e in x["events"] if e["kind"] == "alarm"] and len(x["versions"]) > 1
    assert len(web.get(f"/api/streams/{i}/live?after={x['at']}").json()["history"]) == 1
    c = web.get(f"/api/streams/{i}/compare").json()
    assert set(c["ways"]) == {"frozen", "grow", "plan", "watch"} and c["ways"]["watch"]["low"] <= c["ways"]["watch"]["value"] <= c["ways"]["watch"]["high"]
    full = web.get(f"/api/streams/{i}").json()
    assert full["classes"] == ["no", "yes"] and full["when"] is None and full["summary"]["values"]
    r = web.get(f"/api/streams/{i}/rows?show_=wrong").json()
    assert r["rows"] and all(q["truth"] != q["guess"]["watch"] for q in r["rows"])
    newest = web.get(f"/api/streams/{i}/rows").json()["rows"][0]
    assert newest["row"] == 3000 and newest["values"]["vibration"] == pytest.approx(small().vibration.iloc[-1])
    p = pd.read_csv(io.StringIO(web.get(f"/api/streams/{i}/predictions.csv").text))
    assert len(p) == 3000 - s["setup"]["start"] and (p.watch == p["truth: fails"]).mean() == pytest.approx(full["summary"]["values"]["watch"])
    assert "alarm" in web.get(f"/api/streams/{i}/log.csv").text
    assert web.get("/api/notices").json()[0]["kind"] == "done"
    again = web.post(f"/api/streams/{i}/restart", json=s["setup"] | {"detector": "ph", "delay": 2}).json()
    assert again["setup"]["detector"] == "ph" and again["summary"]["at"] == 0
    assert web.delete(f"/api/streams/{i}").status_code == 204 and web.get(f"/api/streams/{i}").status_code == 404


def test_control_by_hand(web):
    guest(web)
    i = make(web)["id"]
    web.post(f"/api/streams/{i}/play", json={"speed": "fast"})
    wait(web, i, "playing")
    time.sleep(0.6)
    web.post(f"/api/streams/{i}/pause")
    x = wait(web, i, "paused")
    assert 0 < x["at"] < x["steps"]
    time.sleep(0.3)
    assert web.get(f"/api/streams/{i}/live").json()["at"] == x["at"]
    assert web.post(f"/api/streams/{i}/fault", json={"kind": "shift", "column": "line"}).status_code == 422
    assert web.post(f"/api/streams/{i}/fault", json={"kind": "shift", "column": "vibration", "size": 3, "length": 20}).status_code == 204
    web.post(f"/api/streams/{i}/step")
    x = web.get(f"/api/streams/{i}/live").json()
    assert x["history"][-1]["broken"] and x["touched"] and x["events"][-1]["kind"] in ("fault", "alarm", "new", "kept")
    assert web.delete(f"/api/streams/{i}/fault").status_code == 204
    assert "replaced" in web.post(f"/api/streams/{i}/retrain").json()
    assert web.post(f"/api/streams/{i}/back", json={"version": 1}).status_code == 204
    assert web.post(f"/api/streams/{i}/back", json={"version": 77}).status_code == 422
    web.post(f"/api/streams/{i}/serve", json={"way": "grow"})
    assert web.get(f"/api/streams/{i}/live").json()["serving"] == "grow"


def test_it_continues_after_a_restart_of_the_server(web):
    guest(web)
    i = make(web)["id"]
    for _ in range(3):
        web.post(f"/api/streams/{i}/step")
    from streamops import runner

    before = web.get(f"/api/streams/{i}/live").json()
    runner.RUNNERS.pop(i)
    assert web.get(f"/api/streams/{i}/live").json()["history"] == before["history"]


def test_rows_from_another_program(web):
    guest(web)
    i = make(web)["id"]
    key = {"Authorization": f"Bearer {web.post('/api/me/key').json()['key']}"}
    web.post(f"/api/streams/{i}/play", json={"speed": "max"})
    x = wait(web, i)
    more = pd.read_parquet(SAMPLES / "machines.parquet").iloc[9000:9100]
    ask = more.drop(columns="fails").to_dict("records")
    r = web.post(f"/api/v1/streams/{i}/rows", json={"rows": ask}, headers=key)
    assert r.status_code == 200, r.text
    got = r.json()["results"]
    assert len(got) == 100 and got[0]["prediction"] in ("yes", "no") and sum(got[0]["chances"].values()) == pytest.approx(1, abs=1e-3)
    a = web.post(f"/api/v1/streams/{i}/answers", json={"answers": {q["id"]: v for q, v in zip(got, more.fails)}}, headers=key).json()
    size = web.get(f"/api/streams/{i}").json()["setup"]["batch"]
    assert a == {"accepted": 100, "batches": 100 // size}
    y = web.get(f"/api/streams/{i}/live").json()
    assert y["at"] == x["at"] + 100 // size and y["history"][-1]["score"] and y["arrived"] == 3000 + 100 // size * size
    assert web.get(f"/api/streams/{i}/rows").json()["rows"][0]["row"] == y["arrived"]
    assert web.post(f"/api/v1/streams/{i}/rows", json={"rows": [{"load": 1}]}, headers=key).status_code == 422
    assert web.post(f"/api/v1/streams/{i}/answers", json={"answers": {"1": "maybe"}}, headers=key).status_code == 422
    assert web.post(f"/api/v1/streams/{i}/rows", json={"rows": ask}).status_code == 401


def test_clear_messages_for_bad_files(web):
    guest(web)
    for raw in (b"", b"\x00\x01\x02" * 50, b"a,a\n1,2\n"):
        assert web.post("/api/datasets", files={"file": ("x.csv", raw)}).status_code == 422
    assert "300" in upload(web, small(100)).json()["detail"]
    up = upload(web, small()).json()
    base = {"dataset_id": up["id"], "name": "x", **up["setup"], "target": "fails"}
    assert "do not fit" in web.post("/api/streams", json=base | {"start": 2990}).json()["detail"]
    assert web.post("/api/streams", json=base | {"target": "nope"}).status_code == 422
    assert web.post("/api/streams", json=base | {"order": "fails"}).status_code == 422
    assert web.get("/api/streams").json() == []


def test_dates_and_semicolons(web):
    guest(web)
    r = np.random.default_rng(0)
    n = 700
    v = r.normal(size=n)
    d = pd.DataFrame({"Datum": pd.date_range("2025-01-01", periods=n, freq="h").strftime("%Y-%m-%d %H:%M"), "Größe, cm": v.round(3), "Ort": r.choice(["Köln", "=1+1"], n), "Ergebnis": np.where(v + r.normal(0, 0.3, n) > 0, "gut", "schlecht")})
    up = web.post("/api/datasets", files={"file": ("a.csv", d.to_csv(index=False, sep=";").encode("cp1252"))}).json()
    assert up["suggested"]["order"] == "Datum"
    s = web.post("/api/streams", json={"dataset_id": up["id"], "name": "x", **up["setup"], "target": "Ergebnis", "order": "Datum"}).json()
    assert web.get(f"/api/streams/{s['id']}").json()["when"][0].startswith("2025-01-0")


def test_accounts_and_privacy(web):
    guest(web)
    i = make(web)["id"]
    assert web.post("/api/auth/register", json={"name": " Saad ", "email": "A@b.com", "password": "long enough"}).json()["user"]["name"] == "Saad"
    assert len(web.get("/api/streams").json()) == 1  # a guest keeps the work
    guest(web)
    for path in (f"/api/streams/{i}", f"/api/streams/{i}/live", f"/api/streams/{i}/rows", f"/api/streams/{i}/predictions.csv"):
        assert web.get(path).status_code == 404
    web.cookies.clear()
    assert web.get("/api/streams").status_code == 401
    assert web.post("/api/auth/login", json={"email": "a@b.com", "password": "wrong"}).status_code == 401
    assert web.post("/api/auth/login", json={"email": "a@b.com", "password": "long enough"}).status_code == 200
    assert web.post("/api/streams", headers={"X-StreamOps": "0"}).status_code == 403
    assert web.post("/api/me/delete", json={"password": "long enough"}).status_code == 204
    assert web.get("/api/me").json() == {"user": None}


def test_bench_route(web):
    guest(web)
    b = web.post("/api/bench", json={"before": 0.1, "after": 0.4}).json()
    assert b["detectors"]["adwin"]["found"] == 1
    assert web.post("/api/bench", json={"before": 0.4, "after": 0.3}).status_code == 422
