"""檢查 AI 的輸出。

AI 回傳的文字不可信任：可能不是 JSON、欄位不齊、太長、動作不存在、出處是編的。
這裡的函式都回傳 (結果, 錯誤訊息)：
- 合格：(字典, "")
- 不合格：(None, "哪裡不合格")，錯誤訊息會回傳給 AI 讓它修正一次
"""
import json
from typing import Optional

from . import config

ALLOWED_ACTIONS = ["idle", "walk", "sleep", "stretch", "purr"]   # 有動畫的動作
ALLOWED_EMOTIONS = ["happy", "neutral", "sad", "sleepy", "hungry"]


def extract_json(text) -> Optional[dict]:
    """從 AI 的文字中取出 JSON 物件。

    AI 常會在 JSON 前後多寫說明或加上 ```json 區塊，
    所以取第一個 { 到最後一個 } 之間的內容來解析。
    """
    if not isinstance(text, str):
        return None
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def parse_reply(text, max_chars: int = config.MAX_REPLY_CHARS,
                allowed_sources: Optional[set] = None):
    """檢查貓的回話。

    allowed_sources：這次檢索到的筆記段落編號。
    - None 表示這次沒有查筆記，AI 不應該附出處（附了就忽略）
    - 有值時，AI 引用的編號必須都在裡面，否則就是編造出處
    """
    data = extract_json(text)
    if data is None:
        return None, "回覆不是合法的 JSON 物件"

    reply = data.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        return None, "缺少 reply 欄位，或 reply 不是文字"
    reply = reply.strip()
    if len(reply) > max_chars:
        return None, f"reply 太長（{len(reply)} 字），不能超過 {max_chars} 字"

    action = data.get("action")
    if action not in ALLOWED_ACTIONS:
        return None, f"action 必須是 {ALLOWED_ACTIONS} 其中之一"

    emotion = data.get("emotion")
    if emotion not in ALLOWED_EMOTIONS:
        return None, f"emotion 必須是 {ALLOWED_EMOTIONS} 其中之一"

    sources = []
    if allowed_sources is not None:
        raw = data.get("sources", [])
        if not isinstance(raw, list):
            return None, "sources 必須是段落編號的清單"
        for item in raw:
            # bool 在 Python 裡也算 int，要另外排除
            if isinstance(item, bool) or not isinstance(item, int):
                return None, "sources 裡只能放整數編號"
            if item not in allowed_sources:
                return None, f"sources 裡的編號 {item} 不在檢索結果中，不可以編造出處"
            if item not in sources:
                sources.append(item)

    return {"reply": reply, "action": action, "emotion": emotion, "sources": sources}, ""


def parse_quiz(text, source_id: int):
    """檢查 AI 出的複習題：4 個選項、答案是 0–3、出處是出題時給的段落。"""
    data = extract_json(text)
    if data is None:
        return None, "回覆不是合法的 JSON 物件"

    question = data.get("question")
    if not isinstance(question, str) or not question.strip():
        return None, "缺少 question 欄位"
    if len(question) > 120:
        return None, "question 太長，不能超過 120 字"

    options = data.get("options")
    if not isinstance(options, list) or len(options) != 4:
        return None, "options 必須剛好有 4 個選項"
    cleaned = []
    for opt in options:
        if not isinstance(opt, str) or not opt.strip():
            return None, "每個選項都必須是非空白的文字"
        cleaned.append(opt.strip())
    if len(set(cleaned)) != 4:
        return None, "4 個選項不能重複"

    answer = data.get("answer")
    if isinstance(answer, bool) or not isinstance(answer, int) or not 0 <= answer <= 3:
        return None, "answer 必須是 0–3 的整數（正確選項的位置）"

    if data.get("source") != source_id or isinstance(data.get("source"), bool):
        return None, f"source 必須是 {source_id}"

    return {"question": question.strip(), "options": cleaned,
            "answer": answer, "source": source_id}, ""
