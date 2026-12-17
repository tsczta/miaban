"""AI 大腦的測試：用「假的 AI」照劇本回話，不必連網，也不會用到額度。

重點是確認：不管 AI 回什麼（或完全連不上），貓最後一定會說一句話，
而且不合法的工具呼叫、編造的出處都不會被採用。
"""
import json
import random
from types import SimpleNamespace

import pytest

from miaoban import fallback_lines, tools
from miaoban.agent import CatAgent
from miaoban.llm_client import LLMClient, LLMUnavailable
from miaoban.pet import Pet
from miaoban.rag import Chunk
from tests.test_pomodoro import FakeClock

NOTE = Chunk(id=3, source="第09週_RAG.md 第 2 段", text="RAG 是檢索增強生成。", score=0.8)


def say(reply="喵～加油！", action="purr", emotion="happy", sources=None):
    """假 AI 的一則文字回覆。"""
    data = {"reply": reply, "action": action, "emotion": emotion, "sources": sources or []}
    return SimpleNamespace(content=json.dumps(data, ensure_ascii=False), tool_calls=None)


def call(name, **args):
    """假 AI 的一則工具呼叫。"""
    function = SimpleNamespace(name=name, arguments=json.dumps(args, ensure_ascii=False))
    return SimpleNamespace(content=None,
                           tool_calls=[SimpleNamespace(id="call_1", function=function)])


class FakeLLM:
    """照順序回傳事先寫好的訊息；劇本裡放例外就會丟出例外。"""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []          # 記下每次收到的 (messages, tools)
        self.last_model = "fake"

    def chat(self, messages, tools=None):
        self.calls.append((list(messages), tools))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_agent(script):
    pet = Pet(now_fn=FakeClock(), rng=random.Random(1))
    ctx = tools.ToolContext(pet=pet, search_notes=lambda q: [NOTE] if "RAG" in q else [],
                            weather_fn=lambda city: f"{city}：晴")
    llm = FakeLLM(script)
    return CatAgent(llm, pet, ctx, rng=random.Random(1), log_file=None), llm, pet


def all_fallback_replies():
    lines = list(fallback_lines.LINES.values()) + list(fallback_lines.EVENT_LINES.values())
    return {reply for group in lines for reply, _, _ in group}


def test_good_reply_is_used():
    agent, llm, _ = make_agent([say("喵～你好！")])
    result = agent.chat("哈囉")
    assert result.reply == "喵～你好！"
    assert result.action == "purr"
    assert not result.used_fallback
    assert len(llm.calls) == 1


def test_prompt_contains_cat_status_and_user_text():
    agent, llm, pet = make_agent([say()])
    pet.needs.fullness = 12
    agent.chat("你餓嗎")
    last_message = llm.calls[0][0][-1]["content"]
    assert "飽足 12/100" in last_message and "你餓嗎" in last_message


def test_bad_format_gets_one_retry_with_reason():
    bad = SimpleNamespace(content="喵喵喵（不是 JSON）", tool_calls=None)
    agent, llm, _ = make_agent([bad, say("修正好了喵")])
    result = agent.chat("哈囉")
    assert result.reply == "修正好了喵" and not result.used_fallback
    # 第二次呼叫時，錯誤原因有告訴 AI
    assert "不合格" in llm.calls[1][0][-1]["content"]


def test_two_bad_replies_fall_back_to_builtin_line():
    bad = SimpleNamespace(content='{"reply": "喵", "action": "fly", "emotion": "happy"}',
                          tool_calls=None)
    agent, llm, _ = make_agent([bad, bad])
    result = agent.chat("哈囉")
    assert result.used_fallback
    assert result.reply in all_fallback_replies()
    assert len(llm.calls) == 2      # 只重試一次，不會一直問


def test_ai_unavailable_falls_back():
    agent, _, _ = make_agent([LLMUnavailable("斷線")])
    result = agent.chat("哈囉")
    assert result.used_fallback and result.reply in all_fallback_replies()


