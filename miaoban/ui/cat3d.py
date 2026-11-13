"""低多邊形 3D 貓：讀取模型檔，組成各種姿勢。

模型檔 cat_model.npz 由 scripts/build_cat_model.py 產生，裡面有五個零件：
坐姿的身體 sit、站姿的軀幹 stand、睡姿的身體 sleep、頭 head、一條腿 leg。
這裡負責把零件上色、轉向、擺到正確的位置，再加上眼睛、鼻子、尾巴。

單位是自訂的：貓坐著大約 3.3 個單位高。x 往右、y 往上、z 朝向看的人（貓面向 +z）。
"""
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import mesh3d
from .mesh3d import Mesh, blob, pyramid, tube

MODEL_FILE = Path(__file__).resolve().parent / "cat_model.npz"

FUR = (206, 122, 62)          # 毛色（磚橘色）
TAIL = (104, 80, 70)          # 尾巴，深棕色
DARK = (40, 33, 32)           # 眼睛、鼻子
EAR_INNER = (150, 84, 50)     # 耳朵內側

SEED = 7                      # 固定亂數種子：每個面的深淺每次都一樣，動畫才不會閃

# 各個姿勢中，頭的中心和腿根的位置
SIT_HEAD = (0.0, 2.38, 0.42)
STAND_HEAD = (0.0, 1.94, 0.96)
SLEEP_HEAD = (-0.80, 0.56, 0.40)
FRONT_HIP = (0.28, 1.04, 0.50)       # 右前腿的腿根；左邊把 x 變號
REAR_HIP = (0.32, 1.04, -0.68)


@lru_cache(maxsize=1)
def _model() -> dict:
    """讀模型檔。lru_cache：只在第一次真的去讀檔，之後直接用記住的結果。"""
    with np.load(MODEL_FILE) as data:
        return {name: data[name] for name in data.files}


def _part(name: str, colors=None) -> Mesh:
    """從模型檔拿出一個零件。沒有指定顏色就整個塗毛色。"""
    model = _model()
    faces = model[f"{name}_faces"]
    if colors is None:
        colors = np.tile(FUR, (len(faces), 1))
    return Mesh(model[f"{name}_verts"], faces, colors, model[f"{name}_inner"])


def _turn(yaw=0.0, pitch=0.0, roll=0.0):
    """轉向用的旋轉矩陣：左右轉 yaw、點頭 pitch、歪頭 roll（單位是度）。"""
    return mesh3d.rotate_y(yaw) @ mesh3d.rotate_x(pitch) @ mesh3d.rotate_z(roll)


def _head(eyes="open") -> Mesh:
    """頭（以頭的中心為原點）加上眼睛、鼻子、耳朵內側。"""
    parts = [_part("head"),
             blob((0, -0.15, 0.625), (0.095, 0.07, 0.04), DARK, sides=3, stacks=2)]     # 鼻子
    # 眼睛的高度：一般、閉眼（壓扁成一條線）、睜大（討摸時）
    eye_height = {"open": 0.08, "closed": 0.016, "wide": 0.12}[eyes]
    for side in (-1, 1):
        # 眼睛：扁扁的杏仁形，外眼角往上斜
        eye = blob((0, 0, 0), (0.125, eye_height, 0.05), DARK, sides=6, stacks=3)
        parts.append(eye.moved(mesh3d.rotate_y(side * 12) @ mesh3d.rotate_z(side * 16),
                               (side * 0.31, 0.06, 0.50)))
        # 耳朵內側：貼在耳朵前面的一小片深色三角形
        inner_ear = [(side * 0.30, 0.50, 0.04), (side * 0.56, 0.48, 0.03), (side * 0.43, 0.50, -0.04)]
        parts.append(pyramid(inner_ear, (side * 0.50, 0.84, -0.05), EAR_INNER))
    return mesh3d.merge(parts)


def _tail(points, radii) -> Mesh:
    """尾巴：沿著幾個點拉出來的管子。"""
    return tube(points, radii, TAIL, sides=6, jitter=0.02, rng=np.random.default_rng(SEED))


# ---------------- 三種基本姿勢 ----------------
def sitting(eyes="open", head_yaw=0.0, head_pitch=0.0, head_roll=0.0) -> Mesh:
    """坐著。身體（含尾巴）是一整塊，只有頭會動。"""
    model = _model()
    colors = np.where(model["sit_tail"][:, None], TAIL, FUR)      # 尾巴的面塗深色
    head = _head(eyes).moved(_turn(head_yaw, head_pitch, head_roll), SIT_HEAD)
    return mesh3d.merge([_part("sit", colors), head])


