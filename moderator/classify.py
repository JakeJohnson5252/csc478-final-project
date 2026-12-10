import logging
import os
from pathlib import Path

from fastapi import FastAPI

from moderator.models import ClassifyRequest, ClassifyResult

# Short words hide inside normal words ("pea" in "peace"), so only
# words this long get the squashed (spaced-out letters) check.
SQUASH_MIN_LEN = 6


def load_banned(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [ln.strip().lower() for ln in lines if ln.strip() and not ln.startswith("#")]


def singular_forms(token):
    forms = {token}
    if token.endswith("es"):
        forms.add(token[:-2])
    if token.endswith("s"):
        forms.add(token[:-1])
    return forms


class Matcher:
    def __init__(self, banned):
        self.words = {w for w in banned if " " not in w}
        self.phrases = [tuple(w.split()) for w in banned if " " in w]
        self.squashed = {w.replace(" ", ""): w for w in banned
                         if len(w.replace(" ", "")) >= SQUASH_MIN_LEN}

    def match(self, tokens, squashed):
        found = set()

        for tok in tokens:
            found |= singular_forms(tok) & self.words

        for phrase in self.phrases:
            n = len(phrase)
            for i in range(len(tokens) - n + 1):
                window = tokens[i:i + n]
                if window[:-1] == list(phrase[:-1]) and phrase[-1] in singular_forms(window[-1]):
                    found.add(" ".join(phrase))

        for joined, word in self.squashed.items():
            if joined in squashed:
                found.add(word)

        return sorted(found)


# child of uvicorn's logger: still prints to stdout, plus the file the log sidecar reads
log = logging.getLogger("uvicorn.error.decisions")
if os.getenv("LOG_FILE"):
    _fh = logging.FileHandler(os.environ["LOG_FILE"])
    _fh.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(_fh)
matcher = Matcher(load_banned(Path(__file__).parent / "banned_vegetables.txt"))

app = FastAPI(title="classify")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/classify", response_model=ClassifyResult)
def classify(req: ClassifyRequest):
    matched = matcher.match(req.tokens, req.squashed)
    log.info("matched=%s", matched)
    return ClassifyResult(matched=matched)
