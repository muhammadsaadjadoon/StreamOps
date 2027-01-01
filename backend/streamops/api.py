"""HTTP API and hosting for the web app."""

from __future__ import annotations

import base64
import binascii
import re
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select, update

from . import __version__, runner
from .config import FRONTEND_DIST, MAX_UPLOAD_MB, SAMPLES
from .db import Dataset, Login, Notice, Stream, User
from .engine.data import DataError, describe, read_table, show, tidy
from .engine.detect import bench as run_bench
from .engine.measure import compare
from .engine.stream import WAYS
from .security import Db, KeyUser, Me, check_password, cleared, failed, hash_password, new_key, optional_user, same_site, sign_in, sign_out, slow_down

SAMPLE_INFO = {
    "electricity": {"title": "Electricity", "about": "Will the price go up or down?", "text": "Power market of New South Wales, every half hour for 944 days.", "rows": 45_312, "source": "Real, 1996 to 1998"},
    "deposits": {"title": "Deposits", "about": "Will the customer open a deposit?", "text": "Phone calls of a bank, in order of date. The financial crisis is inside.", "rows": 41_188, "source": "Real, 2008 to 2010, UCI"},
    "weather": {"title": "Weather", "about": "Will it rain?", "text": "Fifty years of measurements at one airfield in Nebraska.", "rows": 18_159, "source": "Real, 1949 to 1999, NOAA"},
    "machines": {"title": "Machines", "about": "Will the machine fail?", "text": "Three changes at known places, to check if the alarms are right.", "rows": 24_000, "source": "Invented"},
}  # fmt: skip
Sample = Literal["electricity", "deposits", "weather", "machines"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    runner.tidy_up()
    yield
    runner.close()


app = FastAPI(title="StreamOps API", version=__version__, lifespan=lifespan, dependencies=[Depends(same_site)])


@app.exception_handler(DataError)
def data_error(_: Request, e: DataError) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, 422)


# Accounts ------------------------------------------------------------------

Name = Annotated[str, Field(min_length=1, max_length=80)]
Password = Annotated[str, Field(min_length=8, max_length=200)]


