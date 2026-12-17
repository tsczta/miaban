"""簡單的 3D 繪圖：把一堆三角形畫成一張圖。只用 numpy，不需要顯示卡或其他 3D 套件。

座標：x 往右、y 往上、z 朝向看的人。

畫一張圖的步驟（render 函式）：
1. 旋轉：把所有頂點依「左右轉幾度、往下看幾度」旋轉。
2. 明暗：算出每個三角形的法向量（垂直於表面的方向），
   它和光線方向的內積越大，表示越正對光源，顏色就越亮。每個面只有一個顏色，
   所以看得出一片一片的切面，這就是低多邊形（low-poly）風格。
3. 投影：直接丟掉 z，把 x、y 換算成畫面上的像素位置（正交投影，沒有近大遠小）。
4. 遮擋：每個像素記住目前畫在上面的面有多靠近（深度緩衝區 z-buffer），
   只有更靠近的面才能蓋過去，所以前面的腳會擋住後面的身體。
5. 平滑：先畫成幾倍大，再縮小取平均，邊緣就不會有鋸齒。
"""
import math

import numpy as np


class Mesh:
    """一堆三角形。

    verts：每個頂點的座標 (N, 3)
    faces：每個三角形用到哪三個頂點 (M, 3)
    colors：每個三角形的顏色，0–255 (M, 3)
    inner：每個三角形所屬零件的「內部參考點」(M, 3)，用來判斷哪一面朝外
    """

    def __init__(self, verts, faces, colors, inner):
        self.verts = np.asarray(verts, dtype=float).reshape(-1, 3)
        self.faces = np.asarray(faces, dtype=int).reshape(-1, 3)
        self.colors = np.asarray(colors, dtype=float).reshape(-1, 3)
        self.inner = np.asarray(inner, dtype=float).reshape(-1, 3)

    def moved(self, rotation=None, offset=(0, 0, 0)) -> "Mesh":
        """回傳旋轉、平移後的新零件（例如把頭轉向再放到脖子上）。"""
        matrix = np.eye(3) if rotation is None else rotation
        offset = np.asarray(offset, dtype=float)
        return Mesh(self.verts @ matrix.T + offset, self.faces, self.colors,
                    self.inner @ matrix.T + offset)


def merge(parts) -> Mesh:
    """把幾個零件合成一個。頂點編號要跟著往後移。"""
    verts, faces, colors, inner = [], [], [], []
    count = 0
    for part in parts:
        verts.append(part.verts)
        faces.append(part.faces + count)
        colors.append(part.colors)
        inner.append(part.inner)
        count += len(part.verts)
    return Mesh(np.vstack(verts), np.vstack(faces), np.vstack(colors), np.vstack(inner))


def lathe(profile, colors, sides=12) -> Mesh:
    """旋轉體：把一條剖面線繞著 y 軸轉一圈，做出碗、杯子這類圓形的東西。

    profile：剖面上的點 [(半徑, 高度), ...]，要沿著材質的外圍「逆時針」走
             （例如碗：底部由內往外 → 外牆往上 → 碗口 → 內牆往下 → 碗底由外往內）
    colors：每一段剖面的顏色，比點少一個
    sides：繞一圈分成幾片，越少越有低多邊形的感覺

    碗是凹的，用「零件內部的一個點」判斷朝外會出錯，所以直接用剖面算出每個面朝外的方向：
    剖面往 (dr, dy) 走時，材質在左手邊，朝外的方向就是 (dy, -dr)。
    """
    profile = np.asarray(profile, dtype=float)
    angles = np.radians(np.arange(sides) * 360 / sides)
    verts, faces, face_colors, normals = [], [], [], []
    for (r, y) in profile:
        for angle in angles:
            verts.append((r * math.cos(angle), y, r * math.sin(angle)))
    for segment in range(len(profile) - 1):
        (r0, y0), (r1, y1) = profile[segment], profile[segment + 1]
        normal_r, normal_y = y1 - y0, -(r1 - r0)
        for side in range(sides):
            middle = angles[side] + math.pi / sides          # 這一片中間的角度
            normal = (normal_r * math.cos(middle), normal_y, normal_r * math.sin(middle))
            a, b = segment * sides + side, segment * sides + (side + 1) % sides
            c, d = a + sides, b + sides                      # 下一圈對應的兩個點
            for triangle in ((a, b, d), (a, d, c)):
                # 半徑是 0 的那一圈全部擠在中心，會多出面積是 0 的三角形，不要
                corners = np.array([verts[i] for i in triangle])
                if np.linalg.norm(np.cross(corners[1] - corners[0], corners[2] - corners[0])) < 1e-9:
                    continue
                faces.append(triangle)
                face_colors.append(colors[segment])
                normals.append(normal)
    verts, faces = np.array(verts), np.array(faces)
    normals = np.array(normals)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    # 內部參考點：從面的中心往「朝外的反方向」退一小步
    inner = verts[faces].mean(axis=1) - normals * 1e-3
    return Mesh(verts, faces, face_colors, inner)


