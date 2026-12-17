"""貓咪圖片：把 3D 模型畫成每個動作的影格，不使用外部圖檔。

分工：
- glb_cat.py 決定每個影格的姿勢（3D 模型）和轉向角度
- mesh3d.py 把 3D 模型算成一張圖
- 這個檔案把圖交給 Qt：加上腳下的影子，以及愛心、Zzz 這些 2D 小圖案
  （肚子餓時的飯碗是 3D 的，在 glb_cat.py 跟貓一起畫）

算一張 3D 圖要幾十毫秒，全部影格加起來要幾秒，所以算好的圖會存在
data/sprite_cache/，下次啟動直接讀檔。模型或繪圖程式有改動時會自動重算。

想看全部影格可以執行：python scripts/preview_sprites.py
"""
import hashlib
import shutil
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (QColor, QImage, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)

from .. import config
from . import glb_cat, glb_loader, mesh3d, skeleton

SIZE = 160           # 貓在畫面上的邊長（像素）
RENDER_SCALE = 2     # 實際繪製的倍數，高解析度螢幕才清楚

VIEW_SCALE = 76      # 模型的 1 個單位，在 2 倍大的圖上是幾個像素
VIEW_CENTER = (0.12, 1.66)    # 模型的這個 (x, y) 位置放在圖的正中央
TILT = 12            # 從上方往下看幾度
GROUND_Y = 146       # 地面在畫面上的高度（以 160×160 的座標計算）

OUTLINE = QColor("#5b3a29")
PINK = QColor("#ff9fb0")
BLUE = QColor("#7cc0e8")

CACHE_DIR = config.DATA_DIR / "sprite_cache"
# 模型檔或這些程式只要有一個改過，舊的快取就不能用了
CACHE_SOURCES = [glb_cat.GLB_FILE, Path(__file__)] + [Path(module.__file__) for module in (glb_cat, glb_loader, mesh3d, skeleton)]


# ---------------- 2D 小圖案（座標以 160×160 為準）----------------
def _line_pen(color=OUTLINE, width=2.5):
    return QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def _shadow(p: QPainter, half_width: float, x=SIZE / 2, y=GROUND_Y, half_height=9):
    """腳下的影子：中間深、邊緣淡出的橢圓，中心在 (x, y)。"""
    gradient = QRadialGradient(QPointF(0, 0), 1.0)
    gradient.setColorAt(0.0, QColor(40, 25, 10, 95))
    gradient.setColorAt(1.0, QColor(40, 25, 10, 0))
    p.save()
    p.translate(x, y)
    p.scale(half_width, half_height)                 # 把半徑 1 的圓拉成扁的橢圓
    p.setPen(Qt.NoPen)
    p.setBrush(gradient)
    p.drawEllipse(QPointF(0, 0), 1.0, 1.0)
    p.restore()


def _heart(p: QPainter, cx, cy, size=1.0):
    path = QPainterPath(QPointF(cx, cy + 7 * size))
    path.cubicTo(QPointF(cx - 12 * size, cy - 2 * size), QPointF(cx - 6 * size, cy - 10 * size),
                 QPointF(cx, cy - 3 * size))
    path.cubicTo(QPointF(cx + 6 * size, cy - 10 * size), QPointF(cx + 12 * size, cy - 2 * size),
                 QPointF(cx, cy + 7 * size))
    p.setPen(_line_pen(OUTLINE, 1.5))
    p.setBrush(PINK)
    p.drawPath(path)


def _letter_z(p: QPainter, x, y, size):
    path = QPainterPath(QPointF(x, y))
    path.lineTo(x + size, y)
    path.lineTo(x, y + size)
    path.lineTo(x + size, y + size)
    p.setPen(_line_pen(BLUE, 2.5))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


def _draw_extras(p: QPainter, action: str, index: int):
    """依動作加上 2D 小圖案。index 是第幾個影格，用來讓圖案跟著動。"""
    if action == "sleep":
        if index % 2 == 0:
            _letter_z(p, 96, 62, 8)
            _letter_z(p, 112, 44, 11)
        else:
            _letter_z(p, 100, 54, 9)
            _letter_z(p, 118, 32, 13)
    elif action == "purr":
        lift = 5 * (index % 2)
        _heart(p, 138, 24 - lift, 1.0)
        _heart(p, 22, 40 + lift, 0.7)


