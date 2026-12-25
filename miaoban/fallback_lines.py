"""內建台詞庫：AI 不能用（斷線、額度用完、輸出不合格）時，貓改說這裡的台詞。

所以就算完全沒有網路，桌寵也能正常運作。
"""
import random

from . import state_machine as sm

# 依狀態分類的台詞：(台詞, 動作, 情緒)
LINES = {
    sm.IDLE: [
        ("喵～我在這裡陪你。", "idle", "happy"),
        ("今天也一起加油喵！", "purr", "happy"),
        ("喵？叫我嗎？", "idle", "neutral"),
    ],
    sm.WALK: [
        ("我散個步，你繼續讀書喵。", "walk", "happy"),
        ("走一走，腦袋比較清楚喵。", "walk", "neutral"),
    ],
    sm.SLEEP: [
        ("呼嚕……讓我再睡一下……", "sleep", "sleepy"),
        ("喵……好睏……", "sleep", "sleepy"),
    ],
    sm.BEG: [
        ("摸摸我嘛，喵～", "purr", "sad"),
        ("你都不理我喵……", "idle", "sad"),
    ],
    sm.HUNGRY: [
        ("肚子餓了喵……有罐罐嗎？", "idle", "hungry"),
        ("喵嗚，該吃飯了吧？", "idle", "hungry"),
    ],
}

# 特定事件的台詞
EVENT_LINES = {
    "focus_start": [("開始專注囉，我安靜陪你喵。", "idle", "happy")],
    "focus_done": [
        ("時間到！起來伸伸懶腰、喝口水喵～", "stretch", "happy"),
        ("辛苦了喵！休息一下再繼續。", "stretch", "happy"),
    ],
    "break_done": [("休息結束喵，要再來一個番茄嗎？", "idle", "happy")],
    "image_start": [("我來畫一張圖喵，要等一下喔……", "idle", "happy")],
    "image_done": [("畫好了喵！你看看～", "purr", "happy")],
    "image_failed": [("這次畫不出來喵，晚點再試試看。", "idle", "sad")],
    "image_missing": [("我還沒有畫筆喵（要先安裝文生圖套件）。", "idle", "sad")],
    "feed": [("好吃！謝謝你喵～", "purr", "happy")],
    "pet": [("呼嚕呼嚕……好舒服喵。", "purr", "happy")],
    "drag": [("喵！要帶我去哪裡？", "idle", "neutral"), ("放我下來喵～", "idle", "neutral")],
    "not_found": [("筆記裡找不到喵，要不要換個問法？", "idle", "neutral")],
    "offline": [("我現在連不上 AI 喵，先陪你讀書吧。", "idle", "neutral")],
}


def pick_line(state: str, rng: random.Random) -> dict:
    """依貓目前的狀態選一句台詞。"""
    reply, action, emotion = rng.choice(LINES.get(state, LINES[sm.IDLE]))
    return {"reply": reply, "action": action, "emotion": emotion, "sources": []}


def pick_event_line(event: str, rng: random.Random) -> dict:
    """依事件（例如番茄鐘結束）選一句台詞。"""
    reply, action, emotion = rng.choice(EVENT_LINES[event])
    return {"reply": reply, "action": action, "emotion": emotion, "sources": []}
