"""貓咪圖片：把 3D 模型畫成每個動作的影格，不使用外部圖檔。

分工：
- glb_cat.py 決定每個影格的姿勢（3D 模型）和轉向角度
- mesh3d.py 把 3D 模型算成一張圖
- 這個檔案把圖交給 Qt，並加上腳下和飯碗下的影子
  （飯碗、愛心、Zzz 都是 3D 的，在 glb_cat.py、effects3d.py 跟貓一起畫）

算一張 3D 圖要幾十毫秒，全部影格加起來要幾秒，所以算好的圖會存在
data/sprite_cache/，下次啟動直接讀檔。模型或繪圖程式有改動時會自動重算。

想看全部影格可以執行：python scripts/preview_sprites.py
"""
import hashlib
import json
import shutil
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QRadialGradient

from .. import config
from . import effects3d, glb_cat, glb_loader, mesh3d, skeleton

BASE = 160           # 影子用 160×160 的座標來畫
ZOOM = 2             # 貓在畫面上放大幾倍
SIZE = BASE * ZOOM   # 貓在畫面上的邊長（像素）
# 實際繪製的倍數，高解析度螢幕才清楚。1.5 對應 Windows 顯示設定的 150% 縮放；
# 再大雖然更細，但影格很多（約 140 張），每多一點都會多吃不少記憶體
RENDER_SCALE = 1.5
RENDER_SIZE = round(SIZE * RENDER_SCALE)    # 影格圖片實際的邊長（像素）

VIEW_PIXELS = 38     # 模型的 1 個單位，在 160×160 的座標上是幾個像素
VIEW_CENTER = (0.12, 1.66)    # 模型的這個 (x, y) 位置放在圖的正中央
TILT = effects3d.TILT    # 從上方往下看幾度
GROUND_Y = 146       # 地面在畫面上的高度（以 160×160 的座標計算）

CACHE_DIR = config.DATA_DIR / "sprite_cache"
# 模型檔或這些程式只要有一個改過，舊的快取就不能用了
CACHE_SOURCES = [glb_cat.GLB_FILE, Path(__file__)] + [Path(module.__file__) for module in (effects3d, glb_cat, glb_loader, mesh3d, skeleton)]


# ---------------- 影子（座標以 160×160 為準）----------------
def _shadow(p: QPainter, half_width: float, x=BASE / 2, y=GROUND_Y, half_height=9):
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


# ---------------- 把 3D 模型變成 Qt 的圖 ----------------
def _on_screen(x: float, z: float, yaw: float) -> tuple:
    """地面上的一點 (x, 0, z) 畫出來會在畫面的哪裡（160×160 的座標）。
    跟 mesh3d.render 用同樣的旋轉和換算，所以會剛好對到 3D 模型上的同一點。"""
    rotation = mesh3d.rotate_x(TILT) @ mesh3d.rotate_y(yaw)
    turned = rotation @ (x, 0.0, z)
    pixels = VIEW_PIXELS
    return ((turned[0] - VIEW_CENTER[0]) * pixels + BASE / 2,
            (VIEW_CENTER[1] - turned[1]) * pixels + BASE / 2)


