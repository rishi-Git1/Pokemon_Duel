"""Pokémon Duel board graph: adjacency list, layout metadata, and BFS traversal."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class PlayerSide(str, Enum):
    """Bench orientation on the board. BLUE sits at the bottom, RED at the top."""

    BLUE = "blue"
    RED = "red"

    @property
    def opponent(self) -> PlayerSide:
        return PlayerSide.RED if self is PlayerSide.BLUE else PlayerSide.BLUE


class NodeKind(str, Enum):
    PATH = "path"
    ENTRY = "entry"
    GOAL = "goal"


@dataclass(frozen=True, slots=True)
class BoardNode:
    """A single board position with render coordinates and gameplay metadata."""

    id: str
    kind: NodeKind
    x: float
    y: float
    entry_owner: PlayerSide | None = None
    goal_owner: PlayerSide | None = None

    def to_dict(self) -> dict:
        payload = {
            "id": self.id,
            "kind": self.kind.value,
            "x": self.x,
            "y": self.y,
        }
        if self.entry_owner is not None:
            payload["entry_owner"] = self.entry_owner.value
        if self.goal_owner is not None:
            payload["goal_owner"] = self.goal_owner.value
        return payload


# ---------------------------------------------------------------------------
# Board topology
# ---------------------------------------------------------------------------
# Official Duel fields have 26 path/entry nodes plus 2 goal nodes. This layout
# mirrors the reference board:
#   - Outer perimeter with 4 corner entry points (Poké Ball spawn portals)
#   - Top/bottom center goals with one flank node on each side
#   - Left/right rails with four nodes each
#   - Inner 2×3 lane mesh (six nodes)
#   - Four diagonal link nodes bridging outer rails to the inner mesh
#
# Coordinates are normalized (0–100) for canvas rendering; y increases downward
# so BLUE (bottom bench) owns the lower half of the board.
# ---------------------------------------------------------------------------

FIELD_NODE_SPECS: tuple[tuple[str, NodeKind, float, float, PlayerSide | None], ...] = (
    # Corner entry points
    ("entry_tl", NodeKind.ENTRY, 12.0, 18.0, PlayerSide.RED),
    ("entry_tr", NodeKind.ENTRY, 88.0, 18.0, PlayerSide.RED),
    ("entry_bl", NodeKind.ENTRY, 12.0, 82.0, PlayerSide.BLUE),
    ("entry_br", NodeKind.ENTRY, 88.0, 82.0, PlayerSide.BLUE),
    # Top/bottom edge flanks (goal branches from the midpoint between these pairs)
    ("edge_t_left", NodeKind.PATH, 32.0, 12.0, None),
    ("edge_t_right", NodeKind.PATH, 68.0, 12.0, None),
    ("edge_b_left", NodeKind.PATH, 32.0, 88.0, None),
    ("edge_b_right", NodeKind.PATH, 68.0, 88.0, None),
    # Left rail (top → bottom)
    ("edge_l_1", NodeKind.PATH, 6.0, 28.0, None),
    ("edge_l_2", NodeKind.PATH, 6.0, 40.0, None),
    ("edge_l_3", NodeKind.PATH, 6.0, 60.0, None),
    ("edge_l_4", NodeKind.PATH, 6.0, 72.0, None),
    # Right rail (top → bottom)
    ("edge_r_1", NodeKind.PATH, 94.0, 28.0, None),
    ("edge_r_2", NodeKind.PATH, 94.0, 40.0, None),
    ("edge_r_3", NodeKind.PATH, 94.0, 60.0, None),
    ("edge_r_4", NodeKind.PATH, 94.0, 72.0, None),
    # Inner 2×3 mesh
    ("inner_tl", NodeKind.PATH, 34.0, 36.0, None),
    ("inner_tm", NodeKind.PATH, 50.0, 36.0, None),
    ("inner_tr", NodeKind.PATH, 66.0, 36.0, None),
    ("inner_bl", NodeKind.PATH, 34.0, 64.0, None),
    ("inner_bm", NodeKind.PATH, 50.0, 64.0, None),
    ("inner_br", NodeKind.PATH, 66.0, 64.0, None),
    # Diagonal link nodes (outer ↔ inner junctions)
    ("link_tl", NodeKind.PATH, 22.0, 30.0, None),
    ("link_tr", NodeKind.PATH, 78.0, 30.0, None),
    ("link_bl", NodeKind.PATH, 22.0, 70.0, None),
    ("link_br", NodeKind.PATH, 78.0, 70.0, None),
)

GOAL_NODE_SPECS: tuple[tuple[str, PlayerSide, float, float], ...] = (
    # RED defends the top goal; BLUE must reach it to win.
    ("goal_top", PlayerSide.RED, 50.0, 4.0),
    # BLUE defends the bottom goal; RED must reach it to win.
    ("goal_bottom", PlayerSide.BLUE, 50.0, 96.0),
)

# Undirected edge list — each pair is declared once.
BOARD_EDGES: tuple[tuple[str, str], ...] = (
    # Top outer chain
    ("entry_tl", "edge_l_1"),
    ("entry_tl", "edge_t_left"),
    ("edge_t_left", "goal_top"),
    ("edge_t_left", "link_tl"),
    ("edge_t_right", "goal_top"),
    ("edge_t_right", "link_tr"),
    ("entry_tr", "edge_t_right"),
    ("entry_tr", "edge_r_1"),
    # Bottom outer chain
    ("entry_bl", "edge_l_4"),
    ("entry_bl", "edge_b_left"),
    ("edge_b_left", "goal_bottom"),
    ("edge_b_left", "link_bl"),
    ("edge_b_right", "goal_bottom"),
    ("edge_b_right", "link_br"),
    ("entry_br", "edge_b_right"),
    ("entry_br", "edge_r_4"),
    # Left rail
    ("edge_l_1", "link_tl"),
    ("edge_l_1", "edge_l_2"),
    ("edge_l_2", "inner_tl"),
    ("edge_l_2", "edge_l_3"),
    ("edge_l_3", "inner_bl"),
    ("edge_l_3", "edge_l_4"),
    ("edge_l_4", "link_bl"),
    # Right rail
    ("edge_r_1", "link_tr"),
    ("edge_r_1", "edge_r_2"),
    ("edge_r_2", "inner_tr"),
    ("edge_r_2", "edge_r_3"),
    ("edge_r_3", "inner_br"),
    ("edge_r_3", "edge_r_4"),
    ("edge_r_4", "link_br"),
    # Inner 2×3 mesh (orthogonal routes)
    ("inner_tl", "inner_tm"),
    ("inner_tm", "inner_tr"),
    ("inner_bl", "inner_bm"),
    ("inner_bm", "inner_br"),
    ("inner_tl", "inner_bl"),
    ("inner_tm", "inner_bm"),
    ("inner_tr", "inner_br"),
    # Diagonal links into inner mesh
    ("link_tl", "inner_tl"),
    ("link_tl", "inner_tm"),
    ("link_tr", "inner_tr"),
    ("link_tr", "inner_tm"),
    ("link_bl", "inner_bl"),
    ("link_bl", "inner_bm"),
    ("link_br", "inner_br"),
    ("link_br", "inner_bm"),
    # Lateral outer connections (creates the inner-rectangle shortcut lanes)
    ("edge_t_left", "edge_t_right"),
    ("edge_b_left", "edge_b_right"),
)


def _build_adjacency(edges: Iterable[tuple[str, str]]) -> dict[str, list[str]]:
    adjacency: dict[str, set[str]] = {}
    for a, b in edges:
        adjacency.setdefault(a, set()).add(b)
        adjacency.setdefault(b, set()).add(a)
    return {node_id: sorted(neighbors) for node_id, neighbors in adjacency.items()}


class BoardGraph:
    """Mathematical graph for the Duel field with movement helpers."""

    def __init__(self, nodes: dict[str, BoardNode], adjacency: dict[str, list[str]]) -> None:
        self.nodes = nodes
        self.adjacency = adjacency

    @property
    def node_ids(self) -> list[str]:
        return list(self.nodes.keys())

    def neighbors(self, node_id: str) -> list[str]:
        return list(self.adjacency.get(node_id, []))

    def get_node(self, node_id: str) -> BoardNode:
        if node_id not in self.nodes:
            raise KeyError(f"Unknown board node: {node_id}")
        return self.nodes[node_id]

    def entry_points_for(self, side: PlayerSide) -> list[str]:
        return [
            node.id
            for node in self.nodes.values()
            if node.kind is NodeKind.ENTRY and node.entry_owner is side
        ]

    def goal_for(self, side: PlayerSide) -> str:
        for node in self.nodes.values():
            if node.kind is NodeKind.GOAL and node.goal_owner is side:
                return node.id
        raise KeyError(f"No goal registered for {side.value}")

    def opponent_goal_for(self, side: PlayerSide) -> str:
        return self.goal_for(side.opponent)

    def is_entry_point(self, node_id: str) -> bool:
        return self.get_node(node_id).kind is NodeKind.ENTRY

    def is_goal(self, node_id: str) -> bool:
        return self.get_node(node_id).kind is NodeKind.GOAL

    def reachable_nodes(
        self,
        start: str,
        mp: int,
        *,
        occupied: frozenset[str] | None = None,
        allow_goal: bool = True,
        pass_through_enemies: bool = False,
        jump_over_enemies: bool = False,
        enemy_occupied: frozenset[str] | None = None,
        impassable_enemies: frozenset[str] | None = None,
    ) -> dict[str, int]:
        """BFS over the graph capped by movement points (MP).

        Returns a mapping of reachable node id → distance from ``start``.
        Occupied nodes block passage but may still be listed if they are the
        start node. Goal nodes are traversable unless ``allow_goal`` is False.
        """
        if mp < 0:
            raise ValueError("mp must be non-negative")
        if start not in self.nodes:
            raise KeyError(f"Unknown start node: {start}")

        blocked = occupied or frozenset()
        enemies = enemy_occupied or frozenset()
        impassable = impassable_enemies or frozenset()
        distances: dict[str, int] = {start: 0}
        queue: deque[str] = deque([start])

        def can_traverse(node_id: str) -> bool:
            if node_id == start:
                return True
            if node_id in blocked:
                if node_id in enemies and pass_through_enemies and node_id not in impassable:
                    return True
                return False
            return True

        def can_land(node_id: str) -> bool:
            if node_id in blocked and node_id != start:
                return False
            if not allow_goal and self.is_goal(node_id):
                return False
            return True

        while queue:
            current = queue.popleft()
            current_dist = distances[current]
            if current_dist >= mp:
                continue

            for neighbor in self.neighbors(current):
                if neighbor not in self.nodes:
                    continue
                if not can_traverse(neighbor):
                    continue
                next_dist = current_dist + 1
                if next_dist > mp:
                    continue
                if can_land(neighbor):
                    if neighbor not in distances or next_dist < distances[neighbor]:
                        distances[neighbor] = next_dist
                        queue.append(neighbor)

                if jump_over_enemies and neighbor in enemies and neighbor not in impassable:
                    for beyond in self.neighbors(neighbor):
                        if beyond == current:
                            continue
                        if not can_traverse(beyond):
                            continue
                        jump_dist = current_dist + 1
                        if jump_dist > mp:
                            continue
                        if can_land(beyond):
                            if beyond not in distances or jump_dist < distances[beyond]:
                                distances[beyond] = jump_dist
                                queue.append(beyond)

        return distances

    def adjacent_enemies(
        self,
        node_id: str,
        friendly_figure_ids: dict[str, int],
        figure_locations: dict[int, str],
    ) -> list[int]:
        """Return enemy figure ids on nodes adjacent to ``node_id``."""
        friendly_nodes = set(friendly_figure_ids.keys())
        enemies: list[int] = []
        for neighbor in self.neighbors(node_id):
            if neighbor in friendly_nodes:
                continue
            for figure_id, location in figure_locations.items():
                if location == neighbor and neighbor not in friendly_figure_ids:
                    enemies.append(figure_id)
        return enemies

    def is_surrounded(
        self,
        target_node: str,
        occupant_figure_id: int,
        figure_locations: dict[int, str],
        figure_owners: dict[int, PlayerSide],
    ) -> bool:
        """True when every neighbor is occupied by the opponent of ``occupant_figure_id``."""
        occupant_side = figure_owners[occupant_figure_id]
        neighbor_ids = self.neighbors(target_node)
        if not neighbor_ids:
            return False

        for neighbor in neighbor_ids:
            occupying_figure: int | None = None
            for figure_id, location in figure_locations.items():
                if location == neighbor:
                    occupying_figure = figure_id
                    break
            if occupying_figure is None:
                return False
            if figure_owners[occupying_figure] is occupant_side:
                return False
        return True

    def to_dict(self) -> dict:
        return {
            "nodes": [node.to_dict() for node in self.nodes.values()],
            "adjacency": self.adjacency,
        }


def build_default_board() -> BoardGraph:
    """Construct the canonical Duel board graph."""
    nodes: dict[str, BoardNode] = {}

    for node_id, kind, x, y, entry_owner in FIELD_NODE_SPECS:
        nodes[node_id] = BoardNode(
            id=node_id,
            kind=kind,
            x=x,
            y=y,
            entry_owner=entry_owner,
        )

    for node_id, goal_owner, x, y in GOAL_NODE_SPECS:
        nodes[node_id] = BoardNode(
            id=node_id,
            kind=NodeKind.GOAL,
            x=x,
            y=y,
            goal_owner=goal_owner,
        )

    adjacency = _build_adjacency(BOARD_EDGES)

    unknown_endpoints = {
        node_id
        for edge in BOARD_EDGES
        for node_id in edge
        if node_id not in nodes
    }
    if unknown_endpoints:
        raise ValueError(f"Edges reference unknown nodes: {sorted(unknown_endpoints)}")

    missing = set(nodes) - set(adjacency)
    if missing:
        raise ValueError(f"Nodes without edges: {sorted(missing)}")

    if len(FIELD_NODE_SPECS) != 26:
        raise ValueError("FIELD_NODE_SPECS must contain exactly 26 field nodes")

    return BoardGraph(nodes=nodes, adjacency=adjacency)


DEFAULT_BOARD = build_default_board()
