"""AI 輸出檢查的測試：各種壞掉的輸出都不能讓程式當掉，也不能被採用。"""
import json

import pytest

from miaoban.validator import parse_quiz, parse_reply

GOOD = {"reply": "喵～加油！", "action": "purr", "emotion": "happy", "sources": []}


def as_text(**changes):
    data = {**GOOD, **changes}
    return json.dumps(data, ensure_ascii=False)


def test_good_reply_passes():
    parsed, error = parse_reply(as_text())
    assert error == ""
    assert parsed == GOOD


def test_json_inside_code_fence_passes():
    parsed, _ = parse_reply("好的：\n```json\n" + as_text() + "\n```")
    assert parsed["reply"] == "喵～加油！"


@pytest.mark.parametrize("bad", [
    "", "   ", None, 123, "喵喵喵", "{reply: 沒有引號}", "[1, 2, 3]", '{"reply": "少一個括號"',
])
def test_not_json_is_rejected(bad):
    parsed, error = parse_reply(bad)
    assert parsed is None and error


@pytest.mark.parametrize("changes", [
    {"reply": ""}, {"reply": "   "}, {"reply": 123}, {"reply": None},
    {"reply": "喵" * 61},                       # 超過 60 字
    {"action": "fly"}, {"action": None}, {"action": ["purr"]},   # 沒有這個動畫
    {"emotion": "angry"}, {"emotion": 5},
])
def test_bad_fields_are_rejected(changes):
    parsed, error = parse_reply(as_text(**changes))
    assert parsed is None and error


def test_missing_field_is_rejected():
    parsed, _ = parse_reply('{"reply": "喵", "action": "idle"}')
    assert parsed is None


def test_reply_of_exactly_60_chars_passes():
    parsed, _ = parse_reply(as_text(reply="喵" * 60))
    assert parsed is not None


def test_note_answers_may_be_longer():
    text = as_text(reply="喵" * 150, sources=[2])
    assert parse_reply(text, max_chars=150, allowed_sources={2})[0] is not None
    assert parse_reply(text, max_chars=60, allowed_sources={2})[0] is None


def test_made_up_source_is_rejected():
    # 檢索到的是 1、2、3，AI 卻引用 9 → 編造出處
    parsed, error = parse_reply(as_text(sources=[1, 9]), allowed_sources={1, 2, 3})
    assert parsed is None and "9" in error


@pytest.mark.parametrize("sources", ["1", [1.5], ["1"], [True], {"a": 1}])
def test_malformed_sources_are_rejected(sources):
    parsed, _ = parse_reply(as_text(sources=sources), allowed_sources={1})
    assert parsed is None


def test_sources_ignored_when_notes_not_searched():
    parsed, _ = parse_reply(as_text(sources=[5]))
    assert parsed["sources"] == []


QUIZ = {"question": "RAG 是什麼的縮寫？", "options": ["甲", "乙", "丙", "丁"],
        "answer": 1, "source": 7}


def quiz_text(**changes):
    return json.dumps({**QUIZ, **changes}, ensure_ascii=False)


def test_good_quiz_passes():
    quiz, error = parse_quiz(quiz_text(), source_id=7)
    assert error == "" and quiz == QUIZ


@pytest.mark.parametrize("changes", [
    {"question": ""}, {"question": "題" * 121},
    {"options": ["甲", "乙", "丙"]}, {"options": ["甲", "乙", "丙", "丁", "戊"]},
    {"options": ["甲", "甲", "丙", "丁"]}, {"options": ["甲", "", "丙", "丁"]},
    {"options": "甲乙丙丁"}, {"options": ["甲", 2, "丙", "丁"]},
    {"answer": 4}, {"answer": -1}, {"answer": "1"}, {"answer": True}, {"answer": 1.5},
    {"source": 8}, {"source": None},
])
def test_bad_quiz_is_rejected(changes):
    quiz, error = parse_quiz(quiz_text(**changes), source_id=7)
    assert quiz is None and error
