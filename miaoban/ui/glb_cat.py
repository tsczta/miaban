"""目前使用的貓：現成的 3D 模型 assets/cat.glb（四腳站立的低多邊形橘貓，附 36 個關節的骨架）。

這個檔案做三件事：
1. 讀模型（glb_loader.py），把它轉正、縮放，並算出每個面的顏色。
2. 用模型自帶的骨架擺姿勢（skeleton.py 的正向運動學和蒙皮）：站、走、坐、趴、伸懶腰都是
   同一個模型，只是每個關節轉的角度不同。
3. 排出每個動作的影格，以及動作之間的過渡影格。

單位：貓站著大約 2.3 個單位高、3.7 個單位長。x 往右、y 往上、z 朝向看的人（貓面向 +z）。
角度的方向：rotate_x 的角度是負的，表示這段骨頭的下端往前（+z）擺、或前端往上抬。
"""
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import effects3d, glb_loader, mesh3d, skeleton
from .mesh3d import Mesh

GLB_FILE = Path(__file__).resolve().parent.parent.parent / "assets" / "cat.glb"
HEIGHT = 2.3                  # 把模型縮放成站著這麼高

# 模型檔裡的關節名稱是自動產生的，很多和實際位置對不上（例如尾巴的後半段叫 1_Left_Limb）。
# 這裡照「實際會帶動哪一塊」重新取名。貓面向我們，所以牠的左邊在畫面右邊（+x）。
JOINT_NAMES = {
    "tripo::Root": "root", "bone_1": "rump",
    # 後腿：髖關節 → 膝蓋 → 腳踝 → 腳掌
    "tripo::0_Left_Limb_0": "hind_left_hip", "tripo::0_Left_Limb_1": "hind_left_knee",
    "tripo::0_Left_Limb_2": "hind_left_ankle", "tripo::0_Left_Limb_3": "hind_left_foot",
    "tripo::1_Right_Limb_0": "hind_right_hip", "tripo::1_Right_Limb_1": "hind_right_knee",
    "tripo::1_Right_Limb_2": "hind_right_ankle", "tripo::1_Right_Limb_3": "hind_right_foot",
    # 脊椎：骨盆 → 腰 → 背 → 肩 → 脖子 → 頭
    "tripo::Spine_0": "pelvis", "tripo::Spine_1": "spine1", "tripo::Spine_2": "spine2",
    "tripo::Spine_3": "spine3", "tripo::Head_0": "shoulders", "tripo::0_Right_Limb_0": "chest",
    "bone_16": "chest2", "bone_17": "neck", "bone_18": "head",
    # 前腿：肩膀 → 上臂 → 手肘 → 手腕 → 腳掌
    "bone_19": "front_left_shoulder", "bone_20": "front_left_arm", "bone_21": "front_left_elbow",
    "bone_22": "front_left_wrist", "bone_23": "front_left_paw",
    "bone_24": "front_right_shoulder", "bone_25": "front_right_arm", "bone_26": "front_right_elbow",
    "bone_27": "front_right_wrist", "bone_28": "front_right_paw",
    # 尾巴：7 節
    "bone_29": "tail1", "bone_30": "tail2", "tripo::Tail_0": "tail3", "tripo::1_Left_Limb_0": "tail4",
    "tripo::1_Left_Limb_1": "tail5", "tripo::1_Left_Limb_2": "tail6", "tripo::1_Left_Limb_3": "tail7",
}
TAIL = ["tail1", "tail2", "tail3", "tail4", "tail5", "tail6"]

DARK_LIMIT = 60               # 平均亮度低於這個值的面，當作眼睛、鼻子
CLOSED_EYE = 0.8              # 閉眼時，眼睛的面改塗成「毛色 × 這個倍數」


def to_srgb(linear) -> np.ndarray:
    """把「線性」的顏色（0–255）換成螢幕用的 sRGB 顏色（0–255）。

    glTF 規定頂點顏色存的是線性值（和光的強度成正比），直接拿來畫會太暗、太紅；
    螢幕用的顏色要再經過一條曲線（暗的地方拉亮）。這是 sRGB 標準的公式。
    """
    value = np.clip(np.asarray(linear, dtype=float) / 255.0, 0.0, 1.0)
    curved = np.where(value <= 0.0031308, value * 12.92, 1.055 * value ** (1 / 2.4) - 0.055)
    return curved * 255.0


