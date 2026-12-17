"""番茄鐘的測試：用假時鐘，不必真的等 25 分鐘。"""
import pytest

from miaoban import pomodoro as pomo


class FakeClock:
    """假時鐘：時間只有在呼叫 advance 時才會前進。"""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def test_reminder_after_25_minutes():
    clock = FakeClock()
    timer = pomo.Pomodoro(clock)
    timer.start(25)
    clock.advance(25 * 60 - 1)
    assert timer.update() is None            # 差一秒，還沒到
    assert timer.remaining_seconds() == 1
    clock.advance(1)
    assert timer.update() == pomo.EVENT_FOCUS_DONE
    assert timer.phase == pomo.PHASE_BREAK


def test_break_ends_after_5_minutes():
    clock = FakeClock()
    timer = pomo.Pomodoro(clock)
    timer.start(25, 5)
    clock.advance(25 * 60)
    timer.update()
    clock.advance(5 * 60)
    assert timer.update() == pomo.EVENT_BREAK_DONE
    assert timer.phase == pomo.PHASE_IDLE
    assert timer.update() is None            # 事件只發生一次


@pytest.mark.parametrize("minutes", [0, 4, 61, 999, -5])
def test_rejects_minutes_out_of_range(minutes):
    timer = pomo.Pomodoro(FakeClock())
    with pytest.raises(ValueError):
        timer.start(minutes)
    assert timer.phase == pomo.PHASE_IDLE


@pytest.mark.parametrize("minutes", ["25", 25.5, None, True])
def test_rejects_non_integer_minutes(minutes):
    timer = pomo.Pomodoro(FakeClock())
    with pytest.raises(ValueError):
        timer.start(minutes)


def test_cannot_start_twice():
    timer = pomo.Pomodoro(FakeClock())
    timer.start(25)
    with pytest.raises(ValueError):
        timer.start(30)


def test_update_during_start_does_not_finish_at_once():
    # 模擬兩條執行緒交錯：start() 讀時鐘的那一刻，另一條執行緒剛好呼叫 update()
    events = []

    class InterruptingClock(FakeClock):
        def __call__(self):
            if not events:                   # 第一次讀時鐘就是在 start() 裡面
                events.append(timer.update())
            return self.now

    timer = pomo.Pomodoro(InterruptingClock())
    timer.start(25)
    assert events == [None]                  # 交錯的那次 update() 沒有觸發「專注結束」
    assert timer.focusing and timer.remaining_seconds() == 25 * 60


def test_stop_does_not_fire_event():
    clock = FakeClock()
    timer = pomo.Pomodoro(clock)
    timer.start(25)
    timer.stop()
    clock.advance(60 * 60)
    assert timer.update() is None
    assert timer.remaining_seconds() == 0
