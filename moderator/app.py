import logging
import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from moderator.models import ModerationRequest, ModerationResult

log = logging.getLogger("uvicorn.error")

MODERATOR_URL = os.getenv("MODERATOR_URL", "http://moderator-api")
BAN_THRESHOLD = int(os.getenv("BAN_THRESHOLD", "3"))
DB_PATH = Path(os.getenv("DATA_DIR", "/data")) / "app.db"
PAGE = Path(__file__).parent / "app.html"

QUESTIONS = [
    "What's the best thing that happened to you this week?",
    "What's a hobby you'd love to pick up?",
    "If you could travel anywhere tomorrow, where would you go?",
    "What's your favorite meal to cook?",
    "What's a movie you could watch over and over?",
    "What's one skill everyone should learn?",
    "What does your perfect weekend look like?",
    "What's the best advice you've ever gotten?",
    "What's something that always makes you laugh?",
    "What's your dream job?",
]

client = httpx.AsyncClient(timeout=3, transport=httpx.AsyncHTTPTransport(retries=4))


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        with conn:  # commits on success, rolls back on error
            yield conn
    finally:
        conn.close()


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS questions (id INTEGER PRIMARY KEY, text TEXT NOT NULL)")
        conn.execute("""CREATE TABLE IF NOT EXISTS answers (
            id INTEGER PRIMARY KEY, question_id INTEGER NOT NULL REFERENCES questions(id),
            user_id TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL)""")
        if conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 0:
            conn.executemany("INSERT INTO questions (text) VALUES (?)", [(q,) for q in QUESTIONS])


@asynccontextmanager
async def lifespan(_):
    init_db()
    yield


app = FastAPI(title="app", lifespan=lifespan)


def moderator_headers():
    return {"X-API-Key": os.getenv("API_KEY", "")}


async def strike_count(user_id):
    r = await client.get(f"{MODERATOR_URL}/flags", params={"user_id": user_id},
                         headers=moderator_headers())
    r.raise_for_status()
    return len(r.json())


class AnswerIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=30)
    question_id: int
    text: str = Field(max_length=500)


@app.get("/")
def page():
    return FileResponse(PAGE)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/question")
def question(exclude: int | None = None):
    with db() as conn:
        row = conn.execute("SELECT id, text FROM questions WHERE id != ? ORDER BY RANDOM() LIMIT 1",
                           (exclude or -1,)).fetchone()
    return dict(row)


@app.get("/api/answers")
def answers(question_id: int):
    with db() as conn:
        rows = conn.execute("SELECT user_id, text, created_at FROM answers WHERE question_id = ? "
                            "ORDER BY id DESC LIMIT 50", (question_id,)).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/status")
async def status(user_id: str):
    try:
        strikes = await strike_count(user_id)
    except httpx.HTTPError as e:
        log.error("moderator failure: %r", e)
        raise HTTPException(status_code=503, detail="The moderator is unavailable. Try again shortly.")
    return {"strikes": strikes, "strikes_left": max(0, BAN_THRESHOLD - strikes),
            "banned": strikes >= BAN_THRESHOLD}


@app.post("/api/answers")
async def submit(ans: AnswerIn):
    text = ans.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Your answer is empty.")

    with db() as conn:
        if not conn.execute("SELECT 1 FROM questions WHERE id = ?", (ans.question_id,)).fetchone():
            raise HTTPException(status_code=404, detail="That question doesn't exist.")

    try:
        strikes = await strike_count(ans.user_id)
        if strikes >= BAN_THRESHOLD:
            raise HTTPException(status_code=403, detail="You've been banned for repeated violations.")

        req = ModerationRequest(text=text, user_id=ans.user_id, question_id=str(ans.question_id))
        r = await client.post(f"{MODERATOR_URL}/moderate", json=req.model_dump(),
                              headers=moderator_headers())
        r.raise_for_status()
        result = ModerationResult(**r.json())
    except httpx.HTTPError as e:
        log.error("moderator failure: %r", e)
        raise HTTPException(status_code=503, detail="The moderator is unavailable. Try again shortly.")

    if result.decision == "allow":
        with db() as conn:
            conn.execute("INSERT INTO answers (question_id, user_id, text, created_at) VALUES (?, ?, ?, ?)",
                         (ans.question_id, ans.user_id, text, datetime.now(timezone.utc).isoformat()))
        log.info("user=%s published answer to q%s", ans.user_id, ans.question_id)
        return {"status": "published"}

    strikes += 1
    log.info("user=%s flagged matched=%s strikes=%s", ans.user_id, result.matched, strikes)
    return {"status": "flagged", "matched": result.matched,
            "strikes_left": max(0, BAN_THRESHOLD - strikes), "banned": strikes >= BAN_THRESHOLD}