class Model:
    """讀進來、整理好的模型。"""

    def __init__(self, rig, verts, faces, colors, eyes):
        self.rig = rig              # 骨架（skeleton.Rig）
        self.verts = verts          # 靜止姿勢（站姿）的頂點
        self.faces = faces
        self.colors = colors        # 每個面的顏色
        self.eyes = eyes            # 哪些面是眼睛（True / False）
        self.closed = colors.copy()                     # 閉眼版本的顏色
        self.closed[eyes] = np.median(colors, axis=0) * CLOSED_EYE
        main = rig.weights.argmax(axis=1)               # 每個頂點主要跟著哪個關節
        names = np.array(rig.names)[main]
        # 前腳、後腳（含屁股）的頂點：讓腳落地時用
        self.front = np.char.startswith(names, "front_")
        self.hind = np.char.startswith(names, "hind_") | (names == "rump")
        self.tail = np.char.startswith(names, "tail")


@lru_cache(maxsize=1)
def model() -> Model:
    """讀模型（只讀一次）。"""
    data = glb_loader.load_glb(GLB_FILE)
    names = [JOINT_NAMES.get(name, name) for name in data["names"]]
    verts, rest = data["verts"], data["rest"]

    # 模型在檔案裡是斜著放的。用「骨盆 → 肩膀」的方向算出斜了幾度，繞垂直軸轉回來，讓貓面向 +z
    spine = rest[names.index("shoulders")] - rest[names.index("pelvis")]
    straighten = mesh3d.rotate_y(-np.degrees(np.arctan2(spine[0], spine[2])))
    verts, rest = verts @ straighten.T, rest @ straighten.T

    # 脊椎對齊 x = 0、前後置中、腳底在 y = 0，再縮放
    origin = np.array([rest[names.index("pelvis")][0],
                       verts[:, 1].min(),
                       (verts[:, 2].min() + verts[:, 2].max()) / 2])
    scale = HEIGHT / np.ptp(verts[:, 1])
    verts, rest = (verts - origin) * scale, (rest - origin) * scale

    rig = skeleton.Rig(names, data["parents"], rest, data["weights"])
    faces = data["faces"]
    # 每個面的顏色：三個頂點顏色的平均（這個模型每個面的三個頂點本來就同色）
    colors = to_srgb(data["vertex_colors"][faces].mean(axis=1))

    # 眼睛：頭上的深色面當中，位置比較高的那幾個（比較低的是鼻子）
    on_head = rig.weights[:, rig.index("head")][faces].mean(axis=1) > 0.5
    dark = on_head & (colors.mean(axis=1) < DARK_LIMIT)
    heights = verts[faces][:, :, 1].mean(axis=1)
    eyes = np.zeros(len(faces), dtype=bool)
    if dark.any():
        eyes = dark & (heights > (heights[dark].min() + heights[dark].max()) / 2)
    return Model(rig, verts, faces, colors, eyes)


def _turn(yaw=0.0, pitch=0.0, roll=0.0):
    """旋轉矩陣：左右轉 yaw、點頭 pitch（正的是低頭）、歪頭 roll（單位是度）。"""
    return mesh3d.rotate_y(yaw) @ mesh3d.rotate_x(pitch) @ mesh3d.rotate_z(roll)


# ---------------- 擺姿勢 ----------------
def _skin(turns: dict, body_pitch: float) -> np.ndarray:
    """依每個關節的旋轉算出頂點位置。body_pitch：整個身體往前傾幾度（負的是抬起前半身）。

    這副骨架的最上層是 root，下面直接掛著屁股、兩條後腿和脊椎。所以轉 root，
    屁股和後腿會跟著脊椎一起轉：坐下時屁股往下沉，而不是只有前半身翹起來。
    四條腿、脖子、尾巴也會跟著歪，所以把它們各自轉回來同樣的角度，
    讓腿保持原本的方向、頭保持水平、尾巴不會插進地面。
    """
    data = model()
    rotations, positions = _joints(turns, body_pitch)
    return skeleton.skin(data.rig, data.verts, rotations, positions)


