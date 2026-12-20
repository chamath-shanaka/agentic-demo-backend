from datetime import datetime

from sqlalchemy import String, Text, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Ticket(Base):

    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    # Current workflow status
    status: Mapped[str] = mapped_column(
        String(30),
        default="NEW",
        nullable=False
    )

    # Agent outputs stored as JSON strings
    triage_result: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    investigation_result: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    resolution_result: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    # Human review feedback
    approval_feedback: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )
