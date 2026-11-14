import re

from fastapi import FastAPI

from moderator.models import PreprocessRequest, PreprocessResult

LEET = str.maketrans({
    "4": "a", "@": "a",
    "3": "e",
    "1": "i", "!": "i",
    "0": "o",
    "5": "s", "$": "s",
    "7": "t",
})

EDGE_PUNCT = ".,!?;:\"'()[]{}"
NON_LETTER = re.compile(r"[^a-z]")
LONG_RUN = re.compile(r"([a-z])\1{2,}")


def normalize_token(chunk):
    chunk = chunk.strip(EDGE_PUNCT)  # before LEET, so "job!" doesn't become "jobi"
    chunk = chunk.translate(LEET)
    chunk = NON_LETTER.sub("", chunk)
    chunk = LONG_RUN.sub(r"\1\1", chunk)  # shrink to 2, not 1, or "beet" becomes "bet"
    return chunk


def normalize(text):
    tokens = [t for t in (normalize_token(c) for c in text.lower().split()) if t]
    return tokens, "".join(tokens)


app = FastAPI(title="preprocess")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/preprocess", response_model=PreprocessResult)
def preprocess(req: PreprocessRequest) -> PreprocessResult:
    tokens, squashed = normalize(req.text)
    return PreprocessResult(tokens=tokens, squashed=squashed)
