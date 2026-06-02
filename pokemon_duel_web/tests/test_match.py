"""Match state integration tests."""

import pytest
from sqlalchemy.orm import Session

from backend.core.state import MatchManager, TurnPhase
from backend.database import SessionLocal
from backend.seed import get_ai_team_templates, get_team_templates, seed_db
from backend.database import Base, engine


@pytest.fixture
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    seed_db(session)
    yield session
    session.close()
    MatchManager.clear()


def test_start_match(db: Session):
    deck = get_team_templates(db)
    ai = get_ai_team_templates(db)
    match = MatchManager.start(deck, ai, seed=42)
    assert len(match.figures) == 12
    assert match.phase in (TurnPhase.BEFORE_MOVE, TurnPhase.AI_TURN)


def test_bench_entry(db: Session):
    deck = get_team_templates(db)
    ai = get_ai_team_templates(db)
    match = MatchManager.start(deck, ai, seed=1)
    if match.active_side.value != "blue":
        MatchManager.clear()
        match = MatchManager.start(deck, ai, seed=0)
    blue_bench = next(f for f in match.figures.values() if f.side.value == "blue" and f.node is None)
    moves = MatchManager.valid_moves(blue_bench.id)
    assert moves["from_bench"]
    assert moves["reachable"]


def test_repair_legacy_invalid_node(db: Session):
    deck = get_team_templates(db)
    ai = get_ai_team_templates(db)
    match = MatchManager.start(deck, ai, seed=0)
    stuck = next(f for f in match.figures.values() if f.side.value == "blue")
    stuck.node = "entry_t_left"
    MatchManager.active()
    assert stuck.node == "edge_t_left"

    stuck.node = "totally_fake_node"
    MatchManager.active()
    assert stuck.node is None
