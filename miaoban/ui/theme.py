"""畫面的配色與共用元件：對話泡泡、聊天視窗的樣式、圓形頭像。

顏色跟貓的橘色搭配：奶油色底、白色卡片、橘色重點。
"""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QLabel

FONT = "Microsoft JhengHei"
CREAM = "#fff8ec"        # 視窗底色
CARD = "#ffffff"         # 對話泡泡、輸入框
LINE = "#f0dcc4"         # 淡淡的框線
ORANGE = "#e08a3c"       # 重點色（使用者的泡泡、按鈕）
ORANGE_DARK = "#c9742f"
TEXT = "#3a2e2a"
MUTED = "#9a8b80"        # 次要文字（出處、提醒）


class SpeechBubble(QLabel):
    """貓頭上的對話泡泡：圓角白底、橘色細框、下方有一個指向貓的小尖角，底下帶一點陰影。"""
    TAIL = 10            # 尖角的高度
    RADIUS = 14

    def __init__(self, text: str = ""):
        super().__init__(text)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignCenter)
        self.setTextFormat(Qt.PlainText)
        # 文字和泡泡邊緣的距離；下方多留尖角和陰影的空間
        self.setContentsMargins(16, 10, 16, 10 + self.TAIL + 3)
        self.setStyleSheet(f"color: {TEXT}; font-size: 14px; font-family: '{FONT}'; background: transparent;")

    def bubble_path(self) -> QPainterPath:
        """泡泡的外形：圓角矩形加上底部中間的三角形尖角，合成一個形狀，外框才會連在一起。"""
        box = QRectF(self.rect()).adjusted(2, 2, -2, -(self.TAIL + 5))
        path = QPainterPath()
        path.addRoundedRect(box, self.RADIUS, self.RADIUS)
        middle = box.center().x()
        tail = QPainterPath()
        tail.moveTo(middle - 9, box.bottom() - 1)
        tail.lineTo(middle + 1, box.bottom() + self.TAIL)
        tail.lineTo(middle + 9, box.bottom() - 1)
        tail.closeSubpath()
        return path.united(tail)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        path = self.bubble_path()
        painter.setPen(Qt.NoPen)                               # 先畫往下偏一點的半透明陰影
        painter.setBrush(QColor(90, 50, 20, 40))
        painter.drawPath(path.translated(0, 3))
        gradient = QLinearGradient(0, 0, 0, self.height())      # 上白下奶油色，看起來比較立體
        gradient.setColorAt(0, QColor(CARD))
        gradient.setColorAt(1, QColor(CREAM))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(ORANGE), 2))
        painter.drawPath(path)
        painter.end()
        super().paintEvent(event)                               # 最後由 QLabel 畫上文字


def circle_badge(picture: QPixmap, size: int) -> QPixmap:
    """把貓的大頭貼裁成圓形、加上淡淡的外框，像通訊軟體的頭像。size 是顯示的直徑（像素）。"""
    pixels = size * 2                                           # 畫成 2 倍，高解析度螢幕才清楚
    result = QPixmap(pixels, pixels)
    result.fill(Qt.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    circle = QRectF(1, 1, pixels - 2, pixels - 2)
    clip = QPainterPath()
    clip.addEllipse(circle)
    painter.setClipPath(clip)                                   # 只畫圓形裡面
    painter.fillRect(circle, QColor(CREAM))
    painter.drawPixmap(circle, picture, QRectF(picture.rect()))
    painter.setClipping(False)
    painter.setPen(QPen(QColor(ORANGE), 2))
    painter.setBrush(Qt.NoBrush)
    painter.drawEllipse(circle)
    painter.end()
    result.setDevicePixelRatio(2)
    return result


CHAT_STYLE = f"""
QDialog {{ background: {CREAM}; }}
* {{ font-family: '{FONT}'; color: {TEXT}; }}
QFrame#header {{ background: {CARD}; border: none; border-bottom: 1px solid {LINE}; }}
QLabel#title {{ font-size: 16px; font-weight: bold; }}
QLabel#subtitle {{ font-size: 11px; color: {MUTED}; }}
QScrollArea, QWidget#messages {{ background: transparent; border: none; }}
QLabel#catBubble {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 14px;
                    border-top-left-radius: 4px; padding: 8px 12px; font-size: 13px; }}
QLabel#userBubble {{ background: {ORANGE}; color: white; border-radius: 14px;
                     border-top-right-radius: 4px; padding: 8px 12px; font-size: 13px; }}
QLabel#typing {{ background: {CARD}; color: {MUTED}; border: 1px dashed {LINE}; border-radius: 14px;
                 padding: 6px 12px; font-size: 12px; }}
QLabel#note {{ color: {MUTED}; font-size: 11px; padding-left: 6px; }}
QFrame#inputBar {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 18px; }}
QLineEdit#input {{ border: none; background: transparent; font-size: 13px; padding: 6px 4px; }}
QPushButton#send {{ background: {ORANGE}; color: white; border: none; border-radius: 15px;
                    padding: 6px 16px; font-size: 13px; font-weight: bold; }}
QPushButton#send:hover {{ background: {ORANGE_DARK}; }}
QPushButton#send:disabled {{ background: {LINE}; }}
QLabel#notice {{ color: {MUTED}; font-size: 10px; }}
QScrollBar:vertical {{ width: 8px; background: transparent; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
"""

QUIZ_STYLE = f"""
QDialog {{ background: {CREAM}; }}
* {{ font-family: '{FONT}'; color: {TEXT}; }}
QPushButton {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 10px;
               padding: 8px 12px; text-align: left; font-size: 13px; }}
QPushButton:hover {{ border: 1px solid {ORANGE}; }}
QPushButton:disabled {{ color: {MUTED}; }}
"""
