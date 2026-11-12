"""RAG 流程的測試。

這裡用「假的嵌入模型」（數每個字出現幾次），測試的是切段、編號、存取、門檻這些流程，
不需要下載真正的模型。真正的檢索品質用 scripts/eval_retrieval.py 另外評估。
"""
import math
import random

import pytest

from miaoban.rag import NotesRAG


class FakeEmbeddings:
    """把文字變成 512 維的向量：每個字依字碼落在某一格，出現一次就加 1。"""

    def _embed(self, text):
        vector = [0.0] * 512
        for char in text:
            if not char.isspace():
                vector[ord(char) % 512] += 1.0
        length = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / length for v in vector]

    def embed_documents(self, texts):
        return [self._embed(t) for t in texts]

    def embed_query(self, text):
        return self._embed(text)


@pytest.fixture
def rag(tmp_path):
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "cats.md").write_text(
        "貓咪每天需要睡十二到十六個小時，所以常常看到牠們在睡覺。\n\n"
        "貓咪用呼嚕聲表達放鬆和開心，有時候也用來安撫自己。", encoding="utf-8")
    (notes / "rag.txt").write_text(
        "檢索增強生成會先找出相關段落，再交給語言模型回答問題。", encoding="utf-8")
    (notes / "ignore.docx").write_text("這個副檔名不支援", encoding="utf-8")
    return NotesRAG(notes_dir=notes, chroma_dir=tmp_path / "chroma",
                    embeddings=FakeEmbeddings(), chunk_size=40, chunk_overlap=0,
                    min_relevance=0.5)


def test_build_index_counts_chunks(rag):
    assert rag.build_index() == 3      # cats.md 兩段 + rag.txt 一段，docx 被略過


def test_search_finds_right_chunk_with_source(rag):
    rag.build_index()
    chunks = rag.search("貓咪每天需要睡幾個小時")
    assert chunks, "應該要找得到"
    assert chunks[0].source == "cats.md 第 1 段"
    assert "十二到十六" in chunks[0].text
    assert 0.5 <= chunks[0].score <= 1.0


def test_unrelated_question_returns_nothing(rag):
    rag.build_index()
    assert rag.search("How to apply for a passport?") == []


def test_chunk_ids_are_unique(rag):
    rag.build_index()
    data = rag._get_store().get()
    ids = [m["id"] for m in data["metadatas"]]
    assert sorted(ids) == [1, 2, 3]


def test_index_is_not_rebuilt_when_notes_unchanged(rag):
    rag.build_index()
    added = []
    store = rag._get_store()
    original = store.add_texts
    store.add_texts = lambda *a, **k: added.append(1) or original(*a, **k)
    assert rag.build_index() == 3
    assert added == []                 # 沒有重新寫入


def test_index_updates_when_note_added(rag):
    rag.build_index()
    (rag.notes_dir / "new.md").write_text("番茄鐘是專注二十五分鐘再休息五分鐘的方法。",
                                          encoding="utf-8")
    assert rag.build_index() == 4
    assert rag.search("番茄鐘是專注二十五分鐘")[0].source == "new.md 第 1 段"


def test_index_updates_when_note_removed(rag):
    rag.build_index()
    (rag.notes_dir / "rag.txt").unlink()
    assert rag.build_index() == 2
    assert all("rag.txt" not in c.source for c in rag.search("檢索增強生成會先找出相關段落"))


def test_empty_notes_folder(tmp_path):
    empty = NotesRAG(notes_dir=tmp_path / "none", chroma_dir=tmp_path / "chroma",
                     embeddings=FakeEmbeddings())
    assert empty.build_index() == 0
    assert empty.search("任何問題") == []
    assert empty.random_chunk(random.Random(0)) is None


def test_random_chunk_skips_short_ones(rag):
    rag.build_index()
    chunk = rag.random_chunk(random.Random(0), min_chars=27)
    assert chunk is not None and len(chunk.text) >= 27
    assert rag.random_chunk(random.Random(0), min_chars=1000) is None
