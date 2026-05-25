"""Battle wheel resolver and combat probability helpers."""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import IntEnum
from typing import Any


class WheelColor(IntEnum):
    RED = 0
    WHITE = 1
    PURPLE = 2
    GOLD = 3
    BLUE = 4


COLOR_MAP = {
    "red": WheelColor.RED,
    "white": WheelColor.WHITE,
    "purple": WheelColor.PURPLE,
    "gold": WheelColor.GOLD,
    "blue": WheelColor.BLUE,
}


@dataclass(frozen=True, slots=True)
class WheelSegment:
    index: int
    color: WheelColor
    name: str
    size: int
    value: int
    stars: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "color": self.color.name.lower(),
            "name": self.name,
            "size": self.size,
            "value": self.value,
            "stars": self.stars,
        }


@dataclass(frozen=True, slots=True)
class SpinResult:
    segment: WheelSegment
    roll: int

    def to_dict(self) -> dict[str, Any]:
        return {"roll": self.roll, "segment": self.segment.to_dict()}


@dataclass(frozen=True, slots=True)
class BattleOutcome:
    result: str  # attacker_win | defender_win | draw | cancel
    attacker_segment: WheelSegment
    defender_segment: WheelSegment
    attacker_roll: int
    defender_roll: int
    knockout_figure_id: int | None = None
    status_applied: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "result": self.result,
            "attacker_roll": self.attacker_roll,
            "defender_roll": self.defender_roll,
            "attacker_segment": self.attacker_segment.to_dict(),
            "defender_segment": self.defender_segment.to_dict(),
            "knockout_figure_id": self.knockout_figure_id,
            "status_applied": self.status_applied,
        }


def build_wheel(allocation: list[dict[str, Any]]) -> list[WheelSegment]:
    """Expand wheel_allocation slices into 96 indexed segments."""
    segments: list[WheelSegment] = []
    index = 0
    for slice_def in allocation:
        color = COLOR_MAP[slice_def["color"].lower()]
        for _ in range(slice_def["size"]):
            segments.append(
                WheelSegment(
                    index=index,
                    color=color,
                    name=slice_def["name"],
                    size=slice_def["size"],
                    value=int(slice_def.get("value", 0)),
                    stars=int(slice_def.get("stars", 0)),
                )
            )
            index += 1
    if len(segments) != 96:
        raise ValueError(f"Wheel must contain 96 segments, got {len(segments)}")
    return segments


def spin_wheel(segments: list[WheelSegment], rng: random.Random | None = None) -> SpinResult:
    rng = rng or random.Random()
    roll = rng.randint(0, 95)
    return SpinResult(segment=segments[roll], roll=roll)


def _compare_same_color(a: WheelSegment, b: WheelSegment) -> str:
    if a.color is WheelColor.PURPLE:
        if a.stars > b.stars:
            return "attacker_win"
        if a.stars < b.stars:
            return "defender_win"
        return "draw"
    if a.value > b.value:
        return "attacker_win"
    if a.value < b.value:
        return "defender_win"
    return "draw"


def resolve_segment_pair(attacker: WheelSegment, defender: WheelSegment) -> str:
    """Return attacker_win, defender_win, draw, or cancel."""
    if attacker.color is WheelColor.BLUE or defender.color is WheelColor.BLUE:
        return "cancel"
    if attacker.color is WheelColor.RED and defender.color is not WheelColor.RED:
        return "defender_win"
    if defender.color is WheelColor.RED and attacker.color is not WheelColor.RED:
        return "attacker_win"
    if attacker.color is WheelColor.RED and defender.color is WheelColor.RED:
        return "draw"

    if attacker.color > defender.color:
        return "attacker_win"
    if attacker.color < defender.color:
        return "defender_win"
    return _compare_same_color(attacker, defender)


def resolve_battle(
    attacker_segments: list[WheelSegment],
    defender_segments: list[WheelSegment],
    *,
    attacker_figure_id: int,
    defender_figure_id: int,
    rng: random.Random | None = None,
) -> BattleOutcome:
    rng = rng or random.Random()
    attacker_spin = spin_wheel(attacker_segments, rng)
    defender_spin = spin_wheel(defender_segments, rng)
    result = resolve_segment_pair(attacker_spin.segment, defender_spin.segment)

    knockout: int | None = None
    status: str | None = None
    if result == "attacker_win":
        knockout = defender_figure_id
        if attacker_spin.segment.color is WheelColor.PURPLE:
            status = attacker_spin.segment.name.lower().replace(" ", "_")
    elif result == "defender_win":
        knockout = attacker_figure_id
        if defender_spin.segment.color is WheelColor.PURPLE:
            status = defender_spin.segment.name.lower().replace(" ", "_")

    return BattleOutcome(
        result=result,
        attacker_segment=attacker_spin.segment,
        defender_segment=defender_spin.segment,
        attacker_roll=attacker_spin.roll,
        defender_roll=defender_spin.roll,
        knockout_figure_id=knockout,
        status_applied=status,
    )


def victory_probability(
    attacker_allocation: list[dict[str, Any]],
    defender_allocation: list[dict[str, Any]],
) -> float:
    """Probability attacker wins (including knockouts) over all segment pairs."""
    attacker_wheel = build_wheel(attacker_allocation)
    defender_wheel = build_wheel(defender_allocation)
    wins = 0.0
    for a in attacker_wheel:
        for d in defender_wheel:
            outcome = resolve_segment_pair(a, d)
            if outcome == "attacker_win":
                wins += 1
    return wins / (96 * 96)
