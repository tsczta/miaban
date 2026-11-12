"""統計 AI 回應的合格率（讀取 data/ai_log.jsonl，裡面只有結果類別，沒有對話內容）。

執行：python scripts/ai_pass_rate.py
結果類別：ok（一次合格）、ok_after_retry（修正後合格）、invalid（修正後仍不合格）、
unavailable（連不上 AI）。
"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from miaoban import config  # noqa: E402


def main():
    if not config.AI_LOG_FILE.exists():
        print("還沒有紀錄，先跟貓聊幾句再來看。")
        return
    counts = Counter()
    for line in config.AI_LOG_FILE.read_text(encoding="utf-8").splitlines():
        try:
            counts[json.loads(line)["outcome"]] += 1
        except (ValueError, KeyError, TypeError):
            continue
    total = sum(counts.values())
    answered = total - counts["unavailable"]
    print(f"總呼叫次數：{total}")
    for outcome, count in counts.most_common():
        print(f"  {outcome}: {count}")
    if answered:
        print(f"一次合格率：{counts['ok'] / answered:.0%}")
        print(f"含修正後合格率：{(counts['ok'] + counts['ok_after_retry']) / answered:.0%}")


if __name__ == "__main__":
    main()
