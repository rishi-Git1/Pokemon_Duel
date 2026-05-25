# Pokémon Duel Web (Sandbox)

Local-only single-page clone of the Pokémon Duel board game.

## Quick start

```bash
cd pokemon_duel_web
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) once the frontend is wired up.

## Layout

- `backend/` — FastAPI app, game engine, SQLAlchemy models
- `frontend/` — Static HTML/CSS/JS (served by FastAPI)
- `data/pokemon_minidex.json` — Base stats and wheel templates

## Development status

Phase 2 complete: hash router UI, deck builder, full match loop vs local AI, battle wheels, P.C. FIFO queue.

### Routes

- `#/` — Hub (active team + launch match)
- `#/deck` — Deck builder (all 12 figures unlocked)
- `#/play` — Live match (requires active game)
