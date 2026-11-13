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
    ball = mesh3d.blob((0, 0, 0), (1, 1, 1), RED)
    normals = mesh3d.face_normals(ball.verts, ball.faces, ball.inner)
    centers = ball.verts[ball.faces].mean(axis=1)
    assert np.all(np.sum(normals * centers, axis=1) > 0)        # 每個面都朝外
    assert np.linalg.norm(normals, axis=1) == pytest.approx(1.0)


def test_face_toward_light_is_brighter():
    colors = np.array([[200.0, 200.0, 200.0]] * 2)
    normals = np.array([mesh3d.LIGHT, -mesh3d.LIGHT])           # 一個正對光、一個背光
    lit, dark = mesh3d.shade(colors, normals)
    assert lit[0] > dark[0]
    assert dark[0] == pytest.approx(200 * mesh3d.AMBIENT)       # 背光面只剩基本亮度


def test_shade_never_exceeds_255():
    result = mesh3d.shade(np.array([[255.0, 255.0, 255.0]]), np.array([mesh3d.LIGHT]),
                          grain=np.array([1.5]))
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


# ---- 基本形狀 ----
def test_blob_fits_inside_its_radii():
    ball = mesh3d.blob((1, 2, 3), (0.5, 1.0, 1.5), RED, sides=8, stacks=5)
    offset = np.abs(ball.verts - np.array([1, 2, 3]))
    assert np.all(offset <= np.array([0.5, 1.0, 1.5]) + 1e-9)
    assert len(ball.faces) == 8 * 2 + 8 * 2 * 3               # 上下各 8 片，中間 3 圈各 16 片


def test_tube_does_not_twist():
    # 一條會轉彎的管子：相鄰兩圈的第一個點應該在同一側，距離不會比中心點的距離大太多
    points = [(0, 0, 0), (0, 1, 0), (0.5, 1.8, 0), (1.5, 2.0, 0)]
    pipe = mesh3d.tube(points, [0.2] * 4, RED, sides=6)
    rings = pipe.verts[:24].reshape(4, 6, 3)
    for i in range(3):
        gap = np.linalg.norm(rings[i + 1, 0] - rings[i, 0])
        spine = np.linalg.norm(np.array(points[i + 1]) - np.array(points[i]))
        assert gap < spine + 0.2


def test_merge_shifts_vertex_numbers():
    both = mesh3d.merge([square(0, RED), square(1, BLUE)])
    assert len(both.verts) == 8 and len(both.faces) == 4
    assert both.faces[2].min() >= 4                            # 第二個零件用的是後面那四個頂點


def test_moved_does_not_change_original():
    original = square(0, RED)
    shifted = original.moved(offset=(5, 0, 0))
    assert original.verts[:, 0].max() == 1 and shifted.verts[:, 0].max() == 6
