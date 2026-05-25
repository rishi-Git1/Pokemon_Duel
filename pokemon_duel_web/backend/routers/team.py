"""Team library and deck builder endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import PokemonTemplate, TeamSlot
from backend.schemas import TeamSlotUpdate
from backend.seed import get_team_templates, template_dict

router = APIRouter(prefix="/api/team", tags=["team"])


@router.get("")
def get_team(db: Session = Depends(get_db)) -> dict:
    library = db.query(PokemonTemplate).order_by(PokemonTemplate.minidex_id).all()
    return {
        "library": [template_dict(row) for row in library],
        "active_deck": get_team_templates(db),
    }


@router.put("/slot/{slot_index}")
def assign_slot(slot_index: int, body: TeamSlotUpdate, db: Session = Depends(get_db)) -> dict:
    if slot_index < 0 or slot_index > 5:
        raise HTTPException(status_code=400, detail="Slot index must be 0-5")
    template = db.get(PokemonTemplate, body.template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="Template not found")
    slot = db.get(TeamSlot, slot_index)
    if slot is None:
        slot = TeamSlot(slot_index=slot_index)
        db.add(slot)
    slot.template_id = template.id
    db.commit()
    return {"active_deck": get_team_templates(db)}
