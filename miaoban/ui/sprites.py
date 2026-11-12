"""貓咪圖片：用程式一格一格畫出像素風的貓，不使用外部圖檔。

所以沒有素材授權問題（圖是這支程式自己畫的）。
做法：在 32×32 的小畫布上用色塊畫貓，再放大 5 倍，保留像素顆粒感。
每個動作有幾張「影格」，輪流顯示就變成動畫。
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

GRID = 32      # 小畫布的邊長（格）
SCALE = 5      # 放大倍數
SIZE = GRID * SCALE

ORANGE = QColor("#f4a259")
DARK = QColor("#c9742f")     # 條紋與輪廓
CREAM = QColor("#fff3e0")    # 肚子和腳掌
BLACK = QColor("#3a2e2a")
PINK = QColor("#ff8fa3")
BLUE = QColor("#8ecae6")


def _new_canvas():
    image = QImage(GRID, GRID, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    return image


def _rect(p: QPainter, x, y, w, h, color):
    p.fillRect(int(x), int(y), int(w), int(h), color)


def _head(p: QPainter, x, y, eyes="open"):
    """畫頭。(x, y) 是頭的左上角，頭大小約 16×12。"""
    # 耳朵
    _rect(p, x + 1, y - 3, 2, 3, ORANGE)
    _rect(p, x + 3, y - 2, 2, 2, ORANGE)
    _rect(p, x + 13, y - 3, 2, 3, ORANGE)
    _rect(p, x + 11, y - 2, 2, 2, ORANGE)
    _rect(p, x + 2, y - 2, 1, 2, PINK)
    _rect(p, x + 13, y - 2, 1, 2, PINK)
    # 臉
    _rect(p, x + 1, y, 14, 12, ORANGE)
    _rect(p, x, y + 2, 16, 8, ORANGE)
    # 額頭條紋
    _rect(p, x + 7, y, 2, 2, DARK)
    _rect(p, x + 4, y, 1, 2, DARK)
    _rect(p, x + 11, y, 1, 2, DARK)
    # 嘴邊
    _rect(p, x + 5, y + 7, 6, 4, CREAM)
    _rect(p, x + 7, y + 7, 2, 1, PINK)   # 鼻子
    # 眼睛
    if eyes == "open":
        _rect(p, x + 3, y + 4, 2, 3, BLACK)
        _rect(p, x + 11, y + 4, 2, 3, BLACK)
    elif eyes == "closed":
        _rect(p, x + 3, y + 6, 3, 1, BLACK)
        _rect(p, x + 10, y + 6, 3, 1, BLACK)
    elif eyes == "happy":      # ^ ^
        _rect(p, x + 3, y + 5, 1, 1, BLACK)
        _rect(p, x + 4, y + 4, 1, 1, BLACK)
        _rect(p, x + 5, y + 5, 1, 1, BLACK)
        _rect(p, x + 10, y + 5, 1, 1, BLACK)
        _rect(p, x + 11, y + 4, 1, 1, BLACK)
        _rect(p, x + 12, y + 5, 1, 1, BLACK)
    elif eyes == "sad":
        _rect(p, x + 3, y + 5, 2, 2, BLACK)
        _rect(p, x + 11, y + 5, 2, 2, BLACK)
        _rect(p, x + 2, y + 3, 3, 1, DARK)
        _rect(p, x + 11, y + 3, 3, 1, DARK)


def _sitting(eyes="open", bob=0, tail_up=False, paws=(0, 0), extra=None):
    """坐著的貓。bob：整隻往上移幾格；paws：左右腳抬高幾格。"""
    image = _new_canvas()
    p = QPainter(image)
    y = 6 - bob
    # 尾巴
    if tail_up:
        _rect(p, 24, y + 10, 2, 10, ORANGE)
        _rect(p, 25, y + 8, 2, 3, DARK)
    else:
        _rect(p, 23, y + 19, 5, 2, ORANGE)
        _rect(p, 27, y + 17, 2, 3, DARK)
    # 身體
    _rect(p, 9, y + 11, 14, 12, ORANGE)
    _rect(p, 12, y + 13, 8, 9, CREAM)
    _rect(p, 9, y + 14, 2, 1, DARK)
    _rect(p, 21, y + 16, 2, 1, DARK)
    # 腳掌
    _rect(p, 10, y + 22 - paws[0], 4, 3, CREAM)
    _rect(p, 18, y + 22 - paws[1], 4, 3, CREAM)
    _head(p, 8, y, eyes)
    if extra:
        extra(p)
    p.end()
    return image


def _sleeping(frame: int):
    image = _new_canvas()
    p = QPainter(image)
    breathe = frame % 2
    # 趴著的身體
    _rect(p, 8, 20 - breathe, 20, 9 + breathe, ORANGE)
    _rect(p, 6, 22, 24, 7, ORANGE)
    _rect(p, 14, 20 - breathe, 2, 2, DARK)
    _rect(p, 19, 20 - breathe, 2, 2, DARK)
    _rect(p, 26, 26, 4, 2, DARK)          # 尾巴尖
    _head(p, 3, 17, "closed")
    # Zzz
    if frame % 2 == 0:
        _rect(p, 21, 10, 3, 1, BLUE)
        _rect(p, 22, 11, 1, 1, BLUE)
        _rect(p, 21, 12, 3, 1, BLUE)
    else:
        _rect(p, 24, 5, 4, 1, BLUE)
        _rect(p, 26, 6, 1, 1, BLUE)
        _rect(p, 25, 7, 1, 1, BLUE)
        _rect(p, 24, 8, 4, 1, BLUE)
    p.end()
    return image


def _stretching(frame: int):
    """伸懶腰：身體拉長、雙手舉高。"""
    image = _new_canvas()
    p = QPainter(image)
    lift = 2 if frame % 2 == 0 else 3
    _rect(p, 24, 12, 2, 10, ORANGE)       # 尾巴
    _rect(p, 10, 14 - lift, 12, 15 + lift, ORANGE)
    _rect(p, 13, 16 - lift, 6, 12 + lift, CREAM)
    _rect(p, 10, 27, 4, 3, CREAM)
    _rect(p, 18, 27, 4, 3, CREAM)
    _head(p, 8, 6 - lift, "happy")
    # 舉高的手
    _rect(p, 5, 3 - lift + 2, 3, 8, ORANGE)
    _rect(p, 24, 3 - lift + 2, 3, 8, ORANGE)
    _rect(p, 5, 2 - lift + 2, 3, 2, CREAM)
    _rect(p, 24, 2 - lift + 2, 3, 2, CREAM)
    p.end()
    return image


def _heart(x, y):
    def draw(p):
        _rect(p, x, y, 2, 2, PINK)
        _rect(p, x + 3, y, 2, 2, PINK)
        _rect(p, x, y + 1, 5, 2, PINK)
        _rect(p, x + 1, y + 3, 3, 1, PINK)
        _rect(p, x + 2, y + 4, 1, 1, PINK)
    return draw


def _dots(count):
    def draw(p):
        for i in range(count):
            _rect(p, 25 + i * 2, 4, 1, 1, BLACK)
    return draw


def _to_pixmap(image: QImage) -> QPixmap:
    # FastTransformation 不做平滑，放大後才會是清楚的像素格子
    return QPixmap.fromImage(image.scaled(SIZE, SIZE, Qt.KeepAspectRatio, Qt.FastTransformation))


def build_frames() -> dict:
    """產生每個動作的影格。需要先建立 QApplication 才能呼叫。"""
    frames = {
        "idle": [_sitting("open"), _sitting("open"), _sitting("open"), _sitting("closed")],
        "walk": [_sitting("open", bob=1, paws=(2, 0), tail_up=True),
                 _sitting("open", bob=0, paws=(0, 2), tail_up=True)],
        "sleep": [_sleeping(0), _sleeping(1)],
        "stretch": [_stretching(0), _stretching(1)],
        "purr": [_sitting("happy", extra=_heart(26, 2)),
                 _sitting("happy", bob=1, extra=_heart(26, 0))],
        "beg": [_sitting("sad", paws=(3, 0)), _sitting("sad", paws=(0, 0))],
        "hungry": [_sitting("sad", extra=_dots(1)), _sitting("sad", extra=_dots(3))],
    }
    return {name: [_to_pixmap(img) for img in images] for name, images in frames.items()}
