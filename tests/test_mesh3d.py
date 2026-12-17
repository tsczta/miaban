"""3D 繪圖的測試：旋轉、明暗、遮擋、輸出的圖。只用 numpy，不需要視窗。"""
import numpy as np
import pytest

from miaoban.ui import mesh3d
from miaoban.ui.mesh3d import Mesh

RED, BLUE = (255, 0, 0), (0, 0, 255)


def square(z, color, half=1.0):
    """一個正對鏡頭的正方形（兩個三角形），放在深度 z 的位置。"""
    verts = [(-half, -half, z), (half, -half, z), (half, half, z), (-half, half, z)]
    faces = [(0, 1, 2), (0, 2, 3)]
    inner = [(0, 0, z - 1)] * 2          # 內部在後面，所以正面朝向看的人
    return Mesh(verts, faces, [color] * 2, inner)


def draw(mesh, **options):
    options.setdefault("tilt", 0)
    return mesh3d.render(mesh, size=40, scale=10, center=(0, 0), **options)


# ---- 旋轉 ----
def test_rotate_y_turns_front_to_the_right():
    assert mesh3d.rotate_y(90) @ np.array([0, 0, 1]) == pytest.approx([1, 0, 0], abs=1e-9)


def test_rotate_x_tilts_top_toward_viewer():
    assert mesh3d.rotate_x(90) @ np.array([0, 1, 0]) == pytest.approx([0, 0, 1], abs=1e-9)


def test_rotation_keeps_lengths():
    point = np.array([1.0, 2.0, 3.0])
    turned = mesh3d.rotate_z(37) @ mesh3d.rotate_y(52) @ point
    assert np.linalg.norm(turned) == pytest.approx(np.linalg.norm(point))


# ---- 法向量與明暗 ----
def test_normals_point_away_from_inside():
    # 四面體，內部參考點在中心：不管頂點怎麼排，法向量都要朝外
    verts = np.array([(1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)], dtype=float)
    faces = np.array([(0, 1, 2), (0, 3, 1), (0, 2, 3), (1, 2, 3)])
    normals = mesh3d.face_normals(verts, faces, np.zeros((4, 3)))
    centers = verts[faces].mean(axis=1)
    assert np.all(np.sum(normals * centers, axis=1) > 0)        # 每個面都朝外
    assert np.linalg.norm(normals, axis=1) == pytest.approx(1.0)


def test_face_toward_light_is_brighter():
    colors = np.array([[200.0, 200.0, 200.0]] * 2)
    normals = np.array([mesh3d.LIGHT, -mesh3d.LIGHT])           # 一個正對光、一個背光
    lit, dark = mesh3d.shade(colors, normals)
    assert lit[0] > dark[0]
    assert dark[0] == pytest.approx(200 * mesh3d.AMBIENT)       # 背光面只剩基本亮度


def test_shade_never_exceeds_255():
    result = mesh3d.shade(np.array([[255.0, 255.0, 255.0]]), np.array([mesh3d.LIGHT]))
    assert result.max() <= 255


# ---- 畫成圖片 ----
def test_render_output_shape_and_transparency():
    image = draw(square(0, RED))
    assert image.shape == (40, 40, 4) and image.dtype == np.uint8
    assert image[20, 20, 3] == 255          # 中間有東西
    assert image[1, 1, 3] == 0              # 角落是透明的


def test_nearer_face_hides_farther_face():
    near_red = mesh3d.merge([square(1, RED), square(-1, BLUE)])
    near_blue = mesh3d.merge([square(-1, RED), square(1, BLUE)])
    red_pixel, blue_pixel = draw(near_red)[20, 20], draw(near_blue)[20, 20]
    assert red_pixel[0] > 0 and red_pixel[2] == 0           # 紅的在前面，只看到紅色
    assert blue_pixel[2] > 0 and blue_pixel[0] == 0         # 換藍的在前面


