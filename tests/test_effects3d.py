"""3D 特效（愛心、Zzz）的測試：形狀正確、正對鏡頭、放在畫面裡。"""
import numpy as np

from miaoban.ui import effects3d, mesh3d, skeleton


def outward(mesh):
    """每個面依頂點順序算出的法線，是不是都背對零件的中心（過渡影格靠這個判斷朝外）。"""
    a, b, c = (mesh.verts[mesh.faces[:, k]] for k in range(3))
    normals = np.cross(b - a, c - a)
    return np.einsum("ij,ij->i", normals, (a + b + c) / 3 - mesh.inner) > 0


def test_heart_is_a_closed_puffy_shape():
    heart = effects3d.heart(0.6)
    assert len(heart.faces) == 32                       # 外框 16 個點，前後各 16 個面
    assert np.ptp(heart.verts[:, 0]) == np.float64(np.ptp(heart.verts[:, 0]))
    assert abs(np.ptp(heart.verts[:, 0]) - 0.6) < 0.05   # 寬度就是 size
    assert heart.verts[:, 2].max() > 0 > heart.verts[:, 2].min()   # 前後都鼓起來
    assert outward(heart).all()


def test_letter_z_has_three_strokes_facing_out():
    letter = effects3d.letter_z(0.3)
    assert len(letter.faces) == 3 * 12                  # 三根長方體
    assert abs(np.ptp(letter.verts[:, 1]) - 0.3) < 0.02  # 高度就是 size
    assert outward(letter).all()
    # 過渡影格重算內部參考點時，結果要跟原本一樣朝外
    redone = skeleton.inner_points(letter.verts, letter.faces, 1e-3)
    assert np.allclose(mesh3d.face_normals(letter.verts, letter.faces, redone),
                       mesh3d.face_normals(letter.verts, letter.faces, letter.inner))


def test_facing_puts_the_effect_at_the_screen_position():
    view = -32
    placed = effects3d.facing(effects3d.heart(0.6), (1.0, 2.0, 1.2), view)
    # 用 mesh3d.render 同樣的旋轉轉回畫面座標，中心要剛好在 (1, 2)，而且愛心是正的（沒有轉歪）
    on_screen = placed.verts @ (mesh3d.rotate_x(effects3d.TILT) @ mesh3d.rotate_y(view)).T
    assert np.allclose(on_screen[:16].mean(axis=0)[:2], (1.0, 2.0 + effects3d.heart(0.6).verts[:16, 1].mean()), atol=1e-6)
    assert np.allclose(on_screen[:16, 2], 1.2)          # 外框整圈都在同一個深度：正對鏡頭


def test_effects_float_between_frames():
    first, second = effects3d.hearts(0, -32), effects3d.hearts(1, -32)
    assert first.verts.shape == second.verts.shape       # 頂點數一樣，才能補中間影格
    assert not np.allclose(first.verts, second.verts)
    assert effects3d.sleep_z(0, -60).verts.shape == effects3d.sleep_z(1, -60).verts.shape