def _joints(turns: dict, body_pitch: float):
    """每個關節在世界中的旋轉和位置（_skin 說明了身體傾斜時哪些關節要轉回來）。"""
    lean, back = mesh3d.rotate_x(body_pitch), mesh3d.rotate_x(-body_pitch)
    full = dict(turns)
    full["root"] = lean @ full.get("root", np.eye(3))
    for joint in ("front_left_shoulder", "front_right_shoulder", "hind_left_hip", "hind_right_hip",
                  "neck", "tail1"):
        full[joint] = back @ full.get(joint, np.eye(3))
    return skeleton.joint_transforms(model().rig, full)


def _settle(turns: dict) -> float:
    """找出脊椎要前傾幾度，前腳和後腳才會同時踩在地上（二分法）。

    例如後腿折起來坐下時，屁股變低，脊椎要往上抬，前腳才不會陷進地面；
    前腳往前伸（伸懶腰）時，肩膀變低，脊椎要往前傾。
    前傾越多，前腳越低，所以「前腳最低點 − 後腳最低點」會隨角度一直變小，可以用二分法找到等於 0 的角度。
    """
    data = model()
    low, high = -110.0, 60.0
    for _ in range(18):
        middle = (low + high) / 2
        verts = _skin(turns, middle)
        gap = verts[data.front, 1].min() - verts[data.hind, 1].min()
        if gap > 0:              # 前腳還懸空：再前傾一點
            low = middle
        else:
            high = middle
    return (low + high) / 2


def pose(turns=None, eyes="open", settle=True, lift=0.0, swell=1.0) -> Mesh:
    """擺一個姿勢。

    turns：{關節名稱: 旋轉矩陣}，沒寫到的關節不轉
    eyes：open 或 closed（wide 和 open 一樣，這個模型的眼睛不能放大）
    settle：要不要自動調整脊椎的傾斜，讓前後腳都著地
    lift：整隻往上抬多高；swell：身體高度的倍數（呼吸）
    """
    turns = turns or {}
    return _mesh(turns, _settle(turns) if settle else 0.0, eyes, lift, swell, center=settle)


def _mesh(turns: dict, body_pitch: float, eyes="open", lift=0.0, swell=1.0, center=False) -> Mesh:
    """算出頂點、讓最低點貼著地面、配上顏色，組成模型。center：要不要把整隻前後置中。"""
    data = model()
    verts = _skin(turns, body_pitch) * (1.0, swell, 1.0)
    verts[:, 1] += lift - verts[:, 1].min()
    if center:
        verts[:, 2] -= (verts[:, 2].min() + verts[:, 2].max()) / 2
    colors = data.closed if eyes == "closed" else data.colors
    return Mesh(verts, data.faces, colors, skeleton.inner_points(verts, data.faces, HEIGHT * 1e-3))


def _legs(turns: dict, leg: str, angles) -> None:
    """設定一條腿的各個關節往前彎的角度。leg 像 "front_left"、"hind_right"。"""
    joints = ("arm", "elbow", "wrist", "paw") if leg.startswith("front") else ("hip", "knee", "ankle", "foot")
    for joint, angle in zip(joints, angles):
        turns[f"{leg}_{joint}"] = mesh3d.rotate_x(angle)


def _tail(turns: dict, pitch=0.0, side=0.0, base=None) -> None:
    """尾巴每一節都轉一點：pitch 是往下彎（負的往上翹）、side 是往旁邊擺。
    base：第一節（尾巴根部）另外指定往下彎幾度；沒給就和其他節一樣。
    """
    for joint in TAIL:
        bend = pitch if base is None or joint != TAIL[0] else base
        turns[joint] = mesh3d.rotate_y(side) @ mesh3d.rotate_x(bend)


