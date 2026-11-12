"""評估筆記檢索的品質（不使用 AI 打分數，標準答案在 tests/eval/retrieval_questions.json）。

執行：python scripts/eval_retrieval.py
輸出兩個數字：
- 命中率：筆記裡有答案的問題，正確段落有沒有出現在前 3 名
- 拒答率：筆記裡沒有的問題，是不是真的什麼都沒找到
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from miaoban import config          # noqa: E402
from miaoban.rag import NotesRAG    # noqa: E402

QUESTIONS = config.BASE_DIR / "tests" / "eval" / "retrieval_questions.json"


def main():
    data = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    rag = NotesRAG()
    print(f"索引段落數：{rag.build_index()}")

    hits = 0
    for item in data["in_notes"]:
        chunks = rag.search(item["question"])
        hit = any(item["expected_file"] in c.source and item["expected_keyword"] in c.text
                  for c in chunks)
        hits += hit
        best = f"{chunks[0].score:.2f}" if chunks else "無"
        print(f"{'O' if hit else 'X'} 最高相似度 {best}  {item['question']}")
    total = len(data["in_notes"])
    print(f"命中率（前 {config.TOP_K} 名）：{hits}/{total} = {hits / total:.0%}\n")

    rejected = 0
    for question in data["out_of_notes"]:
        chunks = rag.search(question)
        rejected += not chunks
        best = f"{chunks[0].score:.2f}" if chunks else "無"
        print(f"{'O' if not chunks else 'X'} 最高相似度 {best}  {question}")
    total = len(data["out_of_notes"])
    print(f"拒答率：{rejected}/{total} = {rejected / total:.0%}")


if __name__ == "__main__":
    main()