class Clean(BaseModel):
    @field_validator("name", "role", mode="before", check_fields=False)
    @classmethod
    def trim(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


class Register(Clean):
    name: Name
    email: EmailStr
    password: Password


class SignIn(BaseModel):
    email: Annotated[str, Field(max_length=254)]
    password: Annotated[str, Field(max_length=200)]


class ProfileChange(Clean):
    name: Name | None = None
    role: Annotated[str, Field(max_length=80)] | None = None
    avatar: Annotated[str, Field(max_length=700_000)] | None = None


class PasswordChange(BaseModel):
    current: Annotated[str, Field(max_length=200)]
    new: Password


class Confirm(BaseModel):
    password: Annotated[str, Field(max_length=200)] = ""


def me_view(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "avatar": u.avatar, "guest": u.is_guest, "key": u.key_end, "since": u.created.isoformat() + "Z"}


@app.get("/api/me")
def me(user: Annotated[User | None, Depends(optional_user)]) -> dict:
    return {"user": me_view(user) if user else None}


@app.post("/api/auth/register", status_code=201)
def register(body: Register, response: Response, db: Db, user: Annotated[User | None, Depends(optional_user)]) -> dict:
    """Create an account. A guest keeps their work: the guest becomes the account."""
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    if user and user.is_guest:
        user.name, user.email, user.password, user.is_guest = body.name, email, hash_password(body.password), False
        db.commit()
        return {"user": me_view(user)}
    user = User(name=body.name, email=email, password=hash_password(body.password))
    db.add(user)
    db.commit()
    sign_in(db, user, response)
    return {"user": me_view(user)}


@app.post("/api/auth/login")
def login(body: SignIn, response: Response, db: Db) -> dict:
    email = body.email.strip().lower()
    slow_down(email)
    user = db.scalar(select(User).where(User.email == email))
    if not check_password(body.password, user.password if user else None):
        failed(email)
        raise HTTPException(401, "Email or password is not correct.")
    cleared(email)
    sign_in(db, user, response)
    return {"user": me_view(user)}


@app.post("/api/auth/guest", status_code=201)
def guest(response: Response, db: Db) -> dict:
    user = User(name="Guest", is_guest=True)
    db.add(user)
    db.commit()
    sign_in(db, user, response)
    return {"user": me_view(user)}


@app.post("/api/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Db) -> None:
    sign_out(db, request, response)


@app.patch("/api/me")
def change_profile(body: ProfileChange, user: Me, db: Db) -> dict:
    if body.name is not None:
        user.name = body.name
    if body.role is not None:
        user.role = body.role
    if body.avatar is not None:
        user.avatar = _picture(body.avatar) if body.avatar else None
    db.commit()
    return {"user": me_view(user)}


def _picture(url: str) -> str:
    m = re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)", url)
    try:
        raw = base64.b64decode(m[2], validate=True) if m else b""
    except binascii.Error:
        raw = b""
    start = {b"\x89PNG": "png", b"\xff\xd8\xff": "jpeg", b"RIFF": "webp"}
    if not m or not any(raw.startswith(k) and v == m[1] for k, v in start.items()):
        raise HTTPException(422, "Choose a PNG, JPG or WebP picture.")
    return url


@app.post("/api/me/password", status_code=204)
def change_password(body: PasswordChange, user: Me, db: Db, request: Request, response: Response) -> None:
    """Change the password and sign out every other device."""
    key = f"password:{user.id}"
    slow_down(key)
    if not check_password(body.current, user.password):
        failed(key)
        raise HTTPException(422, "The current password is not correct.")
    user.password = hash_password(body.new)
    db.query(Login).filter(Login.user_id == user.id).delete()
    db.commit()
    sign_in(db, user, response)


@app.post("/api/me/delete", status_code=204)
def delete_account(body: Confirm, user: Me, db: Db, response: Response) -> None:
    key = f"password:{user.id}"
    slow_down(key)
    if not user.is_guest and not check_password(body.password, user.password):
        failed(key)
        raise HTTPException(422, "The password is not correct.")
    for d in db.scalars(select(Dataset.id).where(Dataset.user_id == user.id)):
        runner.drop_dataset(d)
    for p in db.scalars(select(Stream.id).where(Stream.user_id == user.id)):
        runner.forget(p)
    db.delete(user)
    db.commit()
    response.delete_cookie("streamops_session", path="/")


@app.post("/api/me/key")
def make_key(user: Me, db: Db) -> dict:
    """The key is shown once. Only its hash is stored, and an older key stops working."""
    key, user.key_hash = new_key()
    user.key_end = key[-4:]
    db.commit()
    return {"key": key, "user": me_view(user)}


@app.delete("/api/me/key")
def drop_key(user: Me, db: Db) -> dict:
    user.key_hash = user.key_end = None
    db.commit()
    return {"user": me_view(user)}


# Data ----------------------------------------------------------------------


def _upload(file: UploadFile) -> tuple[str, bytes]:
    raw = file.file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(raw) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {MAX_UPLOAD_MB} MB. Keep the newest rows.")
    return Path(file.filename or "data.csv").name[:200], raw


def _store(db: Db, user: User, name: str, d: pd.DataFrame) -> dict:
    if len(d) < 300:
        raise DataError(f"The file has {len(d)} rows. At least 300 are needed.")
    info = describe(d)
    row = Dataset(id=runner.new_id(), user_id=user.id, name=name, rows=len(d), info=info)
    d.to_parquet(runner.file_of(row.id), index=False)
    db.add(row)
    db.commit()
    return {"id": row.id, "name": row.name, **info}


@app.get("/api/samples")
def samples() -> list[dict]:
    return [{"id": k, **v} for k, v in SAMPLE_INFO.items()]


@app.post("/api/datasets/sample/{name}", status_code=201)
def use_sample(name: Sample, user: Me, db: Db) -> dict:
    return _store(db, user, f"{name}.parquet", tidy(pd.read_parquet(SAMPLES / f"{name}.parquet")))


@app.post("/api/datasets", status_code=201)
def upload(file: Annotated[UploadFile, File()], user: Me, db: Db) -> dict:
    name, raw = _upload(file)
    return _store(db, user, name, read_table(name, raw))


# Streams -------------------------------------------------------------------


class Setup(BaseModel):
    target: str
    order: str | None = None
    leave: Annotated[list[str], Field(max_length=3000)] = []
    family: Literal["trees", "line"] = "trees"
    score: Literal["right", "fair"] = "right"
    detector: Literal["adwin", "ddm", "ph", "limit", "inputs"] = "adwin"
    level: Literal["calm", "normal", "eager"] = "normal"
    start: Annotated[int, Field(ge=50, le=100_000)]
    batch: Annotated[int, Field(ge=5, le=10_000)]
    window: Annotated[int, Field(ge=50, le=100_000)]
    every: Annotated[int, Field(ge=1, le=1000)] = 10
    delay: Annotated[int, Field(ge=0, le=100)] = 0


class NewStream(Setup, Clean):
    dataset_id: str
    name: Annotated[str, Field(min_length=1, max_length=120)]


class Rename(Clean):
    name: Annotated[str, Field(min_length=1, max_length=120)]


def _own(db: Db, user: User, stream_id: str) -> Stream:
    s = db.get(Stream, stream_id)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "This stream does not exist.")
    return s


