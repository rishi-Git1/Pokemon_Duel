"""Heuristic AI opponent for sandbox matches."""

from __future__ import annotations

from backend.core.engine import victory_probability
from backend.core.graph import PlayerSide
from backend.core.state import MatchManager, MatchState, TurnPhase


def execute_ai_turn(match: MatchState) -> None:
    """Run RED (AI) turn using priority-weighted heuristics."""
    if match.active_side is not PlayerSide.RED or match.winner:
        return

    if match.phase is TurnPhase.OPTIONAL_BATTLE:
        battle = _best_battle(match)
        if battle:
            MatchManager.battle(battle["attacker_id"], battle["defender_id"])
        else:
            MatchManager.skip_battle()
        return

    action = _choose_action(match)
    if action is None:
        MatchManager._check_wait_win(match)
        return

    kind, payload = action
    if kind == "move":
        MatchManager.move_figure(payload["figure_id"], payload["destination"])
        if match.phase is TurnPhase.OPTIONAL_BATTLE:
            _maybe_auto_battle(match)


def _choose_action(match: MatchState) -> tuple[str, dict] | None:
    if match.phase is TurnPhase.OPTIONAL_BATTLE:
        battle = _best_battle(match)
        return ("battle", battle) if battle else ("skip", {})

    win = _find_goal_win(match)
    if win:
        return ("move", win)

    protect = _find_goal_protection(match)
    if protect:
        return ("move", protect)

    surround = _find_surround_move(match)
    if surround:
        return ("move", surround)

    deploy = _find_bench_deploy(match)
    if deploy:
        return ("move", deploy)

    engage = _find_engagement_move(match)
    if engage:
        return ("move", engage)

    advance = _find_any_move(match)
    if advance:
        return ("move", advance)

    return None


def _ai_figures(match: MatchState):
    return [f for f in match.figures.values() if f.side is PlayerSide.RED and not f.in_pc]


def _find_goal_win(match: MatchState) -> dict | None:
    target = match.board.opponent_goal_for(PlayerSide.RED)
    for fig in _ai_figures(match):
        moves = MatchManager.valid_moves(fig.id)
        if target in moves["reachable"]:
            return {"figure_id": fig.id, "destination": target}
    return None


def _find_goal_protection(match: MatchState) -> dict | None:
    own_goal = match.board.goal_for(PlayerSide.RED)
    if MatchManager._node_occupied(match, own_goal):
        return None

    threatened = False
    for fig in match.figures.values():
        if fig.side is PlayerSide.BLUE and fig.node and not fig.in_pc:
            if fig.node not in match.board.nodes:
                continue
            dists = match.board.reachable_nodes(fig.node, 2)
            if own_goal in dists and dists[own_goal] <= 2:
                threatened = True
                break
    if not threatened:
        return None

    moves = []
    for fig in _ai_figures(match):
        vm = MatchManager.valid_moves(fig.id)
        if own_goal in vm["reachable"]:
            moves.append({"figure_id": fig.id, "destination": own_goal, "dist": vm["reachable"][own_goal]})
    if moves:
        moves.sort(key=lambda m: m["dist"])
        return moves[0]
    return None


def _find_surround_move(match: MatchState) -> dict | None:
    candidates: list[tuple[int, str, int]] = []
    for fig in _ai_figures(match):
        vm = MatchManager.valid_moves(fig.id)
        for dest, cost in vm["reachable"].items():
            if _would_surround_enemy(match, fig.id, dest):
                candidates.append((cost, dest, fig.id))
    if not candidates:
        return None
    candidates.sort()
    _, dest, fig_id = candidates[0]
    return {"figure_id": fig_id, "destination": dest}


def _would_surround_enemy(match: MatchState, mover_id: int, destination: str) -> bool:
    sim_locs = {f.id: f.node for f in match.figures.values() if f.node and not f.in_pc}
    sim_locs[mover_id] = destination
    for fig in match.figures.values():
        if fig.side is PlayerSide.BLUE and fig.node and not fig.in_pc:
            if match.board.is_surrounded(fig.node, fig.id, sim_locs, {f.id: f.side for f in match.figures.values()}):
                return True
    return False


def _find_bench_deploy(match: MatchState) -> dict | None:
    on_field = any(f.node for f in _ai_figures(match))
    if on_field and match.turn_number > 4:
        return None
    for fig in _ai_figures(match):
        if fig.node is not None:
            continue
        vm = MatchManager.valid_moves(fig.id)
        if vm["reachable"]:
            dest = min(vm["reachable"], key=lambda d: vm["reachable"][d])
            return {"figure_id": fig.id, "destination": dest}
    return None


def _find_engagement_move(match: MatchState) -> dict | None:
    for fig in _ai_figures(match):
        if "fighter" not in fig.category.lower() and "striker" not in fig.category.lower() and "cannon" not in fig.category.lower():
            continue
        vm = MatchManager.valid_moves(fig.id)
        for dest in vm["reachable"]:
            for neighbor in match.board.neighbors(dest):
                for enemy in match.figures.values():
                    if enemy.node == neighbor and enemy.side is PlayerSide.BLUE:
                        prob = victory_probability(fig.wheel_allocation, enemy.wheel_allocation)
                        if prob > 0.6:
                            return {"figure_id": fig.id, "destination": dest}
    return None


def _find_any_move(match: MatchState) -> dict | None:
    best: tuple[int, str, int] | None = None
    target = match.board.opponent_goal_for(PlayerSide.RED)
    for fig in _ai_figures(match):
        vm = MatchManager.valid_moves(fig.id)
        for dest, cost in vm["reachable"].items():
            dist_to_goal = _distance(match, dest, target)
            score = dist_to_goal + cost
            if best is None or score < best[0]:
                best = (score, dest, fig.id)
    if best:
        _, dest, fig_id = best
        return {"figure_id": fig_id, "destination": dest}
    return None


def _distance(match: MatchState, start: str, goal: str) -> int:
    if start not in match.board.nodes:
        return 999
    dists = match.board.reachable_nodes(start, 99)
    return dists.get(goal, 999)


def _best_battle(match: MatchState) -> dict | None:
    attacker_id = next(
        (f.id for f in match.figures.values() if f.side is PlayerSide.RED and f.node),
        None,
    )
    if attacker_id is None:
        return None
    attacker = match.figures[attacker_id]
    best: tuple[float, int] | None = None
    for defender_id in match.adjacent_enemies:
        defender = match.figures[defender_id]
        prob = victory_probability(attacker.wheel_allocation, defender.wheel_allocation)
        if prob > 0.6 and (best is None or prob > best[0]):
            best = (prob, defender_id)
    if best:
        return {"attacker_id": attacker_id, "defender_id": best[1]}
    return None


def _maybe_auto_battle(match: MatchState) -> None:
    battle = _best_battle(match)
    if battle:
        MatchManager.battle(battle["attacker_id"], battle["defender_id"])
    else:
        MatchManager.skip_battle()
