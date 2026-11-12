"""AI 可以使用的工具（第 10 週 AI Agent 的「工具呼叫」設計模式）。

重點：AI 只能「提出」要用哪個工具和參數，真正執行前一定先經過 validate_tool_call 檢查。
- 工具不在白名單 → 拒絕
- 參數型別或範圍不對 → 拒絕
工具只能讀資料或啟動計時，不能修改貓的飽足、心情、精力。
"""
from dataclasses import dataclass
from typing import Callable, Optional

from . import config
from .pet import Pet
from .weather import CITIES, get_weather, normalize_city

# 給 AI 看的工具說明（OpenAI 的 function calling 格式，AISuite 會轉給各家服務）
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "start_pomodoro",
            "description": "使用者要求開始專注讀書時使用，啟動番茄鐘。",
            "parameters": {
                "type": "object",
                "properties": {
                    "minutes": {"type": "integer",
                                "description": "專注幾分鐘，5 到 60 之間，沒說就用 25"},
                },
                "required": ["minutes"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_study_stats",
            "description": "查詢使用者最近幾天的讀書（專注）時間。",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "description": "要看最近幾天，1 到 7 之間"},
                },
                "required": ["days"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查詢台灣某個縣市的天氣預報。",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "縣市全名，例如 臺北市、桃園市"},
                },
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_notes",
            "description": "使用者問課業、筆記、講義內容相關的問題時使用，從他的讀書筆記中找相關段落。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "要搜尋的問題或關鍵字"},
                },
                "required": ["query"],
            },
        },
    },
]

TOOL_NAMES = [t["function"]["name"] for t in TOOL_SCHEMAS]


@dataclass
class ToolContext:
    """執行工具時需要用到的東西。"""
    pet: Pet
    search_notes: Optional[Callable[[str], list]] = None   # RAG 的搜尋函式
    weather_fn: Callable[[str], str] = get_weather


def _is_int(value) -> bool:
    # bool 是 int 的子類別，True 不應該被當成 1 分鐘
    return isinstance(value, int) and not isinstance(value, bool)


def validate_tool_call(name, args, ctx: ToolContext) -> str:
    """檢查工具呼叫。合法回傳空字串，不合法回傳原因（會告訴 AI）。"""
    if name not in TOOL_NAMES:
        return f"沒有 {name} 這個工具，可用的工具只有 {TOOL_NAMES}"
    if not isinstance(args, dict):
        return "工具參數必須是 JSON 物件"

    if name == "start_pomodoro":
        minutes = args.get("minutes")
        if not _is_int(minutes):
            return "minutes 必須是整數"
        if not config.MIN_FOCUS_MINUTES <= minutes <= config.MAX_FOCUS_MINUTES:
            return f"minutes 必須在 {config.MIN_FOCUS_MINUTES}–{config.MAX_FOCUS_MINUTES} 之間"
        if ctx.pet.pomodoro.focusing:
            return "使用者已經在專注中，不能重複開始"

    elif name == "get_study_stats":
        days = args.get("days")
        if not _is_int(days) or not 1 <= days <= 7:
            return "days 必須是 1–7 的整數"

    elif name == "get_weather":
        if normalize_city(args.get("city")) not in CITIES:
            return "city 必須是台灣的縣市全名，例如 臺北市"

    elif name == "search_notes":
        query = args.get("query")
        if not isinstance(query, str) or not query.strip():
            return "query 必須是非空白的文字"
        if len(query) > 100:
            return "query 不能超過 100 字"

    return ""


def execute_tool(name: str, args: dict, ctx: ToolContext):
    """執行已通過檢查的工具。回傳 (給 AI 看的結果文字, 檢索到的筆記段落清單)。"""
    if name == "start_pomodoro":
        ctx.pet.pomodoro.start(args["minutes"])
        return f"已開始 {args['minutes']} 分鐘的番茄鐘", []

    if name == "get_study_stats":
        return ctx.pet.log.summary(args["days"]), []

    if name == "get_weather":
        return ctx.weather_fn(normalize_city(args["city"])), []

    if name == "search_notes":
        if ctx.search_notes is None:
            return "筆記功能目前無法使用", []
        chunks = ctx.search_notes(args["query"].strip())
        if not chunks:
            return "筆記裡找不到相關內容。請直接告訴使用者找不到，不要自己編答案。", []
        lines = [f"[{c.id}]（{c.source}）{c.text}" for c in chunks]
        return ("找到以下筆記段落，回答時只能根據這些內容，並在 sources 填上用到的編號：\n"
                + "\n".join(lines)), chunks

    raise ValueError(f"未知的工具：{name}")