def _card(s: Stream, file: str) -> dict:
    r = runner.RUNNERS.get(s.id)
    live = r.summary() if r and r.playing else s.summary
    return {"id": s.id, "name": s.name, "file": file, "status": r.status if r and s.status != "failed" else s.status, "problem": s.problem, "summary": live, "target": s.setup["target"], "created": s.created.isoformat() + "Z"}


def _one(db: Db, s: Stream) -> dict:
    return _card(s, db.get(Dataset, s.dataset_id).name) | {"setup": s.setup}


def _sizes(rows: int, b: Setup) -> None:
    if b.start + 10 * b.batch > rows:
        raise DataError(f"The file has {rows:,} rows. {b.start:,} to start with and ten batches of {b.batch:,} do not fit. Make them smaller.")
    if (rows - b.start) / b.batch > 2000:
        raise DataError("That would be more than 2,000 batches. Make the batches larger.")
    if b.window < 2 * b.batch:
        raise DataError("The window must hold at least two batches.")


@app.post("/api/streams", status_code=201)
def new_stream(body: NewStream, user: Me, db: Db) -> dict:
    d = db.get(Dataset, body.dataset_id)
    if not d or d.user_id != user.id:
        raise HTTPException(404, "Upload the file again. It is no longer here.")
    _sizes(d.rows, body)
    s = Stream(id=runner.new_id(), user_id=user.id, dataset_id=d.id, name=body.name, setup=body.model_dump(exclude={"dataset_id", "name"}))
    db.add(s)
    db.commit()
    try:
        runner.runner(s)  # trains the first models, so problems are reported at once
    except DataError:
        db.delete(s)
        db.commit()
        raise
    db.refresh(s)
    return _one(db, s)


def _all(db: Db, user: User) -> list[dict]:
    found = db.execute(select(Stream, Dataset.name).join(Dataset, Dataset.id == Stream.dataset_id).where(Stream.user_id == user.id).order_by(Stream.created.desc())).all()
    return [_card(s, f) for s, f in found]


@app.get("/api/streams")
def streams(user: Me, db: Db) -> list[dict]:
    return _all(db, user)


