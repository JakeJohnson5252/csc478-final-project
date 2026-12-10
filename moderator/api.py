import logging
import os

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException

from moderator.models import (
    ClassifyResult,
    FlagRecord,
    ModerationRequest,
    ModerationResult,
    PreprocessResult,
)

log = logging.getLogger("uvicorn.error")

PREPROCESS_URL = os.getenv("PREPROCESS_URL", "http://preprocess")
CLASSIFY_URL = os.getenv("CLASSIFY_URL", "http://classify")
STORAGE_URL = os.getenv("STORAGE_URL", "http://storage")

# retries only covers failed connections (e.g. storage pod restarting), so a flag is never stored twice
client = httpx.AsyncClient(timeout=3, transport=httpx.AsyncHTTPTransport(retries=4))

app = FastAPI(title="moderator-api")


def require_key(x_api_key: str | None = Header(default=None)):
    if not x_api_key or x_api_key != os.getenv("API_KEY"):
        raise HTTPException(status_code=401, detail="invalid or missing API key")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/moderate", response_model=ModerationResult, dependencies=[Depends(require_key)])
async def moderate(req: ModerationRequest):
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="message is empty")

    try:
        r = await client.post(f"{PREPROCESS_URL}/preprocess", json={"text": req.text})
        r.raise_for_status()
        pre = PreprocessResult(**r.json())

        r = await client.post(f"{CLASSIFY_URL}/classify", json=pre.model_dump())
        r.raise_for_status()
        matched = ClassifyResult(**r.json()).matched

        if matched:
            flag = FlagRecord(text=req.text, matched=matched,
                              user_id=req.user_id, question_id=req.question_id)
            r = await client.post(f"{STORAGE_URL}/flags", json=flag.model_dump(mode="json"))
            r.raise_for_status()
    except httpx.HTTPError as e:
        log.error("downstream failure: %r", e)
        raise HTTPException(status_code=503, detail="moderation pipeline unavailable")

    decision = "flag" if matched else "allow"
    log.info("user=%s decision=%s matched=%s", req.user_id, decision, matched)
    return ModerationResult(decision=decision, matched=matched)


@app.get("/flags", response_model=list[FlagRecord], dependencies=[Depends(require_key)])
async def flags(user_id: str | None = None):
    try:
        params = {"user_id": user_id} if user_id else None
        r = await client.get(f"{STORAGE_URL}/flags", params=params)
        r.raise_for_status()
    except httpx.HTTPError as e:
        log.error("storage failure: %r", e)
        raise HTTPException(status_code=503, detail="storage unavailable")
    return r.json()
