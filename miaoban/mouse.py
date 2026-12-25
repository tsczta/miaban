"""滑鼠互動的判斷規則：來回摸貓、視線跟著游標。

這裡只做數字計算，不碰畫面，所以可以直接用 pytest 測試。
"""
from . import config


class RubDetector:
    """判斷游標是不是在貓身上來回摸。

    游標往一個方向移動夠遠（RUB_STROKE_PIXELS）算一下；掉頭再移動夠遠又算一下。
    短時間內累積 RUB_STROKES 下就算摸了一次，之後要冷卻一陣子，心情才不會一下刷滿。
    """

    def __init__(self):
        self._ready_at = 0.0
        self.reset()

    def reset(self) -> None:
        """游標離開貓、或按住滑鼠時，重新開始算（冷卻時間不清掉）。"""
        self._turn_x = None      # 目前這一下走到最遠的位置
        self._direction = 0      # 1 往右、-1 往左、0 還不知道
        self._strokes = []       # 每一下發生的時間

    def feed(self, x: float, now: float) -> bool:
        """收到一個游標的水平位置。剛好摸滿時回傳 True。"""
        if now < self._ready_at:
            return False
        if self._turn_x is None:
            self._turn_x = x
            return False
        moved = x - self._turn_x
        if self._direction and moved * self._direction > 0:
            self._turn_x = x                     # 同方向繼續走，還是同一下
            return False
        if abs(moved) < config.RUB_STROKE_PIXELS:
            return False                         # 移動太少，當作手抖
        self._direction = 1 if moved > 0 else -1
        self._turn_x = x
        self._strokes = [t for t in self._strokes if now - t <= config.RUB_WINDOW_SECONDS]
        self._strokes.append(now)
        if len(self._strokes) < config.RUB_STROKES:
            return False
        self.reset()
        self._ready_at = now + config.RUB_COOLDOWN_SECONDS
        return True


def look_step(dx: float, steps: int) -> int:
    """游標在貓的左右多遠（像素，右邊是正的）→ 頭該轉到第幾格。

    回傳 -steps（最左）到 steps（最右），0 是正中間。
    """
    ratio = max(-1.0, min(1.0, dx / config.LOOK_FULL_PIXELS))
    return round(ratio * steps)
