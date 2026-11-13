"""產生 3D 貓的模型檔 miaoban/ui/cat_model.npz。

只有要修改貓的造型時才需要執行；平常執行桌寵只會讀取已經產生好的模型檔。
執行前要另外安裝兩個套件：pip install scikit-image fast-simplification
執行方式：python scripts/build_cat_model.py

做法分三步：
1. 用「距離函數」描述形狀：對空間中任何一點，算出它離貓的表面多遠
   （在貓裡面是負的，外面是正的）。整隻貓由很多圓球、膠囊形狀組成，
   用「平滑聯集」把它們融在一起，所以腿和身體之間是圓滑的過渡，沒有接縫。
2. 把空間切成小格子，每格算一次距離，再用 marching cubes 演算法
   找出距離剛好是 0 的那一層表面，轉成幾萬個小三角形。
3. 用「簡化」演算法把小三角形合併成幾百個大三角形，就得到低多邊形的樣子。
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OUTPUT = Path(__file__).resolve().parent.parent / "miaoban" / "ui" / "cat_model.npz"
CELL = 0.03                   # 格子的邊長：越小越精細，也越慢


# ---------------- 距離函數的基本形狀 ----------------
def ellipsoid(p, center, radii, power=2.0):
    """橢圓球（近似的距離）。power 大於 2 時會變得比較方，像磨圓的方塊。"""
    radii = np.asarray(radii, dtype=float)
    scaled = np.abs((p - np.asarray(center)) / radii)
    k = (scaled ** power).sum(axis=-1) ** (1.0 / power)
    return (k - 1.0) * radii.min()


def capsule(p, a, b, ra, rb, squash=(1, 1, 1)):
    """膠囊：從 a 點到 b 點的一段，a 端粗細 ra、b 端粗細 rb。squash 可以把它壓扁。"""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    squash = np.asarray(squash, dtype=float)
    pa, ba = (p - a) * squash, (b - a) * squash
    t = np.clip((pa @ ba) / (ba @ ba), 0, 1)          # p 在線段上最近的位置（0 是 a，1 是 b）
    radius = ra + (rb - ra) * t
    return np.linalg.norm(pa - t[..., None] * ba, axis=-1) - radius


def chain(p, points, radii):
    """一串連續的膠囊（尾巴）。"""
    result = None
    for i in range(len(points) - 1):
        d = capsule(p, points[i], points[i + 1], radii[i], radii[i + 1])
        result = d if result is None else np.minimum(result, d)
    return result


def smooth_union(a, b, k):
    """平滑聯集：兩個形狀合在一起，交界處用半徑約 k 的圓角融合。"""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def union_all(shapes, k):
    result = shapes[0]
    for shape in shapes[1:]:
        result = smooth_union(result, shape, k)
    return result


# ---------------- 貓的各個部位 ----------------
TAIL_POINTS = [(0.05, 0.30, -0.96), (0.48, 0.22, -1.32), (1.08, 0.19, -1.20),
               (1.50, 0.17, -0.70), (1.58, 0.15, 0.05)]
TAIL_RADII = [0.24, 0.21, 0.18, 0.14, 0.08]


def tail_sdf(p):
    return chain(p, TAIL_POINTS, TAIL_RADII)


def sitting_body_sdf(p):
    """坐著的身體（不含頭）：軀幹、胸口、後腿、前腿、腳掌、尾巴。"""
    core = [
        capsule(p, (0, 0.70, -0.52), (0, 1.52, 0.02), 0.72, 0.64),      # 軀幹：屁股到肩膀
        capsule(p, (0, 1.52, 0.02), (0, 2.02, 0.26), 0.64, 0.52),       # 肩膀到脖子（很粗，幾乎沒有脖子）
        ellipsoid(p, (0, 1.28, 0.30), (0.54, 0.66, 0.40)),              # 胸口往前挺
        ellipsoid(p, (0, 1.20, -0.36), (0.60, 0.80, 0.52)),             # 背部拱起
    ]
    for side in (-1, 1):
        core.append(ellipsoid(p, (side * 0.58, 0.58, -0.22), (0.40, 0.58, 0.70)))     # 大腿
    body = union_all(core, 0.12)
    # 腿和腳掌用比較小的圓角接上去，才看得出是一根一根分開的
    limbs = []
    for side in (-1, 1):
        limbs += [
            capsule(p, (side * 0.28, 1.30, 0.46), (side * 0.28, 0.26, 0.60), 0.25, 0.17),   # 前腿（接近垂直）
            ellipsoid(p, (side * 0.28, 0.14, 0.72), (0.19, 0.14, 0.26)),                    # 前腳掌
            capsule(p, (side * 0.66, 0.15, 0.12), (side * 0.66, 0.15, 0.66), 0.16, 0.15),   # 後腳掌
        ]
    for limb in limbs:
        body = smooth_union(body, limb, 0.05)
    return smooth_union(body, tail_sdf(p), 0.06)


def head_sdf(p):
    """頭（以頭的中心為原點）：方中帶圓的頭骨、下巴、嘴部、耳朵。"""
    shapes = [
        ellipsoid(p, (0, 0.04, 0.0), (0.68, 0.46, 0.52), power=2.8),    # 頭骨：寬，比圓球方一點
        ellipsoid(p, (0, -0.24, 0.12), (0.46, 0.26, 0.40), power=2.6),  # 下巴：比頭骨窄，臉往下收
        ellipsoid(p, (0, -0.22, 0.44), (0.22, 0.15, 0.18)),             # 嘴部：只突出一點點
    ]
    for side in (-1, 1):
        shapes.append(ellipsoid(p, (side * 0.38, -0.12, 0.20), (0.26, 0.22, 0.28)))   # 臉頰
    head = union_all(shapes, 0.08)
    for side in (-1, 1):
        # 耳朵：壓扁的圓錐，長在頭頂兩個角上
        ear = capsule(p, (side * 0.38, 0.24, -0.06), (side * 0.52, 0.96, -0.10), 0.34, 0.04,
                      squash=(1, 1, 2.4))
        head = smooth_union(head, ear, 0.04)
    return head


def stand_body_sdf(p):
    """站著的軀幹（不含頭、腿、尾巴；腿另外做，才能前後擺動）。貓面向 +z。"""
    shapes = [
        capsule(p, (0, 1.14, -0.70), (0, 1.16, 0.48), 0.50, 0.50),      # 軀幹
        ellipsoid(p, (0, 1.12, 0.52), (0.48, 0.54, 0.42)),              # 胸口
        ellipsoid(p, (0, 1.16, -0.72), (0.50, 0.52, 0.44)),             # 屁股
        capsule(p, (0, 1.26, 0.58), (0, 1.64, 0.84), 0.44, 0.38),       # 脖子
    ]
    for side in (-1, 1):
        shapes.append(ellipsoid(p, (side * 0.30, 1.06, 0.48), (0.26, 0.36, 0.30)))    # 肩膀
        shapes.append(ellipsoid(p, (side * 0.33, 1.06, -0.68), (0.28, 0.40, 0.34)))   # 髖部
    return union_all(shapes, 0.12)


def leg_sdf(p):
    """一條腿（以腿根為原點，往下長）。四條腿都用這一個。"""
    leg = capsule(p, (0, 0.05, 0), (0, -0.82, 0.04), 0.23, 0.15)
    paw = ellipsoid(p, (0, -0.92, 0.14), (0.17, 0.12, 0.24))
    return smooth_union(leg, paw, 0.05)


def sleep_body_sdf(p):
    """趴著睡的身體（不含頭、尾巴）：身體橫躺，沿著 x 軸。"""
    shapes = [
        ellipsoid(p, (0.10, 0.42, -0.10), (1.00, 0.44, 0.62)),          # 身體
        ellipsoid(p, (0.66, 0.46, -0.05), (0.50, 0.50, 0.60)),          # 後腿那一側鼓起
        ellipsoid(p, (-0.50, 0.42, 0.00), (0.46, 0.44, 0.56)),          # 肩膀
        capsule(p, (-0.80, 0.14, 0.42), (-0.25, 0.14, 0.60), 0.14, 0.13),   # 收在身體前面的前腳
    ]
    return union_all(shapes, 0.12)


# ---------------- 轉成三角形 ----------------
def to_mesh(sdf, low, high, target_faces):
    """把距離函數轉成低多邊形。回傳 (頂點, 三角形, 每個面的內部參考點)。"""
    import fast_simplification
    from skimage import measure

    axes = [np.arange(lo, hi + CELL, CELL) for lo, hi in zip(low, high)]
    grid = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)
    verts, faces, _normals, _values = measure.marching_cubes(sdf(grid), level=0.0,
                                                             spacing=(CELL, CELL, CELL))
    verts = verts + np.asarray(low)
    verts, faces = verts.astype(np.float32), faces.astype(np.int32)
    for _ in range(6):                    # 一次減太多會把形狀壓壞，所以分幾次慢慢減
        if len(faces) <= target_faces * 1.1:
            break
        before = len(faces)
        verts, faces = fast_simplification.simplify(
            verts, faces, target_reduction=1 - target_faces / len(faces), agg=4)
        verts, faces = verts.astype(np.float32), faces.astype(np.int32)
        if len(faces) >= before:
            break
    verts = verts.astype(float)
    # 內部參考點：從每個面的中心，往距離變小的方向（形狀內部）走一小步
    centers = verts[faces].mean(axis=1)
    step = 0.02
    gradient = np.stack([sdf(centers + offset) - sdf(centers - offset)
                         for offset in np.eye(3) * step], axis=-1)
    gradient /= np.maximum(np.linalg.norm(gradient, axis=-1, keepdims=True), 1e-9)
    return verts, faces, centers - gradient * 0.1


# 每個零件：名稱 → (距離函數, 格子範圍的最小角, 最大角, 目標面數)
PARTS = {
    "sit": (sitting_body_sdf, (-1.3, -0.06, -1.8), (2.0, 2.7, 1.2), 400),
    "head": (head_sdf, (-1.1, -0.8, -0.8), (1.1, 1.2, 0.9), 220),
    "stand": (stand_body_sdf, (-0.9, 0.3, -1.4), (0.9, 2.2, 1.4), 260),
    "leg": (leg_sdf, (-0.4, -1.2, -0.4), (0.4, 0.4, 0.6), 60),
    "sleep": (sleep_body_sdf, (-1.3, -0.2, -0.9), (1.4, 1.1, 0.9), 240),
}


def main() -> None:
    data = {}
    for name, (sdf, low, high, target_faces) in PARTS.items():
        verts, faces, inner = to_mesh(sdf, low, high, target_faces)
        data[f"{name}_verts"], data[f"{name}_faces"], data[f"{name}_inner"] = verts, faces, inner
        print(f"{name}：{len(faces)} 面")
    # 坐姿的身體包含尾巴。哪些面屬於尾巴（要塗成深色）：離尾巴很近，而且在身體後方或右側
    centers = data["sit_verts"][data["sit_faces"]].mean(axis=1)
    data["sit_tail"] = (tail_sdf(centers) < 0.03) & ((centers[:, 2] < -1.12) | (centers[:, 0] > 0.72))
    np.savez_compressed(OUTPUT, **data)
    print(f"已輸出 {OUTPUT}")


if __name__ == "__main__":
    main()
