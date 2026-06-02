"""Match lifecycle and gameplay endpoints."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from backend.core.graph import DEFAULT_BOARD, PlayerSide
from backend.core.state import MatchManager
from backend.database import get_db
from backend.schemas import BattleRequest, MoveRequest
from backend.seed import get_ai_team_templates, get_team_templates
from fastapi import Depends

router = APIRouter(prefix="/api/match", tags=["match"])


@router.get("/active")
def match_active() -> dict:
    match = MatchManager.active()
    return {"active": match is not None, "match": match.to_dict() if match else None}


@router.post("/start")
def start_match(db: Session = Depends(get_db)) -> dict:
    deck = get_team_templates(db)
    if any(slot is None for slot in deck):
        raise HTTPException(status_code=400, detail="Complete your 6-figure deck before starting")
    ai_team = get_ai_team_templates(db)
    match = MatchManager.start(deck, ai_team)
    return {"match": match.to_dict()}


@router.post("/forfeit")
def forfeit_match() -> dict:
    try:
        match = MatchManager.forfeit(PlayerSide.BLUE)
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"match": match.to_dict()}


@router.get("/valid-moves/{figure_id}")
def valid_moves(figure_id: int) -> dict:
    try:
        return MatchManager.valid_moves(figure_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/move/{figure_id}")
def move_figure(figure_id: int, body: MoveRequest) -> dict:
    try:
        match = MatchManager.move_figure(figure_id, body.destination)
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"match": match.to_dict()}


@router.post("/battle/{figure_id}")
def battle(figure_id: int, body: BattleRequest) -> dict:
    try:
        match = MatchManager.battle(figure_id, body.defender_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"match": match.to_dict()}


@router.post("/skip-battle")
def skip_battle() -> dict:
    try:
        match = MatchManager.skip_battle()
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"match": match.to_dict()}


@router.get("/board")
def board_state() -> dict:
    match = MatchManager.active()
    board = DEFAULT_BOARD.to_dict()
    if match:
        board["figures"] = {
            str(fig.id): {"node": fig.node, "side": fig.side.value, "name": fig.name}
            for fig in match.figures.values()
        }
    return board
