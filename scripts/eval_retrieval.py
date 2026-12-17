"""評估筆記檢索的品質（不使用 AI 打分數，標準答案在 tests/eval/retrieval_questions.json）。

執行：python scripts/eval_retrieval.py
輸出兩個數字：
- 命中率：筆記裡有答案的問題，正確段落有沒有出現在前 3 名
- 拒答率：筆記裡沒有的問題，是不是真的什麼都沒找到

加上 --sweep 會掃描不同的相似度門檻（min_relevance），列出每個門檻的命中率、
拒答率與「誤放行」（筆記裡沒有卻回答）數量，用來說明為什麼選這個門檻。
題目很少，結果只能當作初步參考，不代表換成別的筆記也適用。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from miaoban import config          # noqa: E402
from miaoban.rag import NotesRAG    # noqa: E402

QUESTIONS = config.BASE_DIR / "tests" / "eval" / "retrieval_questions.json"


SWEEP_THRESHOLDS = [round(0.10 + 0.05 * i, 2) for i in range(13)]   # 0.10 ~ 0.70


def sweep(data, rag):
    """掃描門檻：先用最寬鬆的門檻取回所有分數，再模擬每個門檻的結果。"""
    rag.min_relevance = -1.0          # 不過濾，拿到原始分數
    in_scores = []                    # 每題：正確段落的最高分（沒進前 k 名就是 None）
    for item in data["in_notes"]:
        scores = [c.score for c in rag.search(item["question"])
                  if item["expected_file"] in c.source and item["expected_keyword"] in c.text]
        in_scores.append(max(scores) if scores else None)
    out_scores = []                   # 每題：所有段落的最高分
    for question in data["out_of_notes"]:
        chunks = rag.search(question)
        out_scores.append(max((c.score for c in chunks), default=-1.0))

    print(f"\n門檻掃描（目前設定 MIN_RELEVANCE = {config.MIN_RELEVANCE}）")
    print("門檻   命中率      拒答率     誤放行  F1")
    for t in SWEEP_THRESHOLDS:
        tp = sum(s is not None and s >= t for s in in_scores)
        fp = sum(s >= t for s in out_scores)
        tn = len(out_scores) - fp
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / len(in_scores)
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        mark = "  <- 目前" if abs(t - config.MIN_RELEVANCE) < 1e-9 else ""
        print(f"{t:.2f}  {tp:>2}/{len(in_scores)} {recall:>4.0%}  "
              f"{tn:>2}/{len(out_scores)} {tn / len(out_scores):>4.0%}  {fp:>4}   {f1:.2f}{mark}")
    print("命中率 = 有答案的題目中正確段落仍被放行的比例；誤放行 = 筆記沒有卻被放行的題數。")


def main():
    data = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    rag = NotesRAG()
    print(f"索引段落數：{rag.build_index()}")

    if "--sweep" in sys.argv:
        sweep(data, rag)
        return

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
