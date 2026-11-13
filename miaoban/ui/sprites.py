"""貓咪圖片：用程式畫出圓滾滾的橘貓，不使用外部圖檔。

所以沒有素材授權問題（圖是這支程式自己畫的）。
做法：用 QPainter 的向量繪圖（橢圓、曲線）加上反鋸齒，畫出線條平滑的貓。
畫的時候座標都以 160×160 的畫布為準，實際用 2 倍大小繪製，高解析度螢幕也清楚。
每個動作有幾張「影格」，輪流顯示就變成動畫。

想看全部影格可以執行：python scripts/preview_sprites.py
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap

SIZE = 160           # 貓在畫面上的邊長（像素）
RENDER_SCALE = 2     # 實際繪製的倍數

OUTLINE = QColor("#5b3a29")           # 輪廓線
ORANGE = QColor("#f6a960")            # 毛色
DARK = QColor("#d9823b")              # 條紋與尾巴尖
CREAM = QColor("#fff4e3")             # 肚子、嘴邊、腳掌
PINK = QColor("#ff9fb0")              # 耳朵內側、鼻子、愛心
BLUSH = QColor(255, 130, 140, 110)    # 腮紅（半透明）
BLACK = QColor("#3a2e2a")
WHITE = QColor("#ffffff")
BLUE = QColor("#7cc0e8")              # Zzz 和飯碗
SHADOW = QColor(0, 0, 0, 40)          # 腳下的影子（半透明）


# ---------------- 基本工具 ----------------
def _begin():
    """開一張透明的畫布，回傳 (圖, 畫筆)。"""
    image = QImage(SIZE * RENDER_SCALE, SIZE * RENDER_SCALE,
                   QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)       # 反鋸齒：線條邊緣才會平滑
    p.scale(RENDER_SCALE, RENDER_SCALE)
    return image, p


def _line_pen(color=OUTLINE, width=2.5):
    return QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def _ellipse(p, cx, cy, rx, ry, fill, outline=True):
    p.setPen(_line_pen() if outline else Qt.NoPen)
    p.setBrush(fill)
    p.drawEllipse(QPointF(cx, cy), rx, ry)


def _polygon(p, points, fill, outline=True):
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    path.closeSubpath()
    p.setPen(_line_pen() if outline else Qt.NoPen)
    p.setBrush(fill)
    p.drawPath(path)


def _stroke(p, path, color=OUTLINE, width=2.5):
    """只畫線、不填色。"""
    p.setPen(_line_pen(color, width))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


def _curve(start, control, end):
    """一條彎曲的線：從 start 到 end，往 control 的方向彎。"""
    path = QPainterPath(QPointF(*start))
    path.quadTo(QPointF(*control), QPointF(*end))
    return path


def _thick_curve(p, path, color, width, tip_color=None):
    """畫有輪廓的粗曲線（尾巴、手臂）：先畫粗的輪廓色，再疊上細一點的毛色。"""
    _stroke(p, path, OUTLINE, width + 5)
    _stroke(p, path, color, width)
    if tip_color is not None:
        # 尾巴尖：取曲線最後 25% 再畫一次深色
        tip = QPainterPath(path.pointAtPercent(0.75))
        for step in range(1, 6):
            tip.lineTo(path.pointAtPercent(0.75 + 0.05 * step))
        _stroke(p, tip, tip_color, width)


# ---------------- 貓的各個部位 ----------------
def _eye(p, cx, cy, style, side):
    """畫一隻眼睛。side：左眼是 -1、右眼是 1（決定眉毛往哪邊斜）。"""
    if style == "closed":                         # 閉眼：往下彎的弧線
        _stroke(p, _curve((cx - 6, cy + 1), (cx, cy + 6), (cx + 6, cy + 1)), BLACK, 2.5)
    elif style == "happy":                        # 開心：^ 形
        _stroke(p, _curve((cx - 6, cy + 3), (cx, cy - 6), (cx + 6, cy + 3)), BLACK, 2.5)
    elif style == "sad":                          # 難過：小眼睛加八字眉
        _ellipse(p, cx, cy + 2, 5, 6, BLACK, outline=False)
        _ellipse(p, cx - 1.5, cy, 2, 2, WHITE, outline=False)
        brow = QPainterPath(QPointF(cx + side * 7, cy - 8))
        brow.lineTo(cx - side * 5, cy - 12)
        _stroke(p, brow, OUTLINE, 2.2)
    elif style == "sparkle":                      # 水汪汪的大眼睛
        _ellipse(p, cx, cy, 7.5, 9.5, BLACK, outline=False)
        _ellipse(p, cx - 2.5, cy - 3.5, 3.2, 3.2, WHITE, outline=False)
        _ellipse(p, cx + 2.5, cy + 3.5, 1.8, 1.8, WHITE, outline=False)
    else:                                         # 一般：橢圓眼睛加亮點
        _ellipse(p, cx, cy, 6, 8, BLACK, outline=False)
        _ellipse(p, cx - 2, cy - 3, 2.2, 2.2, WHITE, outline=False)
        _ellipse(p, cx + 2, cy + 3, 1.1, 1.1, WHITE, outline=False)


def _head(p, eyes="open"):
    """畫頭，中心在 (80, 62)。要畫在別的位置或角度時，先移動畫筆再呼叫。"""
    # 耳朵（先畫，頭會蓋住耳朵根部）
    _polygon(p, [(42, 42), (45, 9), (74, 28)], ORANGE)
    _polygon(p, [(118, 42), (115, 9), (86, 28)], ORANGE)
    _polygon(p, [(49, 34), (50, 19), (64, 29)], PINK, outline=False)
    _polygon(p, [(111, 34), (110, 19), (96, 29)], PINK, outline=False)
    # 臉
    _ellipse(p, 80, 62, 46, 38, ORANGE)
    # 額頭和臉頰的條紋
    for x1, y1, x2, y2 in [(80, 27, 80, 38), (68, 29, 70, 38), (92, 29, 90, 38),
                           (37, 58, 45, 59), (38, 66, 45, 65),
                           (123, 58, 115, 59), (122, 66, 115, 65)]:
        stripe = QPainterPath(QPointF(x1, y1))
        stripe.lineTo(x2, y2)
        _stroke(p, stripe, DARK, 3.5)
    # 嘴邊、腮紅
    _ellipse(p, 80, 75, 17, 11, CREAM, outline=False)
    _ellipse(p, 47, 74, 7, 4, BLUSH, outline=False)
    _ellipse(p, 113, 74, 7, 4, BLUSH, outline=False)
    # 鼻子和嘴巴
    _polygon(p, [(76.5, 68), (83.5, 68), (80, 72)], PINK, outline=False)
    _stroke(p, _curve((80, 72), (76, 79), (71, 75)), OUTLINE, 1.8)
    _stroke(p, _curve((80, 72), (84, 79), (89, 75)), OUTLINE, 1.8)
    # 鬍鬚
    for x1, y1, x2, y2 in [(38, 73, 22, 70), (38, 78, 23, 81),
                           (122, 73, 138, 70), (122, 78, 137, 81)]:
        whisker = QPainterPath(QPointF(x1, y1))
        whisker.lineTo(x2, y2)
        _stroke(p, whisker, OUTLINE, 1.2)
    _eye(p, 62, 60, eyes, -1)
    _eye(p, 98, 60, eyes, 1)


def _tail(p, up=False, wag=0):
    """尾巴。up：豎起來；wag：尾巴尖左右擺動的距離。"""
    path = QPainterPath(QPointF(106, 132))
    if up:
        path.cubicTo(QPointF(140, 136), QPointF(146, 104), QPointF(132 + wag, 82))
    else:
        path.cubicTo(QPointF(138, 142), QPointF(150, 122), QPointF(138 + wag, 104))
    _thick_curve(p, path, ORANGE, 10, tip_color=DARK)


def _shadow(p, rx=44):
    _ellipse(p, 80, 149, rx, 6, SHADOW, outline=False)


def _heart(p, cx, cy, size=1.0):
    path = QPainterPath(QPointF(cx, cy + 7 * size))
    path.cubicTo(QPointF(cx - 12 * size, cy - 2 * size), QPointF(cx - 6 * size, cy - 10 * size),
                 QPointF(cx, cy - 3 * size))
    path.cubicTo(QPointF(cx + 6 * size, cy - 10 * size), QPointF(cx + 12 * size, cy - 2 * size),
                 QPointF(cx, cy + 7 * size))
    p.setPen(_line_pen(OUTLINE, 1.5))
    p.setBrush(PINK)
    p.drawPath(path)


def _letter_z(p, x, y, size):
    path = QPainterPath(QPointF(x, y))
    path.lineTo(x + size, y)
    path.lineTo(x, y + size)
    path.lineTo(x + size, y + size)
    _stroke(p, path, BLUE, 2.5)


def _bowl(p):
    """空的飯碗（肚子餓時出現）。"""
    _polygon(p, [(112, 134), (150, 134), (144, 150), (118, 150)], BLUE)
    _ellipse(p, 131, 134, 19, 4, CREAM)


# ---------------- 各種姿勢 ----------------
def _sitting(eyes="open", bob=0, tail_up=False, wag=0, paws=(0, 0), extra=None):
    """坐著的貓。bob：整隻往上移多少；paws：左右前腳抬高多少；extra：額外要畫的東西。"""
    image, p = _begin()
    _shadow(p)
    p.translate(0, -bob)
    _tail(p, tail_up, wag)
    # 後腳、身體、肚子
    _ellipse(p, 52, 141, 12, 7, ORANGE)
    _ellipse(p, 108, 141, 12, 7, ORANGE)
    _ellipse(p, 80, 114, 34, 32, ORANGE)
    _ellipse(p, 80, 120, 20, 22, CREAM, outline=False)
    # 前腳
    _ellipse(p, 67, 142 - paws[0], 10, 7, CREAM)
    _ellipse(p, 93, 142 - paws[1], 10, 7, CREAM)
    _head(p, eyes)
    p.translate(0, bob)
    if extra:
        extra(p)
    p.end()
    return image


def _sleeping(frame: int):
    """趴著睡：身體隨呼吸起伏，頭上飄 Zzz。"""
    image, p = _begin()
    breathe = frame % 2
    _shadow(p, rx=58)
    # 身體和背上的條紋
    _ellipse(p, 90, 122 - breathe, 52, 26 + breathe, ORANGE)
    for x in (84, 100, 116):
        _stroke(p, _curve((x, 99 - breathe), (x + 3, 105 - breathe), (x + 1, 111 - breathe)),
                DARK, 3.5)
    # 頭：縮小一點、微微歪著，靠在身體左邊
    p.save()
    p.translate(50, 112)
    p.rotate(-8)
    p.scale(0.82, 0.82)
    p.translate(-80, -62)
    _head(p, "closed")
    p.restore()
    # 尾巴繞到身體前面
    tail = QPainterPath(QPointF(138, 132))
    tail.cubicTo(QPointF(146, 152), QPointF(104, 150), QPointF(84, 143))
    _thick_curve(p, tail, ORANGE, 9, tip_color=DARK)
    # Zzz：兩張影格位置不同，看起來像往上飄
    if breathe == 0:
        _letter_z(p, 96, 62, 8)
        _letter_z(p, 112, 44, 11)
    else:
        _letter_z(p, 100, 54, 9)
        _letter_z(p, 118, 32, 13)
    p.end()
    return image


def _stretching(frame: int):
    """伸懶腰：身體拉長、雙手舉高。"""
    image, p = _begin()
    lift = 2 if frame % 2 == 0 else 5
    _shadow(p, rx=38)
    _tail(p, up=True, wag=-4 if frame % 2 else 4)
    _ellipse(p, 62, 143, 11, 7, CREAM)
    _ellipse(p, 98, 143, 11, 7, CREAM)
    _ellipse(p, 80, 112 - lift / 2, 28, 34 + lift / 2, ORANGE)
    _ellipse(p, 80, 116 - lift / 2, 16, 24 + lift / 2, CREAM, outline=False)
    # 舉高的手（先畫，頭會蓋住手臂根部）
    for side in (-1, 1):
        arm = _curve((80 + side * 22, 92 - lift), (80 + side * 48, 80 - lift),
                     (80 + side * 56, 44 - lift))
        _thick_curve(p, arm, ORANGE, 9)
        _ellipse(p, 80 + side * 56, 42 - lift, 7, 7, CREAM)
    p.translate(0, -lift)
    _head(p, "happy")
    p.end()
    return image


def _hearts(offset):
    def draw(p):
        _heart(p, 136, 22 - offset, 1.0)
        _heart(p, 22, 34 + offset, 0.7)
    return draw


def _to_pixmap(image: QImage) -> QPixmap:
    pixmap = QPixmap.fromImage(image)
    # 告訴 Qt 這張圖是 2 倍大小畫的，顯示時會縮回 SIZE，但保留細節
    pixmap.setDevicePixelRatio(RENDER_SCALE)
    return pixmap


def build_images() -> dict:
    """產生每個動作的影格（QImage）。需要先建立 QApplication 才能呼叫。"""
    return {
        # 待機：尾巴輕輕擺，偶爾眨一次眼
        "idle": [_sitting("open", wag=0), _sitting("open", wag=3), _sitting("open", wag=0),
                 _sitting("open", wag=-3), _sitting("open", wag=0), _sitting("open", wag=3),
                 _sitting("closed", wag=0), _sitting("open", wag=-3)],
        "walk": [_sitting("open", bob=4, paws=(6, 0), tail_up=True, wag=4),
                 _sitting("open", bob=0, paws=(0, 0), tail_up=True, wag=0),
                 _sitting("open", bob=4, paws=(0, 6), tail_up=True, wag=-4),
                 _sitting("open", bob=0, paws=(0, 0), tail_up=True, wag=0)],
        "sleep": [_sleeping(0), _sleeping(1)],
        "stretch": [_stretching(0), _stretching(1)],
        "purr": [_sitting("happy", tail_up=True, wag=4, extra=_hearts(0)),
                 _sitting("happy", bob=3, tail_up=True, wag=-4, extra=_hearts(5))],
        "beg": [_sitting("sparkle", paws=(14, 0), wag=3), _sitting("sparkle", paws=(10, 0), wag=-3)],
        "hungry": [_sitting("sad", extra=_bowl), _sitting("sad", bob=2, extra=_bowl)],
    }


def build_frames() -> dict:
    """產生每個動作的影格（QPixmap），給桌寵視窗使用。"""
    return {name: [_to_pixmap(image) for image in images]
            for name, images in build_images().items()}
