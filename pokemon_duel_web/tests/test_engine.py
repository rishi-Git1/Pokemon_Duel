"""Battle engine unit tests."""

from backend.core.engine import build_wheel, resolve_segment_pair, victory_probability, WheelColor, WheelSegment


def test_wheel_has_96_segments():
    allocation = [
        {"color": "White", "name": "Tackle", "size": 88, "value": 20},
        {"color": "Red", "name": "Miss", "size": 8, "value": 0},
    ]
    assert len(build_wheel(allocation)) == 96


def test_blue_cancels():
    blue = WheelSegment(0, WheelColor.BLUE, "Dodge", 24, 0)
    white = WheelSegment(0, WheelColor.WHITE, "Hit", 40, 50)
    assert resolve_segment_pair(blue, white) == "cancel"


def test_gold_beats_purple():
    gold = WheelSegment(0, WheelColor.GOLD, "Strike", 28, 30)
    purple = WheelSegment(0, WheelColor.PURPLE, "Sleep", 40, 0, 1)
    assert resolve_segment_pair(gold, purple) == "attacker_win"


def test_victory_probability_range():
    p = victory_probability(
        [{"color": "Gold", "name": "A", "size": 96, "value": 100}],
        [{"color": "Red", "name": "Miss", "size": 96, "value": 0}],
    )
    assert p == 1.0
