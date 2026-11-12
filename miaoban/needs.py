"""貓的需求數值：飽足、心情、精力（都在 0–100 之間）。

這裡完全不使用 AI，全部是固定規則，所以可以用 pytest 驗證。
"""
from dataclasses import dataclass

from . import config


def clamp(value: float) -> float:
    """把數值限制在 0–100，避免變成負數或超過上限。"""
    return max(0.0, min(100.0, value))


@dataclass
class Needs:
    fullness: float = 80.0   # 飽足
    mood: float = 70.0       # 心情
    energy: float = 80.0     # 精力

    def tick(self, seconds: float, sleeping: bool = False) -> None:
        """經過 seconds 秒後更新數值。睡覺時精力會恢復，其他時候會下降。"""
        if seconds <= 0:
            return
        hours = seconds / 3600
        self.fullness = clamp(self.fullness - config.FULLNESS_DECAY_PER_HOUR * hours)
        self.mood = clamp(self.mood - config.MOOD_DECAY_PER_HOUR * hours)
        if sleeping:
            self.energy = clamp(self.energy + config.ENERGY_RECOVER_PER_HOUR * hours)
        else:
            self.energy = clamp(self.energy - config.ENERGY_DECAY_PER_HOUR * hours)

    def apply_offline(self, seconds: float) -> None:
        """程式關閉期間的變化：貓會變餓、變想你，但因為在睡覺所以精力恢復。

        最多只算 MAX_OFFLINE_HOURS 小時，放長假回來貓不會餓到 0 很久。
        """
        capped = min(max(seconds, 0.0), config.MAX_OFFLINE_HOURS * 3600)
        self.tick(capped, sleeping=True)

    def feed(self) -> None:
        """餵食：飽足增加，心情也好一點。"""
        self.fullness = clamp(self.fullness + config.FEED_FULLNESS)
        self.mood = clamp(self.mood + config.FEED_MOOD)

    def pet(self) -> None:
        """摸頭：心情變好。"""
        self.mood = clamp(self.mood + config.PET_MOOD)

    def to_dict(self) -> dict:
        return {"fullness": self.fullness, "mood": self.mood, "energy": self.energy}

    @classmethod
    def from_dict(cls, data: dict) -> "Needs":
        """從存檔讀回來。存檔缺欄位或數值怪怪的，就用預設值並限制範圍。"""
        default = cls()

        def read(key: str, fallback: float) -> float:
            try:
                return clamp(float(data.get(key, fallback)))
            except (TypeError, ValueError):
                return fallback

        return cls(
            fullness=read("fullness", default.fullness),
            mood=read("mood", default.mood),
            energy=read("energy", default.energy),
        )