@app.get("/api/streams/{stream_id}")
def one_stream(stream_id: str, user: Me, db: Db) -> dict:
    """Everything about a stream that does not change with every batch."""
    s = _own(db, user, stream_id)
    d = db.get(Dataset, s.dataset_id)
    r = runner.runner(s)
    e, t = r.engine, r.table
    when = [t.when[min(s.setup["start"] + i * s.setup["batch"], len(t.when) - 1)] for i in range(e.steps + 1)] if t.when else None
    return _one(db, s) | {
        "columns": [{"name": c, "kind": "text" if c in e.texts else "number"} for c in t.X], "all_columns": [c["name"] for c in d.info["columns"]], "classes": e.classes, "rows": e.total, "steps": e.steps, "when": when, "notes": t.notes, "span": e.span,
    }  # fmt: skip


@app.patch("/api/streams/{stream_id}")
def rename_stream(stream_id: str, body: Rename, user: Me, db: Db) -> dict:
    s = _own(db, user, stream_id)
    s.name = body.name
    db.commit()
    return _one(db, s)


@app.delete("/api/streams/{stream_id}", status_code=204)
def delete_stream(stream_id: str, user: Me, db: Db) -> None:
    s = _own(db, user, stream_id)
    dataset_id = s.dataset_id
    runner.forget(stream_id)
    db.delete(s)
    db.flush()
    if not db.scalar(select(func.count()).select_from(Stream).where(Stream.dataset_id == dataset_id)):
        db.delete(db.get(Dataset, dataset_id))
        runner.drop_dataset(dataset_id)
    db.commit()


@app.post("/api/streams/{stream_id}/copy", status_code=201)
def copy_stream(stream_id: str, body: Setup, user: Me, db: Db) -> dict:
    """The same rows with other settings, as a second stream."""
    s = _own(db, user, stream_id)
    return new_stream(NewStream(**body.model_dump(), dataset_id=s.dataset_id, name=f"{s.name[:112]} (copy)"), user, db)


# Live ----------------------------------------------------------------------


@app.get("/api/streams/{stream_id}/live")
def live(stream_id: str, user: Me, db: Db, after: int = 0) -> dict:
    """What happened since batch ``after``. Batches whose answers arrived late are sent again."""
    s = _own(db, user, stream_id)
    r = runner.runner(s)
    with r.lock:
        e = r.engine
        first = max(0, min(after, len(e.history)) - s.setup["delay"] - 1)
        return {
            "status": "failed" if s.status == "failed" else r.status, "problem": s.problem, "speed": r.speed, "at": e.at, "steps": e.steps, "arrived": e.arrived, "history": [dict(h) for h in e.history[first:]], "events": [dict(x) for x in e.events],
            "versions": [dict(v) | {"kept": v["version"] in e.old} for v in e.versions], "faults": [dict(f) for f in e.faults], "cost": {w: dict(c) for w, c in e.cost.items()}, "serving": e.serving, "touched": e.touched, "open": bool(e.open),
            "inbox": {"waiting": sum(q["y"] is None for q in e.inbox.values()), "answered": sum(q["y"] is not None for q in e.inbox.values()), "sent": e.sent},
        }  # fmt: skip


class Play(BaseModel):
    speed: Literal["slow", "normal", "fast", "max"] = "normal"


@app.post("/api/streams/{stream_id}/play", status_code=204)
def play(stream_id: str, body: Play, user: Me, db: Db) -> None:
    s = _own(db, user, stream_id)
    r = runner.runner(s)
    if not r.playing and sum(x.playing for x in list(runner.RUNNERS.values())) >= runner.MAX_PLAYING:
        raise HTTPException(409, f"{runner.MAX_PLAYING} streams are already playing. Pause one of them first.")
    r.play(body.speed)


@app.post("/api/streams/{stream_id}/pause", status_code=204)
def pause(stream_id: str, user: Me, db: Db) -> None:
    runner.runner(_own(db, user, stream_id)).pause()


@app.post("/api/streams/{stream_id}/step", status_code=204)
def step(stream_id: str, user: Me, db: Db) -> None:
    r = runner.runner(_own(db, user, stream_id))
    if not r.playing:
        r.step()
        r.save()
        r._mark(r.status)