# ---------------- 把 3D 模型變成 Qt 的圖 ----------------
def _on_screen(x: float, z: float, yaw: float) -> tuple:
    """地面上的一點 (x, 0, z) 畫出來會在畫面的哪裡（160×160 的座標）。
    跟 mesh3d.render 用同樣的旋轉和換算，所以會剛好對到 3D 模型上的同一點。"""
    rotation = mesh3d.rotate_x(TILT) @ mesh3d.rotate_y(yaw)
    turned = rotation @ (x, 0.0, z)
    pixels = VIEW_SCALE / RENDER_SCALE                 # 1 個單位在 160×160 上是幾個像素
    return ((turned[0] - VIEW_CENTER[0]) * pixels + SIZE / 2,
            (VIEW_CENTER[1] - turned[1]) * pixels + SIZE / 2)


def _render(action: str, index: int, mesh, yaw: float) -> QImage:
    big = SIZE * RENDER_SCALE
    rgba = mesh3d.render(mesh, big, scale=VIEW_SCALE, center=VIEW_CENTER, yaw=yaw, tilt=TILT)
    # numpy 陣列 → QImage。copy() 讓 QImage 自己保存一份資料，不依賴 numpy 的記憶體
    cat = QImage(rgba.tobytes(), big, big, 4 * big, QImage.Format_RGBA8888).copy()

    image = QImage(big, big, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(RENDER_SCALE, RENDER_SCALE)            # 之後都用 160×160 的座標來畫
    _shadow(p, 56 if glb_cat.pose_of(action) == "sit" else 66)
    if action == "hungry":                         # 飯碗底下也有一小塊影子
        x, y = _on_screen(glb_cat.BOWL_SPOT[0], glb_cat.BOWL_SPOT[1], yaw)
        _shadow(p, 24, x, y, 6)
    p.save()
    p.scale(1 / RENDER_SCALE, 1 / RENDER_SCALE)    # 貓的圖已經是 2 倍大，先把縮放還原再貼上
    p.drawImage(0, 0, cat)
    p.restore()
    _draw_extras(p, action, index)
    p.end()
    return image


def _cache_key() -> str:
    """把模型檔和繪圖程式的內容算成一串指紋；內容一變，指紋就不同。"""
    digest = hashlib.sha1()
    for path in CACHE_SOURCES:
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def build_images(use_cache: bool = True) -> dict:
    """產生每個動作的影格（QImage）。需要先建立 QApplication 才能呼叫。"""
    folder = CACHE_DIR / _cache_key()
    if use_cache and CACHE_DIR.exists():
        for old in CACHE_DIR.iterdir():            # 清掉舊版本的快取
            if old != folder:
                shutil.rmtree(old, ignore_errors=True)
    images = {}
    for action, frames in glb_cat.build_frames().items():
        images[action] = []
        for index, (mesh, yaw) in enumerate(frames):
            path = folder / f"{action}_{index}.png"
            image = QImage(str(path)) if use_cache and path.exists() else QImage()
            if image.isNull():                     # 沒有快取（或讀不到）就重新算
                image = _render(action, index, mesh, yaw)
                if use_cache:
                    folder.mkdir(parents=True, exist_ok=True)
                    image.save(str(path))
            images[action].append(image)
    return images


def _to_pixmap(image: QImage) -> QPixmap:
    pixmap = QPixmap.fromImage(image)
    # 告訴 Qt 這張圖是 2 倍大小畫的，顯示時會縮回 SIZE，但保留細節
    pixmap.setDevicePixelRatio(RENDER_SCALE)
    return pixmap


def build_frames() -> dict:
    """產生每個動作的影格（QPixmap），給桌寵視窗使用。"""
    return {name: [_to_pixmap(image) for image in images]
            for name, images in build_images().items()}