def test_tool_call_starts_pomodoro():
    agent, llm, pet = make_agent([call("start_pomodoro", minutes=40), say("開始 40 分鐘喵！")])
    result = agent.chat("幫我讀 40 分鐘")
    assert pet.pomodoro.focusing
    assert pet.pomodoro.remaining_seconds() == 40 * 60
    assert result.tools_used == ["start_pomodoro"]
    # 工具結果有回傳給 AI
    tool_message = llm.calls[1][0][-1]
    assert tool_message["role"] == "user" and "已開始 40 分鐘" in tool_message["content"]
    # 不送回「工具呼叫」格式的訊息（Gemini 會要求思考簽章，aisuite 給不出來）
    assert all("tool_calls" not in m and m["role"] != "tool" for m in llm.calls[1][0])


def test_repeated_tool_call_runs_only_once():
    # 有些模型會把同一個工具呼叫兩次；第二次不能再開一次番茄鐘
    agent, llm, pet = make_agent([call("start_pomodoro", minutes=25),
                                  call("start_pomodoro", minutes=25),
                                  say("開始 25 分鐘喵！")])
    result = agent.chat("幫我讀 25 分鐘")
    assert result.tools_used == ["start_pomodoro"]
    assert pet.pomodoro.remaining_seconds() == 25 * 60
    second = llm.calls[2][0][-1]["content"]
    assert "剛剛已經做過了" in second and "已開始 25 分鐘" in second
    assert result.reply == "開始 25 分鐘喵！"


def test_invalid_tool_arguments_are_blocked():
    agent, llm, pet = make_agent([call("start_pomodoro", minutes=999), say("最多 60 分鐘喵")])
    result = agent.chat("幫我讀 999 分鐘")
    assert not pet.pomodoro.focusing            # 沒有被啟動
    assert "被拒絕" in llm.calls[1][0][-1]["content"]
    assert result.reply == "最多 60 分鐘喵"


def test_unknown_tool_is_blocked():
    agent, llm, pet = make_agent([call("set_fullness", value=100), say()])
    before = pet.needs.to_dict()
    agent.chat("把你餵飽")
    assert pet.needs.to_dict() == before
    assert "被拒絕" in llm.calls[1][0][-1]["content"]


def test_broken_tool_arguments_do_not_crash():
    function = SimpleNamespace(name="start_pomodoro", arguments="{minutes: 壞掉")
    broken = SimpleNamespace(content=None,
                             tool_calls=[SimpleNamespace(id="x", function=function)])
    agent, _, pet = make_agent([broken, say()])
    result = agent.chat("開始")
    assert not pet.pomodoro.focusing and result.reply


def test_tool_rounds_are_limited():
    # AI 一直要呼叫工具：最多 3 輪，之後不再提供工具，最後用內建台詞
    script = [call("get_study_stats", days=7)] * 5
    agent, llm, _ = make_agent(script)
    result = agent.chat("我讀多久了")
    assert result.used_fallback
    assert len(llm.calls) == 5                  # 3 輪工具 + 1 次回覆 + 1 次重試
    assert llm.calls[2][1] is not None          # 前 3 次有提供工具
    assert llm.calls[3][1] is None              # 第 4 次起不提供


def test_note_answer_with_real_source():
    agent, _, _ = make_agent([call("search_notes", query="RAG 是什麼"),
                              say("RAG 是檢索增強生成喵。", sources=[3])])
    result = agent.chat("RAG 是什麼？")
    assert not result.used_fallback
    assert [c.source for c in result.sources] == ["第09週_RAG.md 第 2 段"]


def test_made_up_source_is_never_shown():
    fake = say("RAG 是一種貓罐頭喵。", sources=[99])
    agent, _, _ = make_agent([call("search_notes", query="RAG 是什麼"), fake, fake])
    result = agent.chat("RAG 是什麼？")
    assert result.used_fallback
    assert result.reply in {r for r, _, _ in fallback_lines.EVENT_LINES["not_found"]}
    assert result.sources == []


