"""Database seeding from pokemon_minidex.json."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.orm import Session

from backend.database import Base, SessionLocal, engine
from backend.models import PokemonTemplate, TeamSlot

ROOT_DIR = Path(__file__).resolve().parents[1]
MINIDEX_PATH = ROOT_DIR / "data" / "pokemon_minidex.json"

DEFAULT_BLUE_SLOTS = [4, 5, 6, 1, 9, 8]  # Pikachu, Farfetch'd, Lucario, Shuppet, Snorlax, Hypno
DEFAULT_RED_SLOTS = [2, 3, 7, 11, 10, 12]  # AI team


def load_minidex() -> list[dict]:
    payload = json.loads(MINIDEX_PATH.read_text(encoding="utf-8"))
    return payload["pokemon_minidex"]


def seed_db(db: Session) -> None:
    templates = load_minidex()
    existing = {row.minidex_id: row for row in db.query(PokemonTemplate).all()}
    for entry in templates:
        row = existing.get(entry["id"])
        if row is None:
            row = PokemonTemplate(minidex_id=entry["id"])
            db.add(row)
        row.national_dex_id = entry["national_dex_id"]
        row.name = entry["name"]
        row.rarity = entry["rarity"]
        row.mp = entry["mp"]
        row.category = entry["category"]
        row.ability_name = entry["ability"]["name"]
        row.ability_description = entry["ability"]["description"]
        row.wheel_allocation = entry["wheel_allocation"]
    db.flush()

    by_minidex = {t.minidex_id: t.id for t in db.query(PokemonTemplate).all()}
    for slot_index in range(6):
        slot = db.get(TeamSlot, slot_index)
        if slot is None:
            slot = TeamSlot(slot_index=slot_index)
            db.add(slot)
        if slot.template_id is None and slot_index < len(DEFAULT_BLUE_SLOTS):
            slot.template_id = by_minidex[DEFAULT_BLUE_SLOTS[slot_index]]
    db.commit()


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_db(db)
    finally:
        db.close()


def template_dict(row: PokemonTemplate) -> dict:
    return {
        "id": row.id,
        "minidex_id": row.minidex_id,
        "national_dex_id": row.national_dex_id,
        "name": row.name,
        "rarity": row.rarity,
        "mp": row.mp,
        "category": row.category,
        "ability": {
            "name": row.ability_name,
            "description": row.ability_description,
        },
        "wheel_allocation": row.wheel_allocation,
        "sprite_url": (
            f"https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/{row.national_dex_id}.png"
        ),
    }


def get_team_templates(db: Session) -> list[dict | None]:
    slots = db.query(TeamSlot).order_by(TeamSlot.slot_index).all()
    result: list[dict | None] = []
    for slot in slots:
        if slot.template is None:
            result.append(None)
        else:
            result.append(template_dict(slot.template))
    while len(result) < 6:
        result.append(None)
    return result[:6]


def get_ai_team_templates(db: Session) -> list[dict]:
    by_minidex = {t.minidex_id: template_dict(t) for t in db.query(PokemonTemplate).all()}
    return [by_minidex[mid] for mid in DEFAULT_RED_SLOTS]


if __name__ == "__main__":
    seed()
    print("Database seeded.")