# ---------------- 旋轉 ----------------
def rotate_y(degrees):
    """繞 y 軸轉（左右轉頭）。正的角度：臉往畫面右邊轉。"""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rotate_x(degrees):
    """繞 x 軸轉（點頭）。正的角度：上面往看的人這邊倒，等於從上方往下看。"""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rotate_z(degrees):
    """繞 z 軸轉（歪頭）。"""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


# ---------------- 明暗 ----------------
LIGHT = np.array([-0.45, 0.80, 0.55])       # 光從左上前方照過來
LIGHT = LIGHT / np.linalg.norm(LIGHT)
AMBIENT = 0.58                              # 背光面也保留的基本亮度
DIFFUSE = 0.52                              # 正對光源時額外增加的亮度


def face_normals(verts, faces, inner):
    """每個三角形朝外的單位法向量。"""
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    normals = np.cross(b - a, c - a)                          # 外積：垂直於兩條邊
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = normals / np.where(lengths == 0, 1, lengths)
    outward = (a + b + c) / 3 - inner                         # 從零件內部指向這個面
    flip = np.sum(normals * outward, axis=1) < 0              # 內積 < 0 表示朝內，要反過來
    normals[flip] *= -1
    return normals


def shade(colors, normals):
    """依面的朝向決定顏色深淺。"""
    facing = np.clip(normals @ LIGHT, 0, 1)                   # 內積：1 正對光源，0 背光
    brightness = AMBIENT + DIFFUSE * facing
    return np.clip(colors * brightness[:, None], 0, 255)


# ---------------- 畫成圖片 ----------------
def render(mesh: Mesh, size: int, scale: float, center=(0.0, 1.3), yaw=0.0, tilt=12.0,
           supersample=2):
    """把模型畫成 size×size 的 RGBA 圖（numpy 陣列，數值 0–255）。

    scale：模型的 1 個單位等於幾個像素；center：模型的哪個 (x, y) 位置放在圖的正中央；
    yaw：整隻左右轉幾度；tilt：從上方往下看幾度。
    """
    rotation = rotate_x(tilt) @ rotate_y(yaw)
    verts = mesh.verts @ rotation.T
    inner = mesh.inner @ rotation.T
    colors = shade(mesh.colors, face_normals(verts, mesh.faces, inner))

    big = size * supersample
    pixels_per_unit = scale * supersample
    screen_x = (verts[:, 0] - center[0]) * pixels_per_unit + big / 2
    screen_y = (center[1] - verts[:, 1]) * pixels_per_unit + big / 2   # 畫面的 y 是往下的
    depth = verts[:, 2]

    image = np.zeros((big, big, 4))
    zbuffer = np.full((big, big), -np.inf)
    for face, color in zip(mesh.faces, colors):
        x0, x1, x2 = screen_x[face]
        y0, y1, y2 = screen_y[face]
        left, right = max(int(min(x0, x1, x2)), 0), min(int(max(x0, x1, x2)) + 1, big)
        top, bottom = max(int(min(y0, y1, y2)), 0), min(int(max(y0, y1, y2)) + 1, big)
        if left >= right or top >= bottom:
            continue
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-9:                                  # 側面正對鏡頭，看起來只是一條線
            continue
        # 這個三角形外框內每個像素的中心點
        px, py = np.meshgrid(np.arange(left, right) + 0.5, np.arange(top, bottom) + 0.5)
        # 重心座標：三個數字都 >= 0 表示這個像素在三角形裡面
        w0 = ((x1 - px) * (y2 - py) - (x2 - px) * (y1 - py)) / area
        w1 = ((x2 - px) * (y0 - py) - (x0 - px) * (y2 - py)) / area
        w2 = 1 - w0 - w1
        z = w0 * depth[face[0]] + w1 * depth[face[1]] + w2 * depth[face[2]]
        region = zbuffer[top:bottom, left:right]
        visible = (w0 >= 0) & (w1 >= 0) & (w2 >= 0) & (z > region)   # 在裡面，而且比原本的近
        region[visible] = z[visible]
        image[top:bottom, left:right][visible] = (*color, 255)

    # 縮小：每 supersample×supersample 個像素取平均（顏色要先乘上透明度再平均）
    alpha = image[:, :, 3:4] / 255
    image[:, :, :3] *= alpha
    small = image.reshape(size, supersample, size, supersample, 4).mean(axis=(1, 3))
    small_alpha = small[:, :, 3:4] / 255
    small[:, :, :3] = small[:, :, :3] / np.where(small_alpha == 0, 1, small_alpha)
    return small.round().astype(np.uint8)
