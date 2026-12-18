"""Pet：把貓的所有資料（數值、狀態、番茄鐘、讀書紀錄、使用者名字）放在一起。

介面層每秒呼叫一次 tick()，其他模組（存檔、AI、工具）都從這裡讀資料。
"""
import random
import time
from typing import Callable, Optional

from . import pomodoro as pomo
from . import state_machine as sm
from .needs import Needs
from .stats import StudyLog

STATE_CHECK_SECONDS = 4.0   # 每隔幾秒重新判斷一次狀態，避免貓每秒都在換動作


class Pet:
    def __init__(self, now_fn: Callable[[], float] = time.time,
                 rng: Optional[random.Random] = None):
        self._now = now_fn
        self.rng = rng or random.Random()
        self.needs = Needs()
        self.state = sm.IDLE
        self.pomodoro = pomo.Pomodoro(now_fn)
        self.log = StudyLog()
        self.user_name = ""
        self.sound_on = True          # 要不要播音效（右鍵選單可以切換）
        self._since_state_check = 0.0

    def tick(self, seconds: float) -> Optional[str]:
        """經過 seconds 秒：更新數值、番茄鐘、狀態。回傳番茄鐘事件（沒有就是 None）。"""
        self.needs.tick(seconds, sleeping=(self.state == sm.SLEEP))

        event = self.pomodoro.update()
        if event == pomo.EVENT_FOCUS_DONE:
            self.log.add(self.pomodoro.focus_minutes)

        self._since_state_check += seconds
        if self._since_state_check >= STATE_CHECK_SECONDS or event is not None:
            self._since_state_check = 0.0
            self.state = sm.next_state(self.state, self.needs, self.pomodoro.focusing, self.rng)
        return event

    def describe(self) -> str:
        """把目前狀況寫成一段文字，放進給 AI 的提示詞。"""
        phase_text = {
            pomo.PHASE_IDLE: "使用者沒有在計時",
            pomo.PHASE_FOCUS: f"使用者正在專注，還剩 {self.pomodoro.remaining_seconds() // 60} 分鐘",
            pomo.PHASE_BREAK: "使用者正在休息",
        }[self.pomodoro.phase]
        from datetime import date
        name = self.user_name or "（還不知道名字）"
        return (
            f"飽足 {self.needs.fullness:.0f}/100、心情 {self.needs.mood:.0f}/100、"
            f"精力 {self.needs.energy:.0f}/100；目前狀態：{self.state}；{phase_text}；"
            f"今天完成 {self.log.count_on(date.today())} 個番茄；使用者名字：{name}"
        )

    # ---- 存檔 ----
    def to_dict(self) -> dict:
        return {
            "needs": self.needs.to_dict(),
            "user_name": self.user_name,
            "sound_on": self.sound_on,
            "records": self.log.to_list(),
            "closed_at": self._now(),
        }

    def load_dict(self, data: dict) -> None:
        """讀入存檔，並補算關閉期間的數值變化。"""
        if not isinstance(data, dict):
            return
        needs_data = data.get("needs")
        self.needs = Needs.from_dict(needs_data if isinstance(needs_data, dict) else {})
        name = data.get("user_name", "")
        self.user_name = name[:20] if isinstance(name, str) else ""
        sound_on = data.get("sound_on", True)
        self.sound_on = sound_on if isinstance(sound_on, bool) else True
        records = data.get("records")
        self.log = StudyLog(records if isinstance(records, list) else [])
        closed_at = data.get("closed_at")
        if isinstance(closed_at, (int, float)) and not isinstance(closed_at, bool):
            self.needs.apply_offline(self._now() - closed_at)
