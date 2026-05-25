"""Pydantic schemas for API payloads."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class TeamSlotUpdate(BaseModel):
    template_id: int


class MoveRequest(BaseModel):
    destination: str


class BattleRequest(BaseModel):
    defender_id: int


class MatchStartResponse(BaseModel):
    match: dict[str, Any]


class WheelSlice(BaseModel):
    color: str
    name: str
    size: int
    value: int = 0
    stars: int = 0
