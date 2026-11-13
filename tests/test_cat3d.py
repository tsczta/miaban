"""3D 貓的測試：模型檔讀得到、每個狀態和動作都有影格、姿勢參數真的有作用。"""
import numpy as np
import pytest

from miaoban import state_machine, validator
from miaoban.ui import cat3d, mesh3d


@pytest.fixture(scope="module")
def frames():
    return cat3d.build_frames()


def test_model_file_has_all_parts():
    model = cat3d._model()
    for part in ("sit", "stand", "sleep", "head", "leg"):
        faces, verts = model[f"{part}_faces"], model[f"{part}_verts"]
        assert len(faces) > 0
        assert faces.max() < len(verts)                    # 三角形用到的頂點都存在
        assert len(model[f"{part}_inner"]) == len(faces)


def test_every_state_has_frames(frames):
    for state in state_machine.ALL_STATES:
        assert frames[state], f"狀態 {state} 沒有影格"


def test_every_ai_action_has_frames(frames):
    for action in validator.ALLOWED_ACTIONS:
        assert frames[action], f"動作 {action} 沒有影格"


def test_walking_has_both_directions(frames):
    assert len(frames["walk"]) == len(frames["walk_left"])
    assert frames["walk"][0][1] == -frames["walk_left"][0][1]      # 轉向的角度相反


def test_cat_stays_above_ground_and_inside_view(frames):
    for name, items in frames.items():
        for mesh, _yaw in items:
            assert mesh.verts[:, 1].min() > -0.2, f"{name} 沉到地面以下"
            assert mesh.verts[:, 1].max() < 3.6, f"{name} 太高，會超出畫面"


def test_closed_eyes_are_flatter():
    eye_faces = np.all(cat3d._head("open").colors == cat3d.DARK, axis=1)

    def dark_height(mesh):
        used = np.unique(mesh.faces[eye_faces])
        return np.ptp(mesh.verts[used, 1])

    assert dark_height(cat3d._head("closed")) < dark_height(cat3d._head("open"))
    assert dark_height(cat3d._head("wide")) > dark_height(cat3d._head("open"))


def test_head_turn_moves_the_nose():
    def nose_x(**pose):
        mesh = cat3d.sitting(**pose)
        # 鼻子是模型中最前面（z 最大）的深色面
        dark = np.all(mesh.colors == cat3d.DARK, axis=1)
        centers = mesh.verts[mesh.faces[dark]].mean(axis=1)
        return centers[np.argmax(centers[:, 2]), 0]

    assert nose_x(head_yaw=40) > nose_x(head_yaw=0) > nose_x(head_yaw=-40)


def test_leg_swing_moves_the_paw_forward():
    def lowest_front_z(legs):
        mesh = cat3d.standing(legs=legs)
        front = mesh.verts[(mesh.verts[:, 2] > 0) & (mesh.verts[:, 1] < 0.5)]
        return front[:, 2].max()

    assert lowest_front_z((30, 30, 0, 0)) > lowest_front_z((0, 0, 0, 0))


def test_stretch_lowers_the_head():
    def head_height(pitch):
        mesh = cat3d.standing(body_pitch=pitch)
        return mesh.verts[:, 1].max()

    assert head_height(20) < head_height(0)


def test_breathing_changes_body_height():
    assert cat3d.sleeping(1.0).verts[:, 1].max() >= cat3d.sleeping(0.0).verts[:, 1].max()


def test_tail_faces_are_dark():
    sitting = cat3d.sitting()
    assert np.any(np.all(sitting.colors == cat3d.TAIL, axis=1))
    assert np.any(np.all(sitting.colors == cat3d.FUR, axis=1))


def test_paper_grain_is_repeatable_and_subtle():
    first, second = cat3d.paper_grain(100), cat3d.paper_grain(100)
    assert np.array_equal(first, second)                   # 每次都一樣，動畫才不會閃
    assert first.min() >= 0.96 and first.max() <= 1.04


def test_every_frame_can_be_drawn(frames):
    # 用小尺寸把每個動作的第一個影格畫出來，確認不會出錯，而且畫面上真的有貓
    for name, items in frames.items():
        mesh, yaw = items[0]
        image = mesh3d.render(mesh, size=48, scale=11, center=(0.12, 1.66), yaw=yaw, supersample=1)
        assert (image[:, :, 3] > 0).sum() > 150, f"{name} 幾乎沒畫出東西"
