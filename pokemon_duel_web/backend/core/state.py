"""Active match state manager and turn state machine."""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from backend.core.engine import BattleOutcome, build_wheel, resolve_battle, victory_probability
from backend.core.graph import DEFAULT_BOARD, BoardGraph, PlayerSide

# Nodes from earlier graph typos — remap in persisted in-memory matches.
LEGACY_NODE_ALIASES: dict[str, str] = {
    "entry_t_left": "edge_t_left",
}


class TurnPhase(str, Enum):
    BEFORE_MOVE = "before_move"
    MOVE_PHASE = "move_phase"
    OPTIONAL_BATTLE = "optional_battle"
    END_TURN = "end_turn"
    AI_TURN = "ai_turn"
    GAME_OVER = "game_over"


@dataclass
class FigureState:
    id: int
    template_id: int
    national_dex_id: int
    name: str
    side: PlayerSide
    mp: int
    category: str
    ability_name: str
    ability_description: str
    wheel_allocation: list[dict[str, Any]]
    node: str | None = None  # None = bench
    in_pc: bool = False
    status: str | None = None
    mp_locked: bool = False  # 0 MP after PC eject
    knockout_wins: int = 0
    bonus_mp: int = 0

    @property
    def pass_through(self) -> bool:
        lower = self.ability_name.lower()
        return "infiltrator" in lower or "gaseous" in lower

    @property
    def jump_over(self) -> bool:
        return "infiltrator" in self.ability_name.lower()

    @property
    def blocks_passage(self) -> bool:
        return "still pond" in self.ability_name.lower()

    @property
    def effective_mp(self) -> int:
        return self.mp + self.bonus_mp

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "template_id": self.template_id,
            "national_dex_id": self.national_dex_id,
            "name": self.name,
            "side": self.side.value,
            "mp": self.effective_mp,
            "category": self.category,
            "ability_name": self.ability_name,
            "ability_description": self.ability_description,
            "wheel_allocation": self.wheel_allocation,
            "node": self.node,
            "in_pc": self.in_pc,
            "status": self.status,
            "mp_locked": self.mp_locked,
            "sprite_url": (
                f"https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/{self.national_dex_id}.png"
            ),
        }


@dataclass
class MatchState:
    figures: dict[int, FigureState]
    active_side: PlayerSide
    phase: TurnPhase
    turn_number: int
    board: BoardGraph = field(default_factory=lambda: DEFAULT_BOARD)
    pc_boxes: dict[PlayerSide, deque[int]] = field(default_factory=dict)
    first_move_penalty_side: PlayerSide | None = None
    winner: PlayerSide | None = None
    win_reason: str | None = None
    last_battle: BattleOutcome | None = None
    last_action: str | None = None
    adjacent_enemies: list[int] = field(default_factory=list)
    rng: random.Random = field(default_factory=random.Random)

    def to_dict(self) -> dict[str, Any]:
        return {
            "active_side": self.active_side.value,
            "phase": self.phase.value,
            "turn_number": self.turn_number,
            "figures": [fig.to_dict() for fig in self.figures.values()],
            "pc_boxes": {
                side.value: list(box) for side, box in self.pc_boxes.items()
            },
            "winner": self.winner.value if self.winner else None,
            "win_reason": self.win_reason,
            "last_battle": self.last_battle.to_dict() if self.last_battle else None,
            "last_action": self.last_action,
            "adjacent_enemies": self.adjacent_enemies,
            "player_side": PlayerSide.BLUE.value,
            "ai_side": PlayerSide.RED.value,
        }