@lru_cache(maxsize=16)
def _flat_tail(body_pitch: float, floor: float) -> tuple:
    """找出尾巴怎麼彎，才會平平地躺在高度 floor 的地面上。回傳 (根部的角度, 其他節的角度)。

    屁股坐低以後，尾巴根部要先往下彎、貼著屁股到地面，後面幾節再轉成水平。
    兩個角度一起決定形狀，所以把每一種組合都試一次：先粗略地試（每 10 度、5 度一個），
    再在最好的組合附近細細地試（每 2 度、1 度一個）。
    在「尾巴不插進地面」的組合裡，挑尾巴最貼地的那一個：
    九成頂點的高度越低越好，最低點也要碰到地面（不能整條懸空）。
    尾巴只掛在 root 下面，形狀只和身體的傾斜有關，所以算過的結果記起來重複使用。
    """
    data = model()

    def search(bases, rests, best):
        for base in bases:
            for rest in rests:
                turns = {}
                _tail(turns, pitch=rest, base=base)
                height = _skin(turns, body_pitch)[data.tail, 1]
                if height.min() < floor - 0.01:              # 插進地面了，不行
                    continue
                raised = np.percentile(height, 90) - floor   # 九成的頂點都在這個高度以下
                floating = height.min() - floor              # 最低點離地多高
                best = min(best, (raised + 2 * floating, float(base), float(rest)))
        return best

    best = search(range(-90, 131, 10), range(-40, 46, 5), (np.inf, 0.0, 0.0))
    _score, base, rest = best
    best = search(np.arange(base - 10, base + 11, 2), np.arange(rest - 5, rest + 6, 1), best)
    return best[1], best[2]


def _lay_tail(turns: dict, body_pitch: float, side: float) -> None:
    """坐下或趴下時，讓尾巴平放在地上，再沿著地面繞到身體旁邊（side：每一節繞幾度）。

    往旁邊繞要繞著「真正的垂直軸」轉，尾巴才會一直貼著地面。
    身體傾斜以後，每個關節自己的上下方向已經歪了，所以要先換算。
    設這一節在世界中的旋轉是 R，希望變成「先 R、再繞垂直軸轉」= 轉 × R，
    把關節自己的旋轉從 T 改成 T × Rᵀ × 轉 × R 就可以了（Rᵀ 是 R 的反向旋轉）。
    """
    data = model()
    height = _skin(turns, body_pitch)[:, 1]
    floor = height[~data.tail].min()          # 地面：身體其他部分的最低點（趴著時是肚子）
    base, rest = _flat_tail(round(body_pitch, 2), round(float(floor), 3))
    _tail(turns, pitch=rest, base=base)
    swing = mesh3d.rotate_y(side)
    for joint in TAIL:
        rotations, _positions = _joints(turns, body_pitch)
        world = rotations[data.rig.index(joint)]
        turns[joint] = turns[joint] @ world.T @ swing @ world


def _head(turns: dict, yaw=0.0, pitch=0.0, roll=0.0) -> None:
    """轉頭：脖子和頭各分擔一半，彎的地方比較自然。"""
    turns["neck"] = _turn(yaw / 2, pitch / 2, roll / 2)
    turns["head"] = _turn(yaw / 2, pitch / 2, roll / 2)


# ---------------- 三種基本姿勢 ----------------
# 後腿折起來坐下：大腿往前、小腿往後折、腳掌往前平放
SIT_HIND = (-72, 128, -58, 0)
SIT_FRONT = (10, 0, 0, -10)      # 坐著時前腿稍微往後收，靠近後腳
# 坐著時脊椎每一節往前彎幾度。這隻貓的身體比前腿長很多，脊椎要彎成弧形，
# 上半身才能挺直、肩膀落在前腳正上方；不彎的話身體會斜斜地往後拖得很長。
SIT_CURL = 14
SPINE = ("spine1", "spine2", "spine3")
SIT_TAIL = -45                   # 坐著時尾巴每一節沿著地面往旁邊繞幾度（繞到看得見的那一側）
# 趴著睡：身體放平貼地，前腿往前平放，後腿折起來收在屁股下面
# （大腿往前斜、膝蓋往後折、腳掌往前收在身體下方。角度是搜尋「肚子貼地、腳掌貼地、
#   腳尖朝前、腳不能伸出屁股後面」找出來的；伸出去的話看起來像在往後蹬）
LIE_FRONT = (-75, 0, 0, 68)
LIE_HIND = (-40, 80, -60, 0)
SLEEP_TAIL = -40                 # 尾巴沿著地面繞到身體另一側
# 討摸時右前腳的角度（上臂、手肘、手腕、腳掌）：上臂往前抬，手肘往上折，
# 前腳舉在臉旁邊像招手。兩個影格換著播，前腳就會上下招一招
BEG_PAWS = [(-60, -90, 40, 0), (-50, -104, 58, 0)]


