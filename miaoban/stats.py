"""讀書紀錄：記下每次完成的番茄，並統計最近幾天讀了多久。"""
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional


class StudyLog:
    def __init__(self, records: Optional[list] = None):
        # 每筆紀錄長這樣：{"date": "2026-11-12", "minutes": 25}
        self.records: list[dict] = []
        for item in records or []:
            # 存檔內容不可信任，格式不對的紀錄直接略過
            try:
                date.fromisoformat(item["date"])
                minutes = int(item["minutes"])
            except (KeyError, TypeError, ValueError):
                continue
            if minutes > 0:
                self.records.append({"date": item["date"], "minutes": minutes})

    def add(self, minutes: int, when: Optional[datetime] = None) -> None:
        """記下完成一個番茄。"""
        when = when or datetime.now()
        self.records.append({"date": when.date().isoformat(), "minutes": int(minutes)})

    def count_on(self, day: date) -> int:
        """某一天完成幾個番茄。"""
        return sum(1 for r in self.records if r["date"] == day.isoformat())

    def minutes_by_day(self, days: int, today: Optional[date] = None) -> dict[str, int]:
        """最近 days 天（含今天）每天的專注分鐘數，沒讀書的日子是 0。"""
        today = today or date.today()
        result = {}
        for offset in range(days - 1, -1, -1):
            day = (today - timedelta(days=offset)).isoformat()
            result[day] = sum(r["minutes"] for r in self.records if r["date"] == day)
        return result

    def summary(self, days: int, today: Optional[date] = None) -> str:
        """給 AI 和使用者看的文字摘要。"""
        by_day = self.minutes_by_day(days, today)
        total = sum(by_day.values())
        detail = "、".join(f"{d[5:]} {m} 分鐘" for d, m in by_day.items())
        return f"最近 {days} 天共專注 {total} 分鐘（{detail}）"

    def to_list(self) -> list:
        return list(self.records)


def save_week_chart(log: StudyLog, path: Path, today: Optional[date] = None) -> Path:
    """用 Matplotlib 畫出最近 7 天的專注分鐘數長條圖，存成圖片。"""
    import matplotlib
    matplotlib.use("Agg")  # 不開視窗，只存檔
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "PingFang TC", "Noto Sans CJK TC"]
    plt.rcParams["axes.unicode_minus"] = False

    by_day = log.minutes_by_day(7, today)
    labels = [d[5:] for d in by_day]
    fig, ax = plt.subplots(figsize=(6, 3.2))
    ax.bar(labels, list(by_day.values()), color="#f4a259")
    ax.set_ylabel("專注分鐘")
    ax.set_title(f"最近 7 天共專注 {sum(by_day.values())} 分鐘")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path
