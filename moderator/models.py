from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ModerationRequest(BaseModel):
    text: str
    user_id: str
    question_id: str | None = None


class ModerationResult(BaseModel):
    decision: Literal["allow", "flag"]
    matched: list[str]


class PreprocessRequest(BaseModel):
    text: str


class PreprocessResult(BaseModel):
    tokens: list[str]
    squashed: str


class ClassifyRequest(BaseModel):
    tokens: list[str]
    squashed: str


class ClassifyResult(BaseModel):
    matched: list[str]


class FlagRecord(BaseModel):
    text: str
    matched: list[str]
    user_id: str
    question_id: str | None = None
    timestamp: datetime | None = None