def standing(legs=(0, 0, 0, 0), body_pitch=0.0, front_reach=0.0, eyes="open",
             head_yaw=0.0, head_pitch=0.0, head_roll=0.0, tail_wag=0.0) -> Mesh:
    """站著（走路、伸懶腰用）。

    legs：四條腿往前擺的角度，順序是左前、右前、左後、右後。
    body_pitch：身體前半往下壓的角度（伸懶腰）；front_reach：前腿額外往前伸的角度。
    """
    # 身體以後腿的腿根為支點往前傾：先把支點移到原點，旋轉，再移回去
    pivot = np.array([0.0, REAR_HIP[1], REAR_HIP[2]])
    lean = mesh3d.rotate_x(body_pitch)

    def on_body(point):
        """身體上的某一點，在身體前傾之後跑到哪裡。"""
        return lean @ (np.asarray(point, dtype=float) - pivot) + pivot

    parts = [_part("stand").moved(lean, pivot - lean @ pivot)]
    left_front, right_front, left_rear, right_rear = legs
    for side, front_angle, rear_angle in ((-1, left_front, left_rear), (1, right_front, right_rear)):
        front_hip = on_body((side * FRONT_HIP[0], FRONT_HIP[1], FRONT_HIP[2]))
        # rotate_x 的角度是負的時候，腿才會往前（+z）擺
        parts.append(_part("leg").moved(mesh3d.rotate_x(-(front_angle + front_reach)), front_hip))
        parts.append(_part("leg").moved(mesh3d.rotate_x(-rear_angle),
                                        (side * REAR_HIP[0], REAR_HIP[1], REAR_HIP[2])))
    head_turn = lean @ _turn(head_yaw, head_pitch - body_pitch, head_roll)   # 身體前傾時頭保持抬著
    parts.append(_head(eyes).moved(head_turn, on_body(STAND_HEAD)))
    # 尾巴：從屁股往上翹
    parts.append(_tail([(0, 1.28, -0.98), (0, 1.62, -1.26), (tail_wag * 0.5, 2.02, -1.36),
                        (tail_wag, 2.38, -1.24)], [0.17, 0.15, 0.12, 0.07]))
    return mesh3d.merge(parts)


def sleeping(breathe=0.0) -> Mesh:
    """趴著睡。breathe：身體隨呼吸鼓起來多少（0 到 1）。"""
    body = _part("sleep")
    swell = np.diag([1.0, 1.0 + 0.05 * breathe, 1.0])            # 只把高度放大一點點
    parts = [body.moved(swell),
             _head("closed").moved(_turn(yaw=-18, pitch=12, roll=14), SLEEP_HEAD),
             # 尾巴繞到身體前面
             _tail([(1.02, 0.22, -0.20), (1.30, 0.17, 0.34), (0.86, 0.15, 0.78),
                    (0.26, 0.14, 0.86), (-0.14, 0.13, 0.80)], [0.20, 0.18, 0.16, 0.13, 0.08])]
    return mesh3d.merge(parts)


# ---------------- 每個動作的影格 ----------------
SIT_VIEW = -30          # 坐著時整隻轉向的角度（斜側面）
WALK_VIEW = 64          # 走路時轉成接近側面；往左走就用負的
SIT_LOOK = 16           # 坐著時頭轉回來一點，看向使用者


def _sit(view=SIT_VIEW, **pose) -> tuple:
    pose.setdefault("head_yaw", SIT_LOOK)
    return sitting(**pose), view


def _walk_frames(direction: int) -> list:
    """走路的四個影格：對角的兩條腿一起往前。direction：1 往右、-1 往左。"""
    swing = 24
    steps = [(swing, -swing, -swing, swing), (0, 0, 0, 0), (-swing, swing, swing, -swing), (0, 0, 0, 0)]
    wags = [0.10, 0.0, -0.10, 0.0]
    return [(standing(legs=legs, tail_wag=wag, head_yaw=-direction * 20), direction * WALK_VIEW)
            for legs, wag in zip(steps, wags)]


def build_frames() -> dict:
    """每個動作的影格清單。每個影格是 (模型, 整隻轉向的角度)。"""
    return {
        # 待機：頭輕輕左右看，偶爾眨一次眼
        "idle": [_sit(), _sit(head_yaw=SIT_LOOK + 3), _sit(head_yaw=SIT_LOOK + 5),
                 _sit(head_yaw=SIT_LOOK + 3), _sit(), _sit(head_yaw=SIT_LOOK - 3),
                 _sit(eyes="closed"), _sit(head_yaw=SIT_LOOK - 3)],
        "walk": _walk_frames(1),
        "walk_left": _walk_frames(-1),
        "sleep": [(sleeping(0.0), 0), (sleeping(1.0), 0)],
        # 伸懶腰：前半身往下壓、前腿往前伸
        "stretch": [(standing(body_pitch=16, front_reach=50, eyes="closed", tail_wag=0.08), 52),
                    (standing(body_pitch=21, front_reach=58, eyes="closed", tail_wag=-0.08), 52)],
        # 開心：瞇眼、歪頭
        "purr": [_sit(eyes="closed", head_roll=8), _sit(eyes="closed", head_roll=-8)],
        # 討摸：抬頭、睜大眼睛看著你
        "beg": [_sit(eyes="wide", head_pitch=-14, head_roll=6),
                _sit(eyes="wide", head_pitch=-14, head_roll=-6)],
        # 肚子餓：低頭看飯碗
        "hungry": [_sit(head_pitch=16, head_yaw=SIT_LOOK + 14),
                   _sit(head_pitch=20, head_yaw=SIT_LOOK + 14)],
    }


def paper_grain(face_count: int) -> np.ndarray:
    """每個面一個接近 1 的亮度倍數，讓相鄰的面深淺略有不同，像摺紙。"""
    return np.random.default_rng(SEED).uniform(0.96, 1.04, size=face_count)