def sitting(eyes="open", head_yaw=0.0, head_pitch=0.0, head_roll=0.0, paw=None, tail_side=0.0) -> Mesh:
    """坐著。paw：右前腳舉起來時各關節的角度（討摸用，見 BEG_PAWS）；tail_side：尾巴多繞幾度。"""
    turns = {}
    _legs(turns, "hind_left", SIT_HIND)
    _legs(turns, "hind_right", SIT_HIND)
    _legs(turns, "front_left", SIT_FRONT)
    _legs(turns, "front_right", SIT_FRONT)
    # 脊椎每一節往前彎；肩膀和脖子再轉回來同樣的總角度，前腿才會垂直、頭才不會低下去
    curl = SIT_CURL * len(SPINE)
    for joint in SPINE:
        turns[joint] = mesh3d.rotate_x(SIT_CURL)
    turns["front_left_shoulder"] = turns["front_right_shoulder"] = mesh3d.rotate_x(-curl)
    _head(turns, head_yaw, head_pitch, head_roll)
    turns["neck"] = mesh3d.rotate_x(-curl) @ turns["neck"]
    angle = _settle(turns)            # 先用兩隻前腳都著地的姿勢決定身體的傾斜
    _lay_tail(turns, angle, side=SIT_TAIL + tail_side)         # 尾巴平放，繞到身體旁邊
    if paw:                           # 最後才把右前腳舉起來，身體的傾斜不受影響
        _legs(turns, "front_right", paw)
    return _mesh(turns, angle, eyes)


def standing(legs=(0, 0, 0, 0), body_pitch=0.0, front_reach=0.0, eyes="open",
             head_yaw=0.0, head_pitch=0.0, head_roll=0.0, tail_wag=0.0, lift=0.0) -> Mesh:
    """站著（走路、伸懶腰用）。

    legs：四條腿往前擺的角度，順序是左前、右前、左後、右後。
    front_reach：兩隻前腿額外往前伸的角度（伸懶腰）；脊椎會自動前傾讓腳著地，body_pitch 用不到。
    """
    left_front, right_front, left_hind, right_hind = legs
    turns = {}
    for leg, angle in (("front_left", left_front + front_reach), ("front_right", right_front + front_reach)):
        # 往前擺時手腕往回彎，腳掌才會平貼地面
        _legs(turns, leg, (-angle, 0, 0, angle * 0.8))
    for leg, angle in (("hind_left", left_hind), ("hind_right", right_hind)):
        # 往前跨時膝蓋多彎一點，把腳提起來
        _legs(turns, leg, (-angle, max(angle, 0) * 0.6, -max(angle, 0) * 0.6, 0))
    _tail(turns, side=tail_wag * 60)
    _head(turns, head_yaw, head_pitch, head_roll)
    return pose(turns, eyes, settle=front_reach != 0, lift=lift)


def sleeping(breathe=0.0) -> Mesh:
    """趴著睡：身體平貼地面，頭低下來靠近前腳。breathe：身體隨呼吸鼓起來多少（0 到 1）。

    身體不傾斜（body_pitch = 0）；腿的角度已經讓前腳、後腳、肚子都差不多貼地，不用 _settle。
    """
    turns = {}
    _legs(turns, "hind_left", LIE_HIND)
    _legs(turns, "hind_right", LIE_HIND)
    _legs(turns, "front_left", LIE_FRONT)
    _legs(turns, "front_right", LIE_FRONT)
    # 脖子往下彎、頭稍微抬回來，下巴才會靠在前腳上；兩個都往看的人這邊轉一點，看得到臉
    turns["neck"] = _turn(yaw=20, pitch=35, roll=-5)
    turns["head"] = _turn(yaw=20, pitch=-5, roll=-8)
    _lay_tail(turns, 0.0, side=SLEEP_TAIL)
    return _mesh(turns, 0.0, "closed", swell=1.0 + 0.04 * breathe, center=True)


