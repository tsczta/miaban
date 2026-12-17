"""貓的 AI 大腦：組提示詞、處理工具呼叫、檢查輸出、失敗時改用內建台詞。

核心原則：Python 決定貓的狀態與規則，AI 只負責貓說什麼。
- AI 想用工具 → Python 先檢查（tools.validate_tool_call）才執行
- AI 的回覆 → Python 檢查格式（validator.parse_reply），不合格請它修正一次
- 還是不行、逾時或斷線 → 用內建台詞，所以這裡的函式一定會回傳一句話
"""
import json
import random
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import config, fallback_lines, tools, validator
from .llm_client import LLMClient, LLMUnavailable
from .pet import Pet
from .rag import Chunk

SYSTEM_PROMPT = """你是「喵伴」，一隻住在使用者電腦桌面上的橘貓，陪大學生讀書。
個性：溫暖、有點愛撒嬌、會關心使用者有沒有休息和喝水。說話簡短，句尾常加「喵」。使用繁體中文。

規則：
1. 回話要符合你目前的狀態（例如很餓時會提到肚子餓，精力低時會想睡）。
2. 使用者要你開始計時、查讀書紀錄、查天氣、問筆記或課業內容時，使用對應的工具。
3. 回答筆記相關問題時，只能根據 search_notes 找到的段落，並在 sources 填上用到的段落編號；找不到就老實說找不到，不可以自己編。
4. 你不能改變自己的飽足、心情、精力，那些由程式決定。
5. 最後的回覆只能是一個 JSON 物件，不要有其他文字，格式：
{"reply": "要說的話", "action": "動作", "emotion": "情緒", "sources": []}
- reply：一般聊天不超過 60 字；有用到筆記時不超過 150 字
- action 只能是：idle、walk、sleep、stretch、purr
- emotion 只能是：happy、neutral、sad、sleepy、hungry
- sources：用到的筆記段落編號清單，沒用到筆記就是 []"""

QUIZ_PROMPT = """你是出題老師。請只根據下面這段筆記出一題繁體中文的單選題，考重要觀念，不要考枝微末節。
只能回覆一個 JSON 物件，不要有其他文字，格式：
{{"question": "題目", "options": ["選項A", "選項B", "選項C", "選項D"], "answer": 正確選項的位置（0 到 3 的整數）, "source": {source_id}}}
要求：剛好 4 個不重複的選項，只有一個正確答案，正確答案必須能從筆記中找到根據。

筆記段落 [{source_id}]：
{text}"""


@dataclass
class ChatResult:
    reply: str
    action: str
    emotion: str
    sources: list = field(default_factory=list)   # 引用到的 Chunk 清單
    used_fallback: bool = False                   # True 表示這句是內建台詞
    tools_used: list = field(default_factory=list)


