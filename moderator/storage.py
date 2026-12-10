import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI

from moderator.models import FlagRecord

app = FastAPI(title="storage")
lock = threading.Lock()
FLAGS_PATH = Path(os.getenv("DATA_DIR", "/data")) / "flags.jsonl"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/flags", response_model=FlagRecord, status_code=201)
def add_flag(rec: FlagRecord):
    rec.timestamp = rec.timestamp or datetime.now(timezone.utc)
    with lock, open(FLAGS_PATH, "a", encoding="utf-8") as f:
        f.write(rec.model_dump_json() + "\n")
        f.flush()
        os.fsync(f.fileno())  
    return rec


@app.get("/flags", response_model=list[FlagRecord])
def list_flags(user_id: str | None = None):
    if not FLAGS_PATH.exists():
        return []
    with lock:
        lines = FLAGS_PATH.read_text(encoding="utf-8").splitlines()
    recs = [FlagRecord(**json.loads(ln)) for ln in lines if ln.strip()]
    return [r for r in recs if r.user_id == user_id] if user_id else recs