# ---------------- 飯碗（肚子餓時放在貓的前面）----------------
# 碗的剖面（半徑, 高度），沿著碗的材質逆時針走一圈：碗底 → 外牆 → 碗口 → 內牆 → 碗裡的底
BOWL_PROFILE = [(0.0, 0.0), (0.30, 0.0), (0.42, 0.28), (0.36, 0.28), (0.27, 0.06), (0.0, 0.06)]
BOWL_BLUE, BOWL_CREAM = (124, 192, 232), (250, 238, 220)
BOWL_COLORS = [BOWL_BLUE, BOWL_BLUE, BOWL_CREAM, BOWL_CREAM, BOWL_CREAM]   # 每一段剖面的顏色
BOWL_SIDES = 10
BOWL_SPOT = (-0.3, 0.8)          # 碗放在地上的位置 (x, z)：貓的前方偏右手邊
# 碗裡的飼料：一小堆，剖面從碗裡的底往上隆起；深淺兩種咖啡色交錯，看起來像一顆一顆
# （堆得比碗口高一點，從斜上方看才看得到）
FOOD_PROFILE = [(0.0, 0.065), (0.26, 0.065), (0.33, 0.25), (0.25, 0.33), (0.12, 0.37), (0.0, 0.38)]
FOOD_COLORS = [(150, 92, 48), (176, 112, 60), (150, 92, 48), (176, 112, 60), (150, 92, 48)]


def bowl(food: bool = False, spot=BOWL_SPOT) -> Mesh:
    """飯碗，放在地上的 spot 位置。food：碗裡有沒有飼料。"""
    parts = [mesh3d.lathe(BOWL_PROFILE, BOWL_COLORS, BOWL_SIDES)]
    if food:
        parts.append(mesh3d.lathe(FOOD_PROFILE, FOOD_COLORS, BOWL_SIDES))
    return mesh3d.merge(parts).moved(offset=(spot[0], 0, spot[1]))


def with_bowl(frame: tuple, food: bool = False, spot=BOWL_SPOT) -> tuple:
    """在一個影格裡加上飯碗：碗和貓合成同一個模型，一起轉向、一起畫，前後遮擋才會正確。"""
    cat, view = frame
    return mesh3d.merge([cat, bowl(food, spot)]), view


# ---------------- 吃飯（餵食時播放）----------------
# 身體維持坐姿不動，只有頭往下低，看著前腳正前方那碗飼料
EAT_PITCH = 45
EAT_CHEW = (0, 8)            # 頭再低一點、再抬回來，像在咀嚼
EAT_GAP = 0.45               # 碗的中心離前腳最前端多遠（碗口半徑 0.42，不會壓到腳）


def eating(chew: float = 0.0) -> Mesh:
    """吃飯的姿勢：跟坐著一樣，只是頭低下來。chew：頭再多低幾度。"""
    return sitting(head_pitch=EAT_PITCH + chew)


@lru_cache(maxsize=1)
def eat_spot() -> tuple:
    """吃飯時碗放在哪裡：左右對齊下巴，前後放在前腳正前方，低頭就看得到碗裡。"""
    data = model()
    cat = eating()
    head = cat.verts[data.rig.weights[:, data.rig.index("head")] > 0.3]
    chin = head[head[:, 1].argmin()]
    return float(chin[0]), float(cat.verts[data.front, 2].max()) + EAT_GAP


def bowl_spot(action: str):
    """這個動作的影格裡，碗在地上的位置；沒有碗就回傳 None。"""
    if action == "hungry":
        return BOWL_SPOT
    if action in ("eat", "sit>eat", "eat>sit"):
        return eat_spot()
    return None


