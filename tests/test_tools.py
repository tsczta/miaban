"""工具呼叫檢查的測試：AI 給的工具名稱和參數不合法時，一定要被擋下。"""
import random

import pytest

from miaoban import tools
from miaoban.pet import Pet
from miaoban.rag import Chunk
from tests.test_pomodoro import FakeClock


@pytest.fixture
def ctx():
    pet = Pet(now_fn=FakeClock(), rng=random.Random(1))
    notes = [Chunk(id=3, source="筆記.md 第 1 段", text="RAG 是檢索增強生成。", score=0.8)]
    return tools.ToolContext(pet=pet, search_notes=lambda q: notes if "RAG" in q else [],
                             weather_fn=lambda city: f"{city}：晴")


@pytest.mark.parametrize("name,args", [
    ("start_pomodoro", {"minutes": 25}),
    ("start_pomodoro", {"minutes": 5}),
    ("start_pomodoro", {"minutes": 60}),
    ("get_study_stats", {"days": 7}),
    ("get_weather", {"city": "台北市"}),      # 「台」會自動改成「臺」
    ("get_weather", {"city": "桃園市"}),
    ("search_notes", {"query": "什麼是 RAG"}),
])
def test_valid_calls_pass(ctx, name, args):
    assert tools.validate_tool_call(name, args, ctx) == ""


@pytest.mark.parametrize("name,args", [
    ("delete_files", {}),                      # 不在白名單
    ("set_fullness", {"value": 100}),          # AI 不能改數值
    ("start_pomodoro", {"minutes": 999}),
    ("start_pomodoro", {"minutes": 4}),
    ("start_pomodoro", {"minutes": "25"}),
    ("start_pomodoro", {"minutes": 25.5}),
    ("start_pomodoro", {"minutes": True}),
    ("start_pomodoro", {}),
    ("start_pomodoro", "25"),
    ("get_study_stats", {"days": 0}),
    ("get_study_stats", {"days": 30}),
    ("get_weather", {"city": "東京"}),
    ("get_weather", {"city": 123}),
    ("get_weather", {}),
    ("search_notes", {"query": ""}),
    ("search_notes", {"query": "   "}),
    ("search_notes", {"query": "字" * 101}),
    ("search_notes", {"query": None}),
])
def test_invalid_calls_are_rejected(ctx, name, args):
    assert tools.validate_tool_call(name, args, ctx) != ""


def test_cannot_start_pomodoro_while_focusing(ctx):
    ctx.pet.pomodoro.start(25)
    assert tools.validate_tool_call("start_pomodoro", {"minutes": 30}, ctx) != ""


def test_start_pomodoro_really_starts(ctx):
    output, chunks = tools.execute_tool("start_pomodoro", {"minutes": 40}, ctx)
    assert ctx.pet.pomodoro.focusing
    assert ctx.pet.pomodoro.remaining_seconds() == 40 * 60
    assert "40" in output and chunks == []


def test_tools_never_change_needs(ctx):
    before = ctx.pet.needs.to_dict()
    tools.execute_tool("start_pomodoro", {"minutes": 25}, ctx)
    tools.execute_tool("get_study_stats", {"days": 3}, ctx)
    tools.execute_tool("get_weather", {"city": "臺北市"}, ctx)
    tools.execute_tool("search_notes", {"query": "RAG"}, ctx)
    assert ctx.pet.needs.to_dict() == before


def test_search_notes_returns_numbered_chunks(ctx):
    output, chunks = tools.execute_tool("search_notes", {"query": "RAG 是什麼"}, ctx)
    assert "[3]" in output and chunks[0].id == 3


def test_search_notes_says_not_found(ctx):
    output, chunks = tools.execute_tool("search_notes", {"query": "珍珠奶茶"}, ctx)
    assert "找不到" in output and chunks == []


def test_schema_names_match_whitelist():
    assert tools.TOOL_NAMES == ["start_pomodoro", "get_study_stats", "get_weather", "search_notes"]