class CatAgent:
    def __init__(self, llm: LLMClient, pet: Pet, tool_ctx: tools.ToolContext,
                 rng: Optional[random.Random] = None,
                 log_file: Optional[Path] = config.AI_LOG_FILE):
        self.llm = llm
        self.pet = pet
        self.tool_ctx = tool_ctx
        self.rng = rng or random.Random()
        self.log_file = log_file
        self.history: list[dict] = []   # 最近幾輪對話（只留文字）

    # ---- 一般對話（含工具呼叫）----
    def chat(self, user_text: str) -> ChatResult:
        user_text = user_text.strip()[:300]   # 太長的輸入只取前 300 字
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *self.history,
            {"role": "user", "content": f"（貓的現況：{self.pet.describe()}）\n使用者說：{user_text}"},
        ]
        found: dict[int, Chunk] = {}    # 這次對話檢索到的筆記段落
        searched_notes = False
        tools_used: list[str] = []
        done_calls: dict[tuple, str] = {}   # 這次對話已執行過的（工具, 參數）→ 結果
        tool_rounds = 0
        retried = False
        outcome = "fallback"
        result = None

        try:
            while True:
                # 工具輪數用完後就不再提供工具，逼 AI 直接回答
                offer_tools = tools.TOOL_SCHEMAS if tool_rounds < config.MAX_TOOL_ROUNDS else None
                message = self.llm.chat(messages, tools=offer_tools)
                tool_calls = getattr(message, "tool_calls", None) or []

                if tool_calls and offer_tools:
                    tool_rounds += 1
                    names, results = [], []
                    for call in tool_calls:
                        key = (call.function.name, call.function.arguments or "")
                        if key in done_calls:
                            # 同樣的工具、同樣的參數已經做過（例如重複開番茄鐘），不再執行一次
                            names.append(call.function.name)
                            results.append(f"【{call.function.name}】剛剛已經做過了，結果同上：{done_calls[key]}")
                            continue
                        output, chunks = self._run_tool(call)
                        done_calls[key] = output
                        if call.function.name == "search_notes":
                            searched_notes = True
                        for chunk in chunks:
                            found[chunk.id] = chunk
                        tools_used.append(call.function.name)
                        names.append(call.function.name)
                        results.append(f"【{call.function.name}】{output}")
                    # 工具結果用一般文字交回給 AI，不送回「工具呼叫」格式的訊息。
                    # 原因：Gemini 要求送回工具呼叫時附上它的「思考簽章」，
                    # 但 aisuite 會把簽章丟掉，送回去就會被拒絕。用文字交回各家模型都能用。
                    messages.append({"role": "assistant",
                                     "content": f"（我呼叫了工具：{'、'.join(names)}）"})
                    messages.append({"role": "user",
                                     "content": "工具回傳的結果如下。請根據結果直接回覆 JSON，不要再呼叫同一個工具：\n"
                                                + "\n".join(results)})
                    continue

                # AI 給了最後的回覆，檢查格式
                max_chars = config.MAX_NOTE_REPLY_CHARS if found else config.MAX_REPLY_CHARS
                allowed = set(found) if searched_notes else None
                parsed, error = validator.parse_reply(message.content, max_chars, allowed)
                if parsed is not None:
                    outcome = "ok_after_retry" if retried else "ok"
                    result = ChatResult(parsed["reply"], parsed["action"], parsed["emotion"],
                                        [found[i] for i in parsed["sources"]],
                                        tools_used=tools_used)
                    break
                if retried:
                    outcome = "invalid"
                    break
                # 「反思」模式：把錯誤原因告訴 AI，讓它修正一次
                retried = True
                messages.append({"role": "assistant", "content": message.content or ""})
                messages.append({"role": "user",
                                 "content": f"你的回覆不合格：{error}。請只回覆修正後的 JSON 物件。"})
        except LLMUnavailable:
            outcome = "unavailable"

        if result is None:
            # 查過筆記卻沒有合格的回答時，寧可說找不到，也不要亂講
            if outcome == "unavailable":
                line = fallback_lines.pick_event_line("offline", self.rng)
            elif searched_notes:
                line = fallback_lines.pick_event_line("not_found", self.rng)
            else:
                line = fallback_lines.pick_line(self.pet.state, self.rng)
            result = ChatResult(line["reply"], line["action"], line["emotion"],
                                used_fallback=True, tools_used=tools_used)

        self._remember(user_text, result.reply)
        self._log("chat", outcome, tools_used)
        return result

    def _run_tool(self, call):
        """檢查並執行一個工具呼叫。不合法時把原因回傳給 AI，不執行。"""
        name = call.function.name
        try:
            args = json.loads(call.function.arguments or "{}")
        except (ValueError, TypeError):
            return "工具參數不是合法的 JSON", []
        error = tools.validate_tool_call(name, args, self.tool_ctx)
        if error:
            return f"工具呼叫被拒絕：{error}", []
        try:
            return tools.execute_tool(name, args, self.tool_ctx)
        except Exception as problem:
            return f"工具執行失敗：{type(problem).__name__}", []

    def _remember(self, user_text: str, reply: str) -> None:
        self.history.append({"role": "user", "content": user_text})
        self.history.append({"role": "assistant", "content": reply})
        self.history = self.history[-config.HISTORY_TURNS * 2:]

    # ---- 事件台詞（番茄鐘到點等）----
    def event_line(self, event: str, instruction: str) -> ChatResult:
        """讓 AI 依現況說一句話（不提供工具）；失敗就用該事件的內建台詞。"""
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"（貓的現況：{self.pet.describe()}）\n{instruction}"},
        ]
        outcome = "fallback"
        try:
            message = self.llm.chat(messages)
            parsed, _ = validator.parse_reply(message.content, config.MAX_REPLY_CHARS)
            if parsed is not None:
                self._log("event", "ok", [])
                return ChatResult(parsed["reply"], parsed["action"], parsed["emotion"])
            outcome = "invalid"
        except LLMUnavailable:
            outcome = "unavailable"
        self._log("event", outcome, [])
        line = fallback_lines.pick_event_line(event, self.rng)
        return ChatResult(line["reply"], line["action"], line["emotion"], used_fallback=True)

    # ---- 複習題 ----
    def make_quiz(self, chunk: Chunk) -> Optional[dict]:
        """請 AI 根據一段筆記出題。不合格時請它修正一次，仍失敗回傳 None。"""
        messages = [{"role": "user",
                     "content": QUIZ_PROMPT.format(source_id=chunk.id, text=chunk.text)}]
        outcome = "invalid"
        quiz = None
        try:
            for attempt in range(2):
                message = self.llm.chat(messages)
                quiz, error = validator.parse_quiz(message.content, chunk.id)
                if quiz is not None:
                    outcome = "ok" if attempt == 0 else "ok_after_retry"
                    quiz["source_text"] = chunk.source
                    break
                messages.append({"role": "assistant", "content": message.content or ""})
                messages.append({"role": "user",
                                 "content": f"你的題目不合格：{error}。請只回覆修正後的 JSON 物件。"})
        except LLMUnavailable:
            outcome = "unavailable"
        self._log("quiz", outcome, [])
        return quiz

    # ---- 紀錄：用來統計 AI 回應的合格率 ----
    def _log(self, kind: str, outcome: str, tools_used: list) -> None:
        """只記錄結果類別，不記錄對話內容。"""
        if self.log_file is None:
            return
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "kind": kind,
                 "outcome": outcome, "model": self.llm.last_model, "tools": tools_used}
        try:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass  # 寫紀錄失敗不影響聊天
