"""把貓咪所有動作的影格排成一張圖，方便檢查外觀。

執行方式：python scripts/preview_sprites.py
輸出：data/sprites_preview.png（每一列是一個動作）
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from miaoban import config
from miaoban.ui import sprites


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv)   # 畫圖前要先有 QApplication
    images = sprites.build_images()
    cell = sprites.SIZE * sprites.RENDER_SCALE
    columns = max(len(frames) for frames in images.values())
    sheet = QImage(cell * columns, cell * len(images), QImage.Format_ARGB32_Premultiplied)
    sheet.fill(QColor("#e9eef2"))          # 淺灰底色，比較看得出輪廓
    painter = QPainter(sheet)
    for row, (name, frames) in enumerate(images.items()):
        for column, image in enumerate(frames):
            painter.drawImage(column * cell, row * cell, image)
        painter.drawText(8, row * cell + 20, name)
    painter.end()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = config.DATA_DIR / "sprites_preview.png"
    sheet.save(str(path))
    print(f"已輸出 {path}")
    del app


if __name__ == "__main__":
    main()