def test_history_keeps_only_recent_turns():
    agent, llm, _ = make_agent([say(f"第 {i} 句") for i in range(8)])
    for i in range(8):
        agent.chat(f"問題 {i}")
    assert len(agent.history) == 8              # 4 輪 × 2 則
    assert agent.history[0]["content"] == "問題 4"


def test_event_line_uses_ai_or_falls_back():
    agent, _, _ = make_agent([say("休息一下喵！", action="stretch")])
    assert agent.event_line("focus_done", "提醒休息").reply == "休息一下喵！"
    agent, _, _ = make_agent([LLMUnavailable("斷線")])
    result = agent.event_line("focus_done", "提醒休息")
    assert result.used_fallback
    assert result.reply in {r for r, _, _ in fallback_lines.EVENT_LINES["focus_done"]}


QUIZ = {"question": "RAG 的全名是？", "options": ["檢索增強生成", "遞迴網路", "注意力", "詞嵌入"],
        "answer": 0, "source": 3}


def quiz_message(**changes):
    return SimpleNamespace(content=json.dumps({**QUIZ, **changes}, ensure_ascii=False),
                           tool_calls=None)


def test_quiz_is_checked_and_retried_once():
    agent, llm, _ = make_agent([quiz_message(answer=7), quiz_message()])
    quiz = agent.make_quiz(NOTE)
    assert quiz["answer"] == 0 and quiz["source_text"] == NOTE.source
    assert len(llm.calls) == 2


def test_quiz_gives_up_after_two_bad_tries():
    agent, _, _ = make_agent([quiz_message(source=99), quiz_message(options=["只有一個"])])
    assert agent.make_quiz(NOTE) is None


def test_quiz_returns_none_when_ai_unavailable():
    agent, _, _ = make_agent([LLMUnavailable("斷線")])
    assert agent.make_quiz(NOTE) is None


# ---- LLMClient：備援與逾時 ----
def fake_response(text):
    message = SimpleNamespace(content=text, tool_calls=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_client_switches_to_backup_model():
    def create(model, **kwargs):
        if model == "a:first":
            raise RuntimeError("額度用完")
        return fake_response("ok")

    client = LLMClient(models=["a:first", "b:second"], create_fn=create)
    assert client.chat([{"role": "user", "content": "hi"}]).content == "ok"
    assert client.last_model == "b:second"


def test_client_raises_when_all_models_fail():
    def create(**kwargs):
        raise RuntimeError("斷線")

    client = LLMClient(models=["a:first", "b:second"], create_fn=create)
    with pytest.raises(LLMUnavailable):
        client.chat([{"role": "user", "content": "hi"}])


def test_client_times_out():
    import time

    def create(**kwargs):
        time.sleep(1)
        return fake_response("太慢了")

    client = LLMClient(models=["a:slow"], timeout=0.1, create_fn=create)
    with pytest.raises(LLMUnavailable):
        client.chat([{"role": "user", "content": "hi"}])


def test_backup_model_still_works_after_others_hang():
    # 前兩個模型卡住不回應（逾時後執行緒還卡著），第三個模型仍然要能馬上用，而且連續兩次都可以
    import threading
    release = threading.Event()

    def create(model, **kwargs):
        if model != "c:ok":
            release.wait(5)                       # 模擬卡在網路上
        return fake_response("ok")

    client = LLMClient(models=["a:hang", "b:hang", "c:ok"], timeout=0.2, create_fn=create)
    try:
        for _ in range(2):
            assert client.chat([{"role": "user", "content": "hi"}]).content == "ok"
            assert client.last_model == "c:ok"
    finally:
        release.set()                             # 讓卡住的執行緒結束


def test_client_with_no_models_raises():
    with pytest.raises(LLMUnavailable):
        LLMClient(models=[], create_fn=lambda **k: None).chat([])
