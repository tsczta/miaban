"""番茄鐘：專注一段時間，再休息一段時間。

時間來源 now_fn 可以從外面傳進來。平常用 time.time，
測試時傳入「假時鐘」，就不用真的等 25 分鐘。
"""
import time
from typing import Callable, Optional

from . import config

PHASE_IDLE = "idle"      # 沒有在計時
PHASE_FOCUS = "focus"    # 專注中
PHASE_BREAK = "break"    # 休息中

EVENT_FOCUS_DONE = "focus_done"
EVENT_BREAK_DONE = "break_done"


class Pomodoro:
    def __init__(self, now_fn: Callable[[], float] = time.time):
        self._now = now_fn
        self.phase = PHASE_IDLE
        self.focus_minutes = config.DEFAULT_FOCUS_MINUTES
        self.break_minutes = config.DEFAULT_BREAK_MINUTES
        self._phase_end = 0.0   # 目前階段結束的時間點

    @property
    def focusing(self) -> bool:
        return self.phase == PHASE_FOCUS

    def start(self, focus_minutes: int = config.DEFAULT_FOCUS_MINUTES,
              break_minutes: int = config.DEFAULT_BREAK_MINUTES) -> None:
        """開始專注。分鐘數不在允許範圍內就丟出 ValueError。"""
        if isinstance(focus_minutes, bool) or not isinstance(focus_minutes, int):
            raise ValueError("專注分鐘數必須是整數")
        if not config.MIN_FOCUS_MINUTES <= focus_minutes <= config.MAX_FOCUS_MINUTES:
            raise ValueError(
                f"專注分鐘數必須在 {config.MIN_FOCUS_MINUTES}–{config.MAX_FOCUS_MINUTES} 之間")
        if self.phase == PHASE_FOCUS:
            raise ValueError("已經在專注中了")
        self.focus_minutes = focus_minutes
        self.break_minutes = break_minutes
        # 先設定結束時間，最後才切換成專注中。AI 用工具開番茄鐘時，這裡是在背景執行緒執行，
        # 主執行緒每秒都會呼叫 update()；如果先切換階段，update() 可能剛好看到
        # 「專注中、但結束時間還是舊的」，就會以為時間已經到了。
        self._phase_end = self._now() + focus_minutes * 60
        self.phase = PHASE_FOCUS

    def stop(self) -> None:
        """中途放棄，不算完成。"""
        self.phase = PHASE_IDLE

    def remaining_seconds(self) -> int:
        """目前階段還剩幾秒；沒有在計時就回傳 0。"""
        if self.phase == PHASE_IDLE:
            return 0
        return max(0, int(round(self._phase_end - self._now())))

    def update(self) -> Optional[str]:
        """每秒呼叫一次。時間到了就切換階段，並回傳發生的事件。"""
        if self.phase == PHASE_IDLE or self._now() < self._phase_end:
            return None
        if self.phase == PHASE_FOCUS:
            self.phase = PHASE_BREAK
            self._phase_end = self._now() + self.break_minutes * 60
            return EVENT_FOCUS_DONE
        self.phase = PHASE_IDLE
        return EVENT_BREAK_DONE