@app.post("/api/streams/{stream_id}/restart")
def restart(stream_id: str, user: Me, db: Db, body: Setup | None = None) -> dict:
    """Back to the first row, if wanted with other settings."""
    s = _own(db, user, stream_id)
    if body:
        _sizes(db.get(Dataset, s.dataset_id).rows, body)
        new = body.model_dump()
        runner.open_table(s.dataset_id, new)
        s.setup = new
    s.status, s.problem = "paused", ""
    db.commit()
    runner.restart(s)
    db.refresh(s)
    return _one(db, s)


class Fault(BaseModel):
    kind: Literal["shift", "empty", "turn"]
    column: str | None = None
    size: Annotated[float, Field(ge=-10, le=10)] = 2
    length: Annotated[int, Field(ge=1, le=2000)] = 30


@app.post("/api/streams/{stream_id}/fault", status_code=204)
def fault(stream_id: str, body: Fault, user: Me, db: Db) -> None:
    """Breaks the coming rows on purpose, to see if anybody notices."""
    r = runner.runner(_own(db, user, stream_id))
    with r.lock:
        r.engine.fault(body.kind, body.column, body.size, body.length, r.table.X)
    r.save()


@app.delete("/api/streams/{stream_id}/fault", status_code=204)
def mend(stream_id: str, user: Me, db: Db) -> None:
    r = runner.runner(_own(db, user, stream_id))
    with r.lock:
        r.engine.mend()
    r.save()


@app.post("/api/streams/{stream_id}/retrain")
def retrain(stream_id: str, user: Me, db: Db) -> dict:
    r = runner.runner(_own(db, user, stream_id))
    with r.lock:
        good = r.engine.retrain()
    r.save()
    return {"replaced": good, "version": len(r.engine.versions)}


class Back(BaseModel):
    version: int


@app.post("/api/streams/{stream_id}/back", status_code=204)
def back(stream_id: str, body: Back, user: Me, db: Db) -> None:
    r = runner.runner(_own(db, user, stream_id))
    with r.lock:
        r.engine.back(body.version)
    r.save()


class Serve(BaseModel):
    way: Literal["frozen", "grow", "plan", "watch"]


@app.post("/api/streams/{stream_id}/serve", status_code=204)
def serve(stream_id: str, body: Serve, user: Me, db: Db) -> None:
    """Which of the four models answers the API."""
    r = runner.runner(_own(db, user, stream_id))
    r.engine.serving = body.way
    r.save()


@app.get("/api/streams/{stream_id}/compare")
def compared(stream_id: str, user: Me, db: Db) -> dict:
    r = runner.runner(_own(db, user, stream_id))
    with r.lock:
        history = list(r.engine.history)
    return compare(history, r.engine.k, r.engine.fair, list(WAYS))


def _rows(r: runner.Runner, at: np.ndarray) -> pd.DataFrame:
    """The values of some rows, from the file or from another program."""
    e, n = r.engine, r.engine.total
    parts = [r.table.X.iloc[at[at < n]]]
    if e.extra and (at >= n).any():
        parts.append(pd.concat(e.extra, ignore_index=True).iloc[at[at >= n] - n])
    return pd.concat(parts, ignore_index=True)