# ---------------- 每個動作的影格 ----------------
SIT_VIEW = -32         # 坐著時整隻轉向的角度（斜側面）
WALK_VIEW = 62          # 走路時轉成接近側面；往左走就用負的
STRETCH_VIEW = 52
SLEEP_VIEW = -60        # 從前側方看，看得到臉和身體的長度
SIT_LOOK = 14           # 坐著時頭轉回來一點，看向使用者
LOOK_STEPS = 3          # 視線跟著游標：左右各幾格
LOOK_ANGLE = 36         # 頭最多往左右轉幾度
TRANSITION_STEPS = 5    # 換姿勢時（例如坐下 → 走路）中間補幾格過渡
SMOOTH_STEPS = 2        # 同一個動作的兩個關鍵影格之間再補幾格，動畫才順
HUNGRY_YAW = -20        # 肚子餓時頭轉向飯碗（負的：轉向貓自己的右手邊）
HUNGRY_PITCH = 24       # 低頭看碗

# 每個動作屬於哪一種基本姿勢（切換動作時，桌寵視窗用它找過渡影格）
POSE_OF = {"idle": "sit", "purr": "sit", "beg": "sit", "hungry": "sit",
           "walk": "walk", "stretch": "walk", "walk_left": "walk_left", "sleep": "sleep", "eat": "eat"}


def pose_of(action: str) -> str:
    """這個動作屬於哪一種基本姿勢；沒列出來的動作當作坐姿。"""
    return POSE_OF.get(action, "sit")


def _sit(view=SIT_VIEW, **settings) -> tuple:
    settings.setdefault("head_yaw", SIT_LOOK)
    return sitting(**settings), view


def _walk_frames(direction: int) -> list:
    """走路的四個影格：對角的兩條腿一起往前。direction：1 往右、-1 往左。"""
    swing = 22
    steps = [(swing, -swing, -swing, swing), (0, 0, 0, 0), (-swing, swing, swing, -swing), (0, 0, 0, 0)]
    wags = [0.10, 0.0, -0.10, 0.0]
    return [(standing(legs=legs, tail_wag=wag, head_yaw=-direction * 22), direction * WALK_VIEW)
            for legs, wag in zip(steps, wags)]


def blend(start: Mesh, end: Mesh, amount: float) -> Mesh:
    """兩個姿勢之間的過渡姿勢。所有姿勢的頂點編號都一樣，所以把每個頂點的位置做內插就好。"""
    verts = start.verts + (end.verts - start.verts) * amount
    return Mesh(verts, end.faces, end.colors, skeleton.inner_points(verts, end.faces, HEIGHT * 1e-3))


def ease(t: float) -> float:
    """慢 → 快 → 慢的曲線（0 到 1）。換姿勢時用它，起步和停下來才不會頓一下。"""
    return 0.5 - 0.5 * np.cos(np.pi * t)


def smooth(keys: list, steps: int = SMOOTH_STEPS) -> list:
    """在每兩個相鄰的關鍵影格之間補上 steps 格中間姿勢。
    動畫會循環播放，所以最後一格也要補到第一格。"""
    if len(keys) < 2:
        return list(keys)
    result = []
    for index, (mesh, view) in enumerate(keys):
        next_mesh, next_view = keys[(index + 1) % len(keys)]
        result.append((mesh, view))
        for step in range(1, steps + 1):
            amount = step / (steps + 1)
            result.append((blend(mesh, next_mesh, amount), view + (next_view - view) * amount))
    return result


def _transitions(frames: dict) -> dict:
    """基本姿勢兩兩之間的過渡影格，名稱像 "sit>walk"。模型的姿勢和轉向的角度都一起內插。"""
    first = {"sit": frames["idle"][0], "walk": frames["walk"][1],
             "walk_left": frames["walk_left"][1], "sleep": frames["sleep"][0]}
    pairs = [(old, new) for old in first for new in first if old != new]
    # 吃飯只會從坐著開始、吃完回到坐著（餵食後接開心的動作），所以只做這兩段
    first["eat"] = frames["eat"][0]
    pairs += [("sit", "eat"), ("eat", "sit")]
    amounts = [ease((step + 1) / (TRANSITION_STEPS + 1)) for step in range(TRANSITION_STEPS)]
    result = {}
    for old, new in pairs:
        (old_mesh, old_view), (new_mesh, new_view) = first[old], first[new]
        result[f"{old}>{new}"] = [(blend(old_mesh, new_mesh, amount),
                                   old_view + (new_view - old_view) * amount) for amount in amounts]
    return result


