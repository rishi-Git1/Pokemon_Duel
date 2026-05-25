"""SQLAlchemy ORM models."""

from sqlalchemy import ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class PokemonTemplate(Base):
    __tablename__ = "pokemon_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    minidex_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    national_dex_id: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(64))
    rarity: Mapped[str] = mapped_column(String(16))
    mp: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(64))
    ability_name: Mapped[str] = mapped_column(String(64))
    ability_description: Mapped[str] = mapped_column(Text)
    wheel_allocation: Mapped[list] = mapped_column(JSON)

    team_slots: Mapped[list["TeamSlot"]] = relationship(back_populates="template")


class TeamSlot(Base):
    __tablename__ = "team_slots"

    slot_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    template_id: Mapped[int | None] = mapped_column(
        ForeignKey("pokemon_templates.id"), nullable=True
    )

    template: Mapped[PokemonTemplate | None] = relationship(back_populates="team_slots")