def _render(action: str, index: int, mesh, yaw: float) -> QImage:
    big = RENDER_SIZE
    rgba = mesh3d.render(mesh, big, scale=VIEW_PIXELS * ZOOM * RENDER_SCALE, center=VIEW_CENTER, yaw=yaw, tilt=TILT)
    # numpy 陣列 → QImage。copy() 讓 QImage 自己保存一份資料，不依賴 numpy 的記憶體
    cat = QImage(rgba.tobytes(), big, big, 4 * big, QImage.Format_RGBA8888).copy()

    image = QImage(big, big, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    zoom = RENDER_SCALE * ZOOM
    p.scale(zoom, zoom)                            # 之後都用 160×160 的座標來畫
    _shadow(p, 56 if glb_cat.pose_of(action) == "sit" else 66)
    spot = glb_cat.bowl_spot(action)
    if spot is not None:                           # 飯碗底下也有一小塊影子
        x, y = _on_screen(spot[0], spot[1], yaw)
        _shadow(p, 24, x, y, 6)
    p.save()
    p.scale(1 / zoom, 1 / zoom)                    # 貓的圖已經是放大過的，先把縮放還原再貼上
    p.drawImage(0, 0, cat)
    p.restore()
    p.end()
    return image


def _cache_key() -> str:
    """把模型檔和繪圖程式的內容算成一串指紋；內容一變，指紋就不同。"""
    digest = hashlib.sha1()
    for path in CACHE_SOURCES:
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


# ---------------- 大頭貼（聊天視窗用）----------------
PORTRAIT_VIEW = -12      # 整隻稍微轉向一邊，頭再轉回來看著你
PORTRAIT_HEAD_YAW = 12
PORTRAIT_ROOM = 1.4      # 頭的大小乘上這個倍數當作畫面大小，耳朵才不會被切掉


def portrait(size: int = 96) -> QPixmap:
    """貓的大頭貼：用同一個 3D 模型，鏡頭對準頭部放大來畫。size 是顯示的邊長（像素）。"""
    data = glb_cat.model()
    mesh = glb_cat.sitting(head_yaw=PORTRAIT_HEAD_YAW)
    head = data.rig.weights[:, data.rig.index("head")] > 0.3      # 跟著頭動的頂點
    # 用跟 mesh3d.render 一樣的旋轉，找出頭在畫面上的範圍
    turned = mesh.verts[head] @ (mesh3d.rotate_x(TILT) @ mesh3d.rotate_y(PORTRAIT_VIEW)).T
    low, high = turned.min(axis=0), turned.max(axis=0)
    extent = max(high[0] - low[0], high[1] - low[1]) * PORTRAIT_ROOM
    center = ((low[0] + high[0]) / 2, (low[1] + high[1]) / 2 + extent * 0.04)   # 稍微往上，留給耳朵
    pixels = size * 2                                             # 畫成 2 倍，高解析度螢幕才清楚
    rgba = mesh3d.render(mesh, pixels, scale=pixels / extent, center=center,
                         yaw=PORTRAIT_VIEW, tilt=TILT)
    image = QImage(rgba.tobytes(), pixels, pixels, 4 * pixels, QImage.Format_RGBA8888).copy()
    picture = QPixmap.fromImage(image)
    picture.setDevicePixelRatio(2)
    return picture


def _frame_path(folder: Path, action: str, index: int) -> Path:
    # 過渡影格的名稱像 "sit>sleep"，但 Windows 的檔名不能有 >，所以換成 "sit_to_sleep"
    return folder / f"{action.replace('>', '_to_')}_{index}.png"


def _load_cached(folder: Path) -> dict | None:
    """快取完整時直接讀圖，連 3D 姿勢都不用算；少了任何一張就回傳 None。"""
    try:
        counts = json.loads((folder / "frames.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    images = {}
    for action, count in counts.items():
        images[action] = [QImage(str(_frame_path(folder, action, index))) for index in range(count)]
        if any(image.isNull() for image in images[action]):
            return None
    return images


def build_images(use_cache: bool = True) -> dict:
    """產生每個動作的影格（QImage）。需要先建立 QApplication 才能呼叫。"""
    folder = CACHE_DIR / _cache_key()
    if use_cache:
        if CACHE_DIR.exists():
            for old in CACHE_DIR.iterdir():        # 清掉舊版本的快取
                if old != folder:
                    shutil.rmtree(old, ignore_errors=True)
        cached = _load_cached(folder)
        if cached is not None:
            return cached
    images = {}
    for action, frames in glb_cat.build_frames().items():
        images[action] = []
        for index, (mesh, yaw) in enumerate(frames):
            path = _frame_path(folder, action, index)
            image = QImage(str(path)) if use_cache and path.exists() else QImage()
            if image.isNull():                     # 沒有快取（或讀不到）就重新算
                image = _render(action, index, mesh, yaw)
                if use_cache:
                    folder.mkdir(parents=True, exist_ok=True)
                    image.save(str(path))
            images[action].append(image)
    if use_cache:                                  # 記下每個動作有幾張，下次就能直接讀圖
        counts = {action: len(frames) for action, frames in images.items()}
        (folder / "frames.json").write_text(json.dumps(counts), encoding="utf-8")
    return images


def _to_pixmap(image: QImage) -> QPixmap:
    pixmap = QPixmap.fromImage(image)
    # 告訴 Qt 這張圖是 RENDER_SCALE 倍大小畫的，顯示時會縮回 SIZE，但保留細節
    pixmap.setDevicePixelRatio(RENDER_SCALE)
    return pixmap


def build_frames() -> dict:
    """產生每個動作的影格（QPixmap），給桌寵視窗使用。"""
    return {name: [_to_pixmap(image) for image in images]
            for name, images in build_images().items()}
