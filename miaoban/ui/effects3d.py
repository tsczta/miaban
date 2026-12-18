"""3D 的小特效：開心時的愛心、睡覺時的 Zzz。

做法跟飯碗一樣：做成低多邊形的模型，和貓合成同一個模型一起畫，所以明暗、前後遮擋都一致。
特效要「面向看的人」，所以位置用「畫面的座標」來寫（往右、往上、往前），
再用跟 mesh3d.render 相反的旋轉轉回模型的座標；畫出來時就會剛好正對著鏡頭。
"""
import numpy as np

from . import mesh3d
from .mesh3d import Mesh

TILT = 12                         # 跟 sprites.TILT 一樣：鏡頭從上方往下看幾度
PINK = (255, 128, 160)
BLUE = (124, 192, 232)
HEART_DEPTH = 0.16                # 愛心中間鼓起來多厚
LETTER_DEPTH = 0.08               # Z 的厚度


def _outward(verts, faces, center) -> np.ndarray:
    """調整每個三角形三個頂點的順序，讓外積（法線）朝外，也就是背對 center。

    過渡影格用頂點順序判斷哪一面朝外（skeleton.inner_points），所以順序要一致。
    """
    faces = np.array(faces)
    a, b, c = (verts[faces[:, k]] for k in range(3))
    normals = np.cross(b - a, c - a)
    inward = np.einsum("ij,ij->i", normals, (a + b + c) / 3 - center) < 0
    faces[inward] = faces[inward][:, [0, 2, 1]]
    return faces


def _solid(verts, faces, color, center) -> Mesh:
    """一個凸出來的零件：內部參考點都放在零件中心。"""
    verts = np.asarray(verts, dtype=float)
    faces = _outward(verts, faces, np.asarray(center, dtype=float))
    return Mesh(verts, faces, [color] * len(faces), [center] * len(faces))


def heart(size: float = 0.6) -> Mesh:
    """低多邊形的愛心：愛心形狀的外框，前後中間各鼓起一個尖，像一顆切面寶石。size 是寬度。"""
    angles = np.linspace(0, 2 * np.pi, 16, endpoint=False)
    # 愛心曲線（x = 16 sin³t，y = 13 cos t − 5 cos 2t − 2 cos 3t − cos 4t），縮放到寬度 1
    x = 16 * np.sin(angles) ** 3
    y = 13 * np.cos(angles) - 5 * np.cos(2 * angles) - 2 * np.cos(3 * angles) - np.cos(4 * angles)
    outline = np.stack([x, y - 2, np.zeros_like(x)], axis=1) / 32 * size     # 中心稍微往下，凹口才在中心上方
    front, back = len(outline), len(outline) + 1
    verts = np.vstack([outline, [(0, 0, HEART_DEPTH * size / 0.6)], [(0, 0, -HEART_DEPTH * size / 0.6)]])
    faces = []
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        faces += [(front, i, j), (back, j, i)]
    return _solid(verts, faces, PINK, (0, 0, 0))


def _box(center, width, height, angle=0.0) -> Mesh:
    """一根長方體（Z 的一筆），angle 是在畫面上斜幾度。"""
    w, h, d = width / 2, height / 2, LETTER_DEPTH / 2
    corners = np.array([(sx * w, sy * h, sz * d) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
    corners = corners @ mesh3d.rotate_z(angle).T + center
    faces = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
             (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return _solid(corners, faces, BLUE, center)


def letter_z(size: float = 0.3) -> Mesh:
    """立體的 Z：上橫、斜線、下橫三根長方體。size 是字的高度。"""
    stroke = size * 0.22
    half = size / 2
    diagonal = np.hypot(size, size - stroke)
    tilt = np.degrees(np.arctan2(size - stroke, size))
    return mesh3d.merge([
        _box((0, half - stroke / 2, 0), size, stroke),
        _box((0, -half + stroke / 2, 0), size, stroke),
        _box((0, 0, 0), diagonal, stroke, tilt),
    ])


def facing(part: Mesh, position, view: float) -> Mesh:
    """把特效放在畫面上的 position（往右、往上、往前，單位跟模型一樣），並正對著鏡頭。

    mesh3d.render 會把模型先左右轉 view 度、再往下看 TILT 度；這裡先做相反的旋轉，
    畫出來的時候兩個旋轉抵銷，特效就剛好正對鏡頭、落在 position。
    """
    to_screen = mesh3d.rotate_x(TILT) @ mesh3d.rotate_y(view)
    placed = part.moved(offset=position)
    return Mesh(placed.verts @ to_screen, placed.faces, placed.colors, placed.inner @ to_screen)


# 位置用「畫面的座標」：x 往右、y 往上（跟 sprites.VIEW_CENTER 同一套），z 往鏡頭靠近一點，不會被貓擋住
HEART_SPOTS = [((1.65, 3.10, 1.2), 0.62), ((-1.40, 2.70, 1.2), 0.44)]      # (位置, 大小)
HEART_FLOAT = 0.13                # 兩個影格之間愛心飄上去多高
Z_SPOTS = [[((-0.20, 1.95, 1.2), 0.22), ((0.25, 2.42, 1.2), 0.30)],         # 第一個影格：從頭上冒出來
           [((-0.08, 2.15, 1.2), 0.25), ((0.42, 2.85, 1.2), 0.36)]]         # 第二個影格：往右上飄、變大


def hearts(frame: int, view: float) -> Mesh:
    """開心時的兩顆愛心；frame 是第幾個關鍵影格，兩顆一上一下輪流飄。"""
    parts = []
    for number, ((x, y, z), size) in enumerate(HEART_SPOTS):
        lift = HEART_FLOAT * ((frame + number) % 2)
        parts.append(facing(heart(size), (x, y + lift, z), view))
    return mesh3d.merge(parts)


def sleep_z(frame: int, view: float) -> Mesh:
    """睡覺時飄在頭上的兩個 Z。"""
    return mesh3d.merge([facing(letter_z(size), spot, view) for spot, size in Z_SPOTS[frame % 2]])
