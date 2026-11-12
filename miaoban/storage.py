"""存檔與讀檔：用 JSON 檔案把資料留在本機。"""
import json
import os
from pathlib import Path


def save_json(path: Path, data: dict) -> None:
    """先寫到暫存檔再改名，避免寫到一半當機把舊存檔弄壞。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(temp, path)


def load_json(path: Path) -> dict:
    """讀檔。檔案不存在、壞掉或內容不是字典時回傳空字典，程式照常啟動。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}
