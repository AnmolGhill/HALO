"""Medicine interaction reference and user interaction check history ORM models.

``medicine_interaction_references`` holds curated, evidence-backed drug pairs
(stored alphabetically as ``drug_a < drug_b`` so lookups are deterministic).
``medicine_check_records`` stores each user's past interaction checks.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MedicineInteractionReference(Base):
    """Verified reference table of known drug-drug interactions."""

    __tablename__ = "medicine_interaction_references"
    __table_args__ = (
        UniqueConstraint("drug_a", "drug_b", name="uq_medicine_interaction_pair"),
        Index("ix_med_interaction_pair", "drug_a", "drug_b"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    drug_a: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    drug_b: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)  # MINOR, MODERATE, MAJOR, CONTRAINDICATED
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    clinical_effect: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(200), nullable=False, default="Clinical Reference Dataset")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MedicineCheckRecord(Base):
    """User-scoped medicine interaction check history."""

    __tablename__ = "medicine_check_records"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    medicines_queried: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    interactions_found: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    overall_severity: Mapped[str] = mapped_column(String(32), nullable=False, default="NONE_KNOWN")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