@app.get("/api/streams/{stream_id}/rows")
def rows(stream_id: str, user: Me, db: Db, show_: Literal["all", "wrong"] = "all", skip: int = 0, take: int = 20) -> dict:
    """The newest predictions first."""
    r = runner.runner(_own(db, user, stream_id))
    with r.lock:
        e = r.engine
        guess, truth = {w: np.array(e.guesses[w], int) for w in WAYS}, np.array(e.truth, int)
        known = np.zeros(len(truth), bool)
        for h in e.history:
            known[h["rows"][0] - r.setup["start"] : h["rows"][1] - r.setup["start"]] = h["score"] is not None
        pick = np.flatnonzero(known & (guess[e.serving] != truth)) if show_ == "wrong" else np.arange(len(truth))
        total, pick = len(pick), pick[::-1][max(0, skip) :][: min(max(1, take), 100)]
        d = _rows(r, np.sort(pick + r.setup["start"])).iloc[::-1]
        out = []
        for i, v in zip(pick, d.to_dict("records")):
            row = int(i) + r.setup["start"]
            out.append({
                "row": row + 1, "when": r.table.when[row] if r.table.when and row < e.total else None, "guess": {w: e.classes[guess[w][i]] for w in WAYS}, "truth": e.classes[truth[i]] if known[i] else None,
                "values": {c: None if pd.isna(x) else x for c, x in v.items()},
            })  # fmt: skip
        return {"total": total, "serving": e.serving, "rows": out}


def _file(text: str, name: str, kind: str) -> PlainTextResponse:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_") or "file"
    return PlainTextResponse(text, media_type=kind, headers={"Content-Disposition": f'attachment; filename="{safe}"'})


def _safe_cell(v: object) -> object:
    """Text that starts like a formula would be run by Excel. Negative numbers stay as they are."""
    return "'" + v if isinstance(v, str) and v[:1] in "=+-@" and not re.fullmatch(r"[-+]?[0-9.]+(e[-+]?[0-9]+)?", v, re.I) else v


@app.get("/api/streams/{stream_id}/predictions.csv")
def predictions_csv(stream_id: str, user: Me, db: Db) -> PlainTextResponse:
    """Every prediction of every way, next to the truth."""
    s = _own(db, user, stream_id)
    r = runner.runner(s)
    with r.lock:
        e, n = r.engine, len(r.engine.truth)
        at = np.arange(n) + s.setup["start"]
        name = np.array(e.classes, object)
        d = pd.DataFrame({"row": at + 1} | ({"time": [r.table.when[i] if i < e.total else "" for i in at]} if r.table.when else {}) | {f"truth: {s.setup['target']}": name[np.array(e.truth, int)]} | {w: name[np.array(e.guesses[w], int)] for w in WAYS}) if n else pd.DataFrame({"row": []})
    return _file(d.map(_safe_cell).to_csv(index=False), f"{s.name}_predictions.csv", "text/csv; charset=utf-8")


@app.get("/api/streams/{stream_id}/log.csv")
def log_csv(stream_id: str, user: Me, db: Db) -> PlainTextResponse:
    """Alarms, new versions and everything done by hand."""
    s = _own(db, user, stream_id)
    d = pd.DataFrame([{k: e.get(k) for k in ("id", "row", "kind", "text", "since", "before", "after", "version", "by")} for e in runner.runner(s).engine.events], columns=["id", "row", "kind", "text", "since", "before", "after", "version", "by"])
    return _file(d.map(_safe_cell).to_csv(index=False), f"{s.name}_log.csv", "text/csv; charset=utf-8")


# Other programs --------------------------------------------------------------


class Rows(BaseModel):
    rows: Annotated[list[dict[str, str | float | bool | None]], Field(min_length=1, max_length=2000)]


class Answers(BaseModel):
    answers: Annotated[dict[int, str | float | bool], Field(min_length=1, max_length=20_000)]


def _class(r: runner.Runner, v: object) -> int | None:
    if v is None or v != v:
        return None
    if r.table.cut is not None:
        try:
            return int(float(v) > r.table.cut)
        except (TypeError, ValueError):
            raise DataError(f"The answer “{v}” is not a number.") from None
    t = show(float(v) if isinstance(v, int | float) and not isinstance(v, bool) else v)
    if t not in r.engine.classes:
        raise DataError(f"The answer “{t}” is not known. Use one of: {', '.join(r.engine.classes)}.")
    return r.engine.classes.index(t)


@app.post("/api/v1/streams/{stream_id}/rows")
def send_rows(stream_id: str, body: Rows, user: KeyUser, db: Db) -> dict:
    """Send new rows and get predictions back. A row may already hold its answer."""
    r = runner.runner(_own(db, user, stream_id))
    d = tidy(pd.DataFrame(body.rows))
    if len(d) != len(body.rows):
        raise DataError("A row is empty.")
    gone = [c for c in r.table.X if c not in d]
    if gone:
        raise DataError(f"The column “{gone[0]}” is missing.")
    y = [_class(r, v) for v in d[r.setup["target"]]] if r.setup["target"] in d else [None] * len(d)
    X = d[list(r.table.X.columns)].copy()
    for c in X:
        X[c] = X[c].map(show, na_action="ignore").astype(object) if c in r.engine.texts else pd.to_numeric(X[c], errors="coerce")
    with r.lock:
        out = r.engine.receive(X, y)
        batches = r.engine.digest()
    r.save()
    return {"results": out, "batches": batches}


@app.post("/api/v1/streams/{stream_id}/answers")
def send_answers(stream_id: str, body: Answers, user: KeyUser, db: Db) -> dict:
    """The true outcomes of rows that were sent before. Full batches are scored and learned from at once."""
    r = runner.runner(_own(db, user, stream_id))
    known = {i: _class(r, v) for i, v in body.answers.items()}
    with r.lock:
        n = r.engine.answer({i: v for i, v in known.items() if v is not None})
        batches = r.engine.digest()
    r.save()
    return {"accepted": n, "batches": batches}


# Test of the detectors -----------------------------------------------------


class Bench(BaseModel):
    before: Annotated[float, Field(ge=0.01, le=0.6)] = 0.2
    after: Annotated[float, Field(ge=0.02, le=0.9)] = 0.3
    slow: Annotated[int, Field(ge=0, le=3000)] = 0
    level: Literal["calm", "normal", "eager"] = "normal"


@lru_cache(maxsize=200)
def _bench(before: float, after: float, slow: int, level: str) -> dict:
    return run_bench(before, after, slow, level, runs=100)


@app.post("/api/bench")
def bench(body: Bench, _: Me) -> dict:
    if body.after <= body.before:
        raise HTTPException(422, "The error after the change must be higher than before.")
    return _bench(round(body.before, 2), round(body.after, 2), body.slow, body.level)


# Dashboard and notices -----------------------------------------------------


@app.get("/api/overview")
def overview(user: Me, db: Db) -> dict:
    notes = db.execute(select(Notice, Stream.name).join(Stream, Stream.id == Notice.stream_id).where(Notice.user_id == user.id, Notice.kind == "alarm").order_by(Notice.id.desc()).limit(6)).all()
    return {"streams": _all(db, user), "alarms": [_notice(n, name) for n, name in notes]}


@app.get("/api/notices")
def notices(user: Me, db: Db) -> list[dict]:
    q = select(Notice, Stream.name).outerjoin(Stream, Stream.id == Notice.stream_id).where(Notice.user_id == user.id).order_by(Notice.id.desc()).limit(30)
    return [_notice(n, name) for n, name in db.execute(q)]


def _notice(n: Notice, name: str | None) -> dict:
    return {"id": n.id, "stream_id": n.stream_id, "stream": name, "kind": n.kind, "text": n.text, "seen": n.seen, "created": n.created.isoformat() + "Z"}


@app.post("/api/notices/seen", status_code=204)
def seen(user: Me, db: Db) -> None:
    db.execute(update(Notice).where(Notice.user_id == user.id).values(seen=True))
    db.commit()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def no_such_api(path: str) -> None:
    raise HTTPException(404, "Not found")


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str) -> FileResponse:
        """Unknown paths open the app, so page links work."""
        f = (FRONTEND_DIST / path).resolve()
        inside = f.is_file() and FRONTEND_DIST.resolve() in f.parents
        return FileResponse(f if inside else FRONTEND_DIST / "index.html")
