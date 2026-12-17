"""骨架動畫：讓一整塊的模型像有關節一樣彎曲。

骨架的資料由 glb_loader.py 從 assets/cat.glb 讀出來：
    關節   每個關節的名稱、上一層關節（parent）、靜止時的位置
    權重   每個頂點受哪些關節影響、各佔多少（加起來是 1）

擺姿勢分兩步：
1. 正向運動學（joint_transforms）：從最上層的關節開始，一層一層往下算。
   每個關節有自己的旋轉；它在世界中的旋轉 = 上一層的旋轉 × 自己的旋轉，
   所以轉動肩膀，手肘、手腕、腳掌都會跟著動。
2. 蒙皮（skin）：每個頂點分別跟著它的每個關節移動，再依權重取加權平均。
   關節附近的頂點同時受兩根骨頭影響，所以彎曲的地方是平順的，不會斷開。
   這個做法叫 linear blend skinning。
"""
import numpy as np


class Rig:
    """一副骨架。

    names：關節名稱；parents：每個關節上一層關節的編號（最上層是 -1）；
    rest：靜止時每個關節的位置 (J, 3)；weights：每個頂點對每個關節的權重 (N, J)。
    """

    def __init__(self, names, parents, rest, weights):
        self.names = list(names)
        self.parents = list(parents)
        self.rest = np.asarray(rest, dtype=float).reshape(-1, 3)
        self.weights = np.asarray(weights, dtype=float)
        for index, parent in enumerate(self.parents):
            if parent >= index:                  # 上一層一定要排在前面，才能由上往下算
                raise ValueError(f"關節 {self.names[index]} 排在它的上一層關節前面")

    def index(self, name: str) -> int:
        return self.names.index(name)


def joint_transforms(rig: Rig, turns: dict, offset=(0, 0, 0)):
    """正向運動學：算出擺好姿勢後，每個關節在世界中的旋轉和位置。

    turns：{關節名稱: 3×3 旋轉矩陣}，沒寫到的關節就是不轉。
    offset：整隻的位移（加在最上層的關節上）。
    """
    unknown = set(turns) - set(rig.names)
    if unknown:
        raise ValueError(f"骨架裡沒有這些關節：{sorted(unknown)}")
    count = len(rig.names)
    rotations = np.zeros((count, 3, 3))
    positions = np.zeros((count, 3))
    for index, name in enumerate(rig.names):
        local = np.asarray(turns.get(name, np.eye(3)), dtype=float)
        parent = rig.parents[index]
        if parent < 0:
            rotations[index] = local
            positions[index] = rig.rest[index] + np.asarray(offset, dtype=float)
        else:
            rotations[index] = rotations[parent] @ local
            # 關節的位置：從上一層關節出發，沿著（被上一層轉過的）骨頭走到這裡
            positions[index] = positions[parent] + rotations[parent] @ (rig.rest[index] - rig.rest[parent])
    return rotations, positions


def skin(rig: Rig, verts, rotations, positions):
    """蒙皮：回傳擺好姿勢後的頂點座標。"""
    verts = np.asarray(verts, dtype=float)
    if len(verts) != len(rig.weights):
        raise ValueError(f"模型有 {len(verts)} 個頂點，骨架的權重卻有 {len(rig.weights)} 筆")
    result = np.zeros_like(verts)
    for index in range(len(rig.names)):
        weight = rig.weights[:, index]
        affected = weight > 0
        if not affected.any():
            continue
        # 這個頂點如果完全跟著這個關節：先看它相對關節的位置，轉過去，再放到關節的新位置
        moved = (verts[affected] - rig.rest[index]) @ rotations[index].T + positions[index]
        result[affected] += weight[affected, None] * moved
    return result


def inner_points(verts, faces, step):
    """每個面的內部參考點：從面的中心往內退一小步。

    模型變形之後，舊的參考點不能用了，所以依頂點的排列順序重新算
    （頂點逆時針排列時，外積的方向朝外）。
    """
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    normals = np.cross(b - a, c - a)
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    return (a + b + c) / 3 - normals / np.where(lengths == 0, 1, lengths) * step