class MatchManager:
    """In-memory singleton for the active sandbox match."""

    _match: MatchState | None = None

    @classmethod
    def active(cls) -> MatchState | None:
        if cls._match is None:
            return None
        cls._repair_match_state(cls._match)
        return cls._match

    @classmethod
    def start(cls, blue_team: list[dict], red_team: list[dict], *, seed: int | None = None) -> MatchState:
        cls.clear()
        rng = random.Random(seed)
        figures: dict[int, FigureState] = {}
        next_id = 1
        for template in blue_team:
            figures[next_id] = _figure_from_template(next_id, template, PlayerSide.BLUE)
            next_id += 1
        for template in red_team:
            figures[next_id] = _figure_from_template(next_id, template, PlayerSide.RED)
            next_id += 1

        first = PlayerSide.BLUE if rng.random() < 0.5 else PlayerSide.RED
        match = MatchState(
            figures=figures,
            active_side=first,
            phase=TurnPhase.BEFORE_MOVE,
            turn_number=1,
            pc_boxes={PlayerSide.BLUE: deque(maxlen=2), PlayerSide.RED: deque(maxlen=2)},
            first_move_penalty_side=first,
            rng=rng,
        )
        cls._match = match
        if first is PlayerSide.RED:
            cls._run_ai_turn()
        return match

    @classmethod
    def clear(cls) -> None:
        cls._match = None

    @classmethod
    def get_figure(cls, figure_id: int) -> FigureState:
        match = cls._require_match()
        if figure_id not in match.figures:
            raise KeyError(f"Unknown figure {figure_id}")
        return match.figures[figure_id]

    @classmethod
    def valid_moves(cls, figure_id: int) -> dict[str, Any]:
        match = cls._require_match()
        figure = cls.get_figure(figure_id)
        if match.phase not in (TurnPhase.BEFORE_MOVE, TurnPhase.MOVE_PHASE, TurnPhase.AI_TURN):
            raise ValueError("Cannot query moves outside move phase")
        if figure.side is not match.active_side:
            raise ValueError("Not this figure's turn")
        if figure.in_pc or figure.mp_locked:
            return {"figure_id": figure_id, "reachable": {}, "from_bench": False}
        if figure.status == "sleep":
            return {"figure_id": figure_id, "reachable": {}, "from_bench": False}

        mp = cls._effective_move_mp(match, figure)
        occupied, enemies, impassable = cls._occupancy_sets(match, figure.side)

        if figure.node is None:
            reachable = cls._bench_reachable(match, figure, mp, occupied)
            return {"figure_id": figure_id, "reachable": reachable, "from_bench": True}

        reachable = match.board.reachable_nodes(
            figure.node,
            mp,
            occupied=occupied,
            enemy_occupied=enemies,
            impassable_enemies=impassable,
            pass_through_enemies=figure.pass_through,
            jump_over_enemies=figure.jump_over,
        )
        reachable.pop(figure.node, None)
        return {"figure_id": figure_id, "reachable": reachable, "from_bench": False}

    @classmethod
    def move_figure(cls, figure_id: int, destination: str) -> MatchState:
        match = cls._require_match()
        if match.phase not in (TurnPhase.BEFORE_MOVE, TurnPhase.MOVE_PHASE, TurnPhase.AI_TURN):
            raise ValueError("Cannot move in current phase")
        figure = cls.get_figure(figure_id)
        if figure.side is not match.active_side:
            raise ValueError("Not your turn")

        if destination not in match.board.nodes:
            raise ValueError(f"Unknown board node: {destination}")

        moves = cls.valid_moves(figure_id)
        reachable = moves["reachable"]
        if destination not in reachable:
            raise ValueError("Destination not reachable")

        if figure.node is None:
            if destination not in match.board.entry_points_for(figure.side):
                raise ValueError("Bench figures must enter via your entry points")
            if cls._node_occupied(match, destination):
                raise ValueError("Entry point is blocked")

        elif cls._node_occupied(match, destination):
            raise ValueError("Destination is occupied")

        figure.node = destination
        match.phase = TurnPhase.MOVE_PHASE
        match.last_action = f"{figure.name} moved to {destination}"

        if match.first_move_penalty_side is figure.side and figure.node is not None:
            match.first_move_penalty_side = None

        cls._check_goal_win(match, figure)
        if match.winner:
            return match

        cls._apply_surround_knockouts(match, figure.side)
        if match.winner:
            return match

        match.adjacent_enemies = cls._adjacent_enemy_ids(match, figure)
        if match.adjacent_enemies:
            match.phase = TurnPhase.OPTIONAL_BATTLE
        else:
            cls._end_turn(match)
        return match

    @classmethod
    def battle(cls, attacker_id: int, defender_id: int) -> MatchState:
        match = cls._require_match()
        if match.phase is not TurnPhase.OPTIONAL_BATTLE:
            raise ValueError("Battle not available")
        attacker = cls.get_figure(attacker_id)
        defender = cls.get_figure(defender_id)
        if attacker.side is not match.active_side:
            raise ValueError("Active player must attack")
        if defender.id not in match.adjacent_enemies:
            raise ValueError("Defender is not adjacent")

        outcome = resolve_battle(
            build_wheel(attacker.wheel_allocation),
            build_wheel(defender.wheel_allocation),
            attacker_figure_id=attacker.id,
            defender_figure_id=defender.id,
            rng=match.rng,
        )
        match.last_battle = outcome
        cls._apply_battle_outcome(match, outcome)
        match.adjacent_enemies = []
        if not match.winner:
            cls._end_turn(match)
        return match

    @classmethod
    def skip_battle(cls) -> MatchState:
        match = cls._require_match()
        if match.phase is not TurnPhase.OPTIONAL_BATTLE:
            raise ValueError("No battle to skip")
        match.adjacent_enemies = []
        match.last_action = "Skipped battle"
        cls._end_turn(match)
        return match

    @classmethod
    def forfeit(cls, side: PlayerSide) -> MatchState:
        match = cls._require_match()
        match.winner = side.opponent
        match.win_reason = "forfeit"
        match.phase = TurnPhase.GAME_OVER
        return match

    @classmethod
    def _require_match(cls) -> MatchState:
        if cls._match is None:
            raise RuntimeError("No active match")
        cls._repair_match_state(cls._match)
        return cls._match

    @classmethod
    def _repair_match_state(cls, match: MatchState) -> None:
        """Use the latest board graph and fix figures stuck on invalid nodes."""
        match.board = DEFAULT_BOARD
        for fig in match.figures.values():
            if fig.node is None:
                continue
            fig.node = LEGACY_NODE_ALIASES.get(fig.node, fig.node)
            if fig.node not in match.board.nodes:
                fig.node = None
                fig.in_pc = False

    @classmethod
    def _effective_move_mp(cls, match: MatchState, figure: FigureState) -> int:
        mp = figure.effective_mp
        if figure.mp_locked:
            return 0
        if figure.node is None:
            mp = min(mp, figure.effective_mp)
        if match.first_move_penalty_side is figure.side:
            mp = max(0, mp - 1)
        return mp

    @classmethod
    def _occupancy_sets(
        cls, match: MatchState, friendly_side: PlayerSide
    ) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
        occupied: set[str] = set()
        enemies: set[str] = set()
        impassable: set[str] = set()
        for fig in match.figures.values():
            if fig.node is None or fig.in_pc:
                continue
            occupied.add(fig.node)
            if fig.side is not friendly_side:
                enemies.add(fig.node)
                if fig.blocks_passage:
                    impassable.add(fig.node)
        return frozenset(occupied), frozenset(enemies), frozenset(impassable)

    @classmethod
    def _bench_reachable(
        cls, match: MatchState, figure: FigureState, mp: int, occupied: frozenset[str]
    ) -> dict[str, int]:
        if mp < 1:
            return {}
        reachable: dict[str, int] = {}
        for entry in match.board.entry_points_for(figure.side):
            if entry in occupied:
                continue
            reachable[entry] = 1
        return reachable

    @classmethod
    def _node_occupied(cls, match: MatchState, node: str) -> bool:
        for fig in match.figures.values():
            if fig.node == node and not fig.in_pc:
                return True
        return False

    @classmethod
    def _adjacent_enemy_ids(cls, match: MatchState, figure: FigureState) -> list[int]:
        if figure.node is None:
            return []
        enemies: list[int] = []
        for neighbor in match.board.neighbors(figure.node):
            for other in match.figures.values():
                if other.node == neighbor and other.side is not figure.side and not other.in_pc:
                    enemies.append(other.id)
        return enemies

    @classmethod
    def _check_goal_win(cls, match: MatchState, figure: FigureState) -> None:
        if figure.node is None:
            return
        if match.board.is_goal(figure.node):
            goal_owner = match.board.get_node(figure.node).goal_owner
            if goal_owner is figure.side:
                return
            match.winner = figure.side
            match.win_reason = "goal"
            match.phase = TurnPhase.GAME_OVER
            match.last_action = f"{figure.name} captured the goal!"

    @classmethod
    def _apply_surround_knockouts(cls, match: MatchState, mover_side: PlayerSide) -> None:
        for fig in list(match.figures.values()):
            if fig.node is None or fig.in_pc or fig.side is mover_side:
                continue
            if match.board.is_surrounded(
                fig.node,
                fig.id,
                {f.id: f.node for f in match.figures.values() if f.node},
                {f.id: f.side for f in match.figures.values()},
            ):
                cls._knockout(match, fig.id, reason=f"Surrounded by {mover_side.value}")

    @classmethod
    def _knockout(cls, match: MatchState, figure_id: int, *, reason: str) -> None:
        fig = match.figures[figure_id]
        fig.node = None
        fig.in_pc = True
        pc = match.pc_boxes[fig.side]
        if len(pc) >= 2:
            oldest = pc.popleft()
            oldest_fig = match.figures[oldest]
            oldest_fig.in_pc = False
            oldest_fig.mp_locked = True
            match.last_action = f"{oldest_fig.name} returned to bench from P.C."
        pc.append(figure_id)
        match.last_action = f"{fig.name} knocked out ({reason})"

        if fig.side is PlayerSide.RED and fig.ability_name == "Speed Booster":
            pass  # handled on win
        cls._check_wait_win(match)

    @classmethod
    def _apply_battle_outcome(cls, match: MatchState, outcome: BattleOutcome) -> None:
        if outcome.knockout_figure_id is not None:
            knocked = match.figures[outcome.knockout_figure_id]
            winner_side = knocked.side.opponent
            cls._knockout(match, knocked.id, reason="battle")
            winner_figs = [f for f in match.figures.values() if f.side is winner_side and f.id != knocked.id]
            for wf in winner_figs:
                if wf.ability_name == "Speed Booster" and wf.knockout_wins == 0:
                    wf.knockout_wins += 1
                    wf.bonus_mp += 1
        if outcome.status_applied:
            for fig in match.figures.values():
                if fig.node and outcome.knockout_figure_id != fig.id:
                    if fig.ability_name == "Insomnia" and "sleep" in outcome.status_applied:
                        continue
                    fig.status = outcome.status_applied
                    break

    @classmethod
    def _check_wait_win(cls, match: MatchState) -> None:
        for side in (PlayerSide.BLUE, PlayerSide.RED):
            if not cls._side_has_legal_moves(match, side):
                match.winner = side.opponent
                match.win_reason = "wait"
                match.phase = TurnPhase.GAME_OVER
                match.last_action = f"{side.value} has no legal moves — wait win"
                return

    @classmethod
    def _side_has_legal_moves(cls, match: MatchState, side: PlayerSide) -> bool:
        saved_side = match.active_side
        saved_phase = match.phase
        match.active_side = side
        match.phase = TurnPhase.BEFORE_MOVE
        try:
            for fig in match.figures.values():
                if fig.side is not side or fig.in_pc or fig.mp_locked:
                    continue
                if fig.status == "sleep":
                    continue
                moves = cls.valid_moves(fig.id)
                if moves["reachable"]:
                    return True
            return False
        finally:
            match.active_side = saved_side
            match.phase = saved_phase

    @classmethod
    def _end_turn(cls, match: MatchState) -> None:
        for fig in match.figures.values():
            if fig.mp_locked and fig.node is None and not fig.in_pc:
                fig.mp_locked = False
        match.active_side = match.active_side.opponent
        match.turn_number += 1
        match.phase = TurnPhase.BEFORE_MOVE
        match.adjacent_enemies = []
        if match.active_side is PlayerSide.RED:
            cls._run_ai_turn()

    @classmethod
    def _run_ai_turn(cls) -> None:
        from backend.core.ai import execute_ai_turn

        match = cls._require_match()
        match.phase = TurnPhase.AI_TURN
        try:
            execute_ai_turn(match)
        except (KeyError, ValueError) as exc:
            match.last_action = f"AI turn recovered after error: {exc}"
            match.phase = TurnPhase.BEFORE_MOVE
            return
        if match.winner:
            match.phase = TurnPhase.GAME_OVER
            return
        if match.phase is TurnPhase.AI_TURN:
            match.phase = TurnPhase.BEFORE_MOVE


def _figure_from_template(fig_id: int, template: dict[str, Any], side: PlayerSide) -> FigureState:
    return FigureState(
        id=fig_id,
        template_id=template.get("minidex_id", template["id"]),
        national_dex_id=template["national_dex_id"],
        name=template["name"],
        side=side,
        mp=template["mp"],
        category=template["category"],
        ability_name=template["ability"]["name"],
        ability_description=template["ability"]["description"],
        wheel_allocation=template["wheel_allocation"],
    )
