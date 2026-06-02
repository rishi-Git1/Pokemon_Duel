"""Board graph unit tests."""

from backend.core.graph import (
    DEFAULT_BOARD,
    NodeKind,
    PlayerSide,
    build_default_board,
)


def test_field_node_count():
    board = build_default_board()
    field_nodes = [n for n in board.nodes.values() if n.kind is not NodeKind.GOAL]
    assert len(field_nodes) == 26


def test_goal_ownership():
    board = DEFAULT_BOARD
    assert board.goal_for(PlayerSide.RED) == "goal_top"
    assert board.goal_for(PlayerSide.BLUE) == "goal_bottom"
    assert board.opponent_goal_for(PlayerSide.BLUE) == "goal_top"


def test_entry_points_per_side():
    board = DEFAULT_BOARD
    assert len(board.entry_points_for(PlayerSide.BLUE)) == 2
    assert len(board.entry_points_for(PlayerSide.RED)) == 2


def test_bfs_respects_mp_and_occupancy():
    board = DEFAULT_BOARD
    start = "entry_bl"
    reachable = board.reachable_nodes(start, mp=2)
    assert start in reachable
    assert reachable[start] == 0
    assert "goal_bottom" in reachable
    assert "goal_top" not in reachable or reachable["goal_top"] > 2

    blocked = frozenset({"edge_b_left"})
    blocked_reach = board.reachable_nodes(start, mp=3, occupied=blocked)
    assert "edge_b_left" not in blocked_reach or blocked_reach.get("edge_b_left") == 0


def test_adjacency_is_undirected():
    board = DEFAULT_BOARD
    for node_id, neighbors in board.adjacency.items():
        for neighbor in neighbors:
            assert node_id in board.adjacency[neighbor]


def test_adjacency_references_real_nodes():
    board = DEFAULT_BOARD
    for node_id, neighbors in board.adjacency.items():
        assert node_id in board.nodes
        for neighbor in neighbors:
            assert neighbor in board.nodes