def test_drawing_order_does_not_matter():
    # 深度緩衝區的重點：不管先畫哪一個，結果都一樣
    a = draw(mesh3d.merge([square(1, RED), square(-1, BLUE)]))
    b = draw(mesh3d.merge([square(-1, BLUE), square(1, RED)]))
    assert np.array_equal(a, b)


def test_edges_are_smoothed():
    # 轉 30 度讓邊緣變斜的，邊緣上應該有半透明的像素（反鋸齒）
    turned = square(0, RED).moved(mesh3d.rotate_z(30))
    alpha = draw(turned)[:, :, 3]
    assert np.any((alpha > 0) & (alpha < 255))


def test_scale_changes_size_on_screen():
    small = (mesh3d.render(square(0, RED), 40, scale=5, center=(0, 0), tilt=0)[:, :, 3] > 0).sum()
    large = (mesh3d.render(square(0, RED), 40, scale=10, center=(0, 0), tilt=0)[:, :, 3] > 0).sum()
    assert large == pytest.approx(small * 4, rel=0.15)        # 邊長兩倍，面積四倍


def test_shape_outside_view_is_skipped():
    far_away = square(0, RED).moved(offset=(100, 0, 0))
    assert draw(far_away)[:, :, 3].max() == 0


# ---- 合併與移動 ----
def test_merge_shifts_vertex_numbers():
    both = mesh3d.merge([square(0, RED), square(1, BLUE)])
    assert len(both.verts) == 8 and len(both.faces) == 4
    assert both.faces[2].min() >= 4                            # 第二個零件用的是後面那四個頂點


# ---- 旋轉體 ----
# 一個簡單的碗：碗底 → 外牆 → 碗口 → 內牆 → 碗裡的底
BOWL = [(0, 0), (1, 0), (1.5, 1), (1.3, 1), (0.8, 0.2), (0, 0.2)]


def test_lathe_makes_one_color_per_face_and_no_flat_triangles():
    bowl = mesh3d.lathe(BOWL, [RED, RED, BLUE, BLUE, BLUE], sides=8)
    assert len(bowl.verts) == len(BOWL) * 8
    # 剖面有 5 段：中間 3 段每段 8 片四邊形（16 個三角形）；第一段和最後一段一端在中心，只剩 8 個三角形
    assert len(bowl.faces) == 3 * 16 + 2 * 8
    assert len(bowl.colors) == len(bowl.faces)
    a, b, c = (bowl.verts[bowl.faces[:, i]] for i in range(3))
    assert np.linalg.norm(np.cross(b - a, c - a), axis=1).min() > 1e-9


def test_lathe_normals_follow_the_profile():
    # 每一段剖面塗不同的顏色，就能用顏色找出每個面屬於哪一段
    parts = ["bottom", "outer_wall", "rim", "inner_wall", "floor"]
    bowl = mesh3d.lathe(BOWL, [(index, 0, 0) for index in range(5)], sides=8)
    segment = np.array(parts)[bowl.colors[:, 0].astype(int)]
    normals = mesh3d.face_normals(bowl.verts, bowl.faces, bowl.inner)
    centers = bowl.verts[bowl.faces].mean(axis=1)
    # 法向量在水平方向上，是不是指向遠離中心軸的方向
    outward = (centers[:, 0] * normals[:, 0] + centers[:, 2] * normals[:, 2]) / np.hypot(centers[:, 0], centers[:, 2])
    assert (normals[segment == "bottom", 1] < -0.99).all()         # 碗底朝下
    assert (normals[segment == "rim", 1] > 0.99).all()             # 碗口朝上
    assert (normals[segment == "floor", 1] > 0.99).all()           # 碗裡的底朝上（凹進去的地方也對）
    assert (outward[segment == "outer_wall"] > 0.5).all()          # 外牆朝外
    assert (outward[segment == "inner_wall"] < -0.5).all()         # 內牆朝向碗的中心


def test_moved_does_not_change_original():
    original = square(0, RED)
    shifted = original.moved(offset=(5, 0, 0))
    assert original.verts[:, 0].max() == 1 and shifted.verts[:, 0].max() == 6
