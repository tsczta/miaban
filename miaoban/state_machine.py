"""狀態機：依照需求數值決定貓現在的狀態。

狀態有五種：idle（待機）、walk（走路）、sleep（睡覺）、beg（討摸）、hungry（餓了）。
規則有優先順序，寫成一個「純函式」next_state：同樣的輸入一定得到同樣的輸出，
所以很好測試。AI 不能改變狀態。
"""
import random

from . import config
from .needs import Needs

IDLE = "idle"
WALK = "walk"
SLEEP = "sleep"
BEG = "beg"
HUNGRY = "hungry"
ALL_STATES = [IDLE, WALK, SLEEP, BEG, HUNGRY]

# 待機和走路之間隨機切換的機率（每次判斷時）
WALK_CHANCE = 0.25
STOP_WALK_CHANCE = 0.40


def next_state(current: str, needs: Needs, focusing: bool, rng: random.Random) -> str:
    """決定下一個狀態。

    優先順序（上面的先判斷）：
    1. 精力太低 → 一定睡覺；睡著後要睡到精力夠高才醒
    2. 使用者正在專注 → 安靜待機，不走動、不吵人
    3. 太餓 → 餓了
    4. 心情太差 → 討摸
    5. 其他 → 在待機和走路之間隨機切換
    """
    if needs.energy < config.SLEEP_BELOW_ENERGY:
        return SLEEP
    if current == SLEEP and needs.energy < config.WAKE_ABOVE_ENERGY:
        return SLEEP
    if focusing:
        return IDLE
    if needs.fullness < config.HUNGRY_BELOW_FULLNESS:
        return HUNGRY
    if needs.mood < config.BEG_BELOW_MOOD:
        return BEG
    if current == WALK:
        return IDLE if rng.random() < STOP_WALK_CHANCE else WALK
    return WALK if rng.random() < WALK_CHANCE else IDLE
