"""滑鼠互動規則的測試。"""
from miaoban import config, mouse


def rub(detector, xs, start=0.0, gap=0.1):
    return [detector.feed(x, start + i * gap) for i, x in enumerate(xs)]


def test_rubbing_back_and_forth_counts_once():
    results = rub(mouse.RubDetector(), [0, 40, 0, 40, 0])
    assert results == [False, False, False, False, True]


def test_moving_one_way_is_not_rubbing():
    assert not any(rub(mouse.RubDetector(), range(0, 400, 40)))


def test_small_jitter_is_ignored():
    assert not any(rub(mouse.RubDetector(), [0, 5, 0, 5, 0, 5, 0, 5]))


def test_too_slow_is_not_rubbing():
    assert not any(rub(mouse.RubDetector(), [0, 40, 0, 40, 0, 40, 0], gap=1.0))


def test_cooldown_after_a_rub():
    detector = mouse.RubDetector()
    assert any(rub(detector, [0, 40, 0, 40, 0]))
    assert not any(rub(detector, [0, 40, 0, 40, 0], start=1.0))
    assert any(rub(detector, [0, 40, 0, 40, 0], start=1.0 + config.RUB_COOLDOWN_SECONDS))


def test_look_step_follows_side_and_is_limited():
    assert mouse.look_step(0, 3) == 0
    assert mouse.look_step(config.LOOK_FULL_PIXELS, 3) == 3
    assert mouse.look_step(-10000, 3) == -3
