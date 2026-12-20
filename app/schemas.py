from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# -----------------------------
# API INPUT
# -----------------------------

class TicketCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10)


class ReviewDecision(BaseModel):
    feedback: str = ""


# -----------------------------
# API OUTPUT
# -----------------------------

class TicketResponse(BaseModel):
    id: int
    title: str
    description: str
    status: str

    triage_result: dict[str, Any] | None
    investigation_result: dict[str, Any] | None
    resolution_result: dict[str, Any] | None

    approval_feedback: str | None
    created_at: datetime | None