def build_frames() -> dict:
    """每個動作的影格清單。每個影格是 (模型, 整隻轉向的角度)。"""
    frames = {
        # 待機：頭輕輕左右看、尾巴慢慢擺，偶爾眨一次眼
        "idle": [_sit(), _sit(head_yaw=SIT_LOOK + 4, tail_side=2), _sit(head_yaw=SIT_LOOK + 7, tail_side=4),
                 _sit(head_yaw=SIT_LOOK + 4, tail_side=2), _sit(), _sit(head_yaw=SIT_LOOK - 4, tail_side=-2),
                 _sit(eyes="closed", tail_side=-4), _sit(head_yaw=SIT_LOOK - 4, tail_side=-2)],
        "walk": _walk_frames(1),
        "walk_left": _walk_frames(-1),
        "sleep": [(sleeping(0.0), SLEEP_VIEW), (sleeping(1.0), SLEEP_VIEW)],
        # 伸懶腰：前腿往前伸、前半身壓低、屁股翹高
        "stretch": [(standing(front_reach=48, eyes="closed", head_pitch=-10, tail_wag=0.08), STRETCH_VIEW),
                    (standing(front_reach=56, eyes="closed", head_pitch=-14, tail_wag=-0.08), STRETCH_VIEW)],
        # 開心：瞇眼、歪頭
        "purr": [_sit(eyes="closed", head_roll=9), _sit(eyes="closed", head_roll=-9)],
        # 討摸：抬頭看著你，舉起一隻前腳招手
        "beg": [_sit(head_pitch=-12, head_roll=5, paw=BEG_PAWS[0]),
                _sit(head_pitch=-12, head_roll=-5, paw=BEG_PAWS[1])],
        # 肚子餓：低頭看前面的空飯碗（飯碗等補完中間影格再加，碗不會動）
        "hungry": [_sit(head_pitch=HUNGRY_PITCH, head_yaw=HUNGRY_YAW),
                   _sit(head_pitch=HUNGRY_PITCH + 6, head_yaw=HUNGRY_YAW, tail_side=3)],
        # 吃飯：趴低把臉埋進裝了飼料的碗，頭一低一抬地咀嚼
        "eat": [(eating(chew), SIT_VIEW) for chew in EAT_CHEW],      # 跟坐著同一個角度，不轉身
    }
    transitions = _transitions(frames)                 # 用關鍵影格算，所以要在補中間影格之前
    # 3D 特效：開心時兩顆愛心、睡覺時 Zzz。加在關鍵影格上，補中間影格時特效也會跟著慢慢飄
    # （要在算完過渡影格之後才加：過渡影格是貓和貓之間內插，頂點數要一樣）
    for name, effect in (("purr", effects3d.hearts), ("sleep", effects3d.sleep_z)):
        frames[name] = [(mesh3d.merge([mesh, effect(index, view)]), view)
                        for index, (mesh, view) in enumerate(frames[name])]
    frames = {name: smooth(keys) for name, keys in frames.items()}
    frames.update(transitions)
    # 看游標：坐著、頭由左轉到右。第幾張由游標位置決定（不是照順序播），正中間那張和待機第一格一樣
    frames["look"] = [_sit(head_yaw=SIT_LOOK + LOOK_ANGLE * step / LOOK_STEPS)
                      for step in range(-LOOK_STEPS, LOOK_STEPS + 1)]
    # 最後才加飯碗：碗不會動，不用補中間影格，而且有碗和沒碗的模型頂點數不同，不能互相內插
    for name in list(frames):
        spot = bowl_spot(name)
        if spot is not None:
            food = name != "hungry"
            frames[name] = [with_bowl(frame, food, spot) for frame in frames[name]]
    return frames
