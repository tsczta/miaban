"""用 Qt 畫出影片的美編圖層：章節標籤、片頭、片尾、進度條。"""
import json, sys
from pathlib import Path
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QLinearGradient, QFontMetrics
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
OUT = Path(r"C:\Users\kaihu\AppData\Local\Temp\claude\demo\ov"); OUT.mkdir(exist_ok=True)
ORANGE, DARK, CREAM = QColor("#d9772f"), QColor("#3a2e2a"), QColor("#fffaf3")
FONT = "Microsoft JhengHei"
def new(w=1920, h=1080, transparent=True):
    img = QImage(w, h, QImage.Format_ARGB32); img.fill(Qt.transparent if transparent else CREAM)
    p = QPainter(img); p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform); return img, p
def font(size, bold=False):
    f = QFont(FONT, size); f.setBold(bold); f.setPixelSize(size); return f
def pill(p, x, y, text, f, fg, bg, padx=26, pady=12, anchor_right=False, radius=None):
    fm = QFontMetrics(f); w = fm.horizontalAdvance(text) + padx * 2; h = fm.height() + pady * 2
    if anchor_right: x = x - w
    path = QPainterPath(); path.addRoundedRect(QRectF(x, y, w, h), radius or h / 2, radius or h / 2)
    p.fillPath(path, bg); p.setFont(f); p.setPen(fg)
    p.drawText(QRectF(x, y, w, h), Qt.AlignCenter, text); return w, h
scenes = json.load(open(Path(__file__).parent / "scenes.json", encoding="utf8"))
for n, sc in enumerate(scenes, 1):
    img, p = new(); right = sc["side"] == "right"; x = 1872 if right else 48
    c = QColor(ORANGE); c.setAlpha(238)
    w, h = pill(p, x, 40, sc["tag"], font(42, True), QColor("white"), c, anchor_right=right)
    bg = QColor(255, 250, 243, 232)
    pill(p, x, 40 + h + 10, sc["chip"], font(28), DARK, bg, padx=22, pady=8, anchor_right=right)
    p.end(); img.save(str(OUT / f"tag_{sc['id']}.png"))
# 進度條
img, p = new(1920, 10); g = QLinearGradient(0, 0, 1920, 0); g.setColorAt(0, QColor("#f2a65a")); g.setColorAt(1, ORANGE)
p.fillRect(0, 0, 1920, 10, g); p.end(); img.save(str(OUT / "bar.png"))
# 片頭 / 片尾（背景用錄影裡的貓當照片）
photo_in = QImage(str(OUT / "cat_photo.png")); photo_out = QImage(str(OUT / "cat_photo_outro.png"))
def card(name, title, sub, lines, photo_right=True):
    photo = photo_in if name == "intro" else photo_out
    img, p = new(transparent=False)
    g = QLinearGradient(0, 0, 1920, 1080); g.setColorAt(0, QColor("#fff4e3")); g.setColorAt(1, QColor("#f8d9b4")); p.fillRect(0, 0, 1920, 1080, g)
    p.setPen(Qt.NoPen); p.setBrush(QColor(217, 119, 47, 40)); p.drawEllipse(-200, 700, 800, 800); p.drawEllipse(1500, -300, 700, 700)
    if photo_right and not photo.isNull():
        pw, ph = 640, 576; px, py = 1120, 252
        path = QPainterPath(); path.addRoundedRect(QRectF(px, py, pw, ph), 36, 36)
        p.save(); p.setClipPath(path); p.drawImage(QRectF(px, py, pw, ph), photo); p.restore()
        p.setPen(ORANGE); p.setBrush(Qt.NoBrush); pen = p.pen(); pen.setWidth(8); p.setPen(pen); p.drawPath(path)
    p.setPen(ORANGE); p.setFont(font(170, True)); p.drawText(QRectF(110, 230, 1000, 240), Qt.AlignLeft | Qt.AlignVCenter, title)
    p.setPen(DARK); p.setFont(font(54, True)); p.drawText(QRectF(116, 470, 1000, 90), Qt.AlignLeft | Qt.AlignVCenter, sub)
    y = 610
    for text in lines:
        w, h = pill(p, 116, y, text, font(34), DARK, QColor(255, 255, 255, 200), padx=24, pady=8); y += h + 14
    p.end(); img.save(str(OUT / f"{name}.png"))
card("intro", "喵伴", "生成式 AI 讀書陪伴貓咪桌寵", ["Python 決定規則　AI 只負責說話", "對話 ・ 工具呼叫 ・ 筆記問答 ・ 文生圖"])
card("outro", "謝謝觀看", "喵伴：生成式 AI 讀書陪伴貓咪", ["AISuite：Gemini / Groq / Ollama", "LangChain + Chroma（RAG）", "Stable Diffusion v1.5（Diffusers）", "numpy 自製 3D 繪圖 ・ PySide6 ・ pytest", "GitHub：github.com/tsczta/miaban"])
print("ok")
