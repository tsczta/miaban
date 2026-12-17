"""骨架動畫的測試：用一根兩節的「手臂」確認關節和蒙皮算得對。"""
import numpy as np
import pytest

from miaoban.ui import mesh3d, skeleton


@pytest.fixture
def arm():
    """沿著 y 軸的手臂：肩膀在原點、手肘在高度 1。三個頂點分別在高度 0.5、1、2。"""
    weights = [[1, 0],          # 完全跟著肩膀
               [0.5, 0.5],      # 在手肘上：兩邊各一半
               [0, 1]]          # 完全跟著手肘
    return skeleton.Rig(["shoulder", "elbow"], [-1, 0], [(0, 0, 0), (0, 1, 0)], weights)


ARM_VERTS = np.array([(0, 0.5, 0), (0, 1, 0), (0, 2, 0)], dtype=float)


def test_no_turns_changes_nothing(arm):
    rotations, positions = skeleton.joint_transforms(arm, {})
    assert np.allclose(skeleton.skin(arm, ARM_VERTS, rotations, positions), ARM_VERTS)


def test_offset_moves_everything(arm):
    rotations, positions = skeleton.joint_transforms(arm, {}, offset=(1, 2, 3))
    assert np.allclose(skeleton.skin(arm, ARM_VERTS, rotations, positions), ARM_VERTS + (1, 2, 3))


def test_turning_parent_carries_child(arm):
    # 肩膀繞 z 軸轉 90 度：原本朝上的手臂變成朝左（-x），手肘也跟著過去
    rotations, positions = skeleton.joint_transforms(arm, {"shoulder": mesh3d.rotate_z(90)})
    assert np.allclose(positions[1], (-1, 0, 0))
    moved = skeleton.skin(arm, ARM_VERTS, rotations, positions)
    assert np.allclose(moved[2], (-2, 0, 0))


def test_turning_child_leaves_parent_part_alone(arm):
    rotations, positions = skeleton.joint_transforms(arm, {"elbow": mesh3d.rotate_z(90)})
    moved = skeleton.skin(arm, ARM_VERTS, rotations, positions)
    assert np.allclose(moved[0], ARM_VERTS[0])           # 上臂不動
    assert np.allclose(moved[1], ARM_VERTS[1])           # 手肘上的點在轉軸上，也不動
    assert np.allclose(moved[2], (-1, 1, 0))             # 前臂從手肘往左伸出去


def test_vertex_between_joints_is_blended(arm):
    # 把中間那個頂點移到高度 1.5，它受兩個關節各一半影響
    verts = ARM_VERTS.copy()
    verts[1] = (0, 1.5, 0)
    rotations, positions = skeleton.joint_transforms(arm, {"elbow": mesh3d.rotate_z(90)})
    moved = skeleton.skin(arm, verts, rotations, positions)
    # 跟著肩膀：留在 (0, 1.5, 0)；跟著手肘：轉到 (-0.5, 1, 0)；取平均
    assert np.allclose(moved[1], (-0.25, 1.25, 0))


def test_unknown_joint_is_rejected(arm):
    with pytest.raises(ValueError, match="knee"):
        skeleton.joint_transforms(arm, {"knee": np.eye(3)})


def test_vertex_count_must_match(arm):
    rotations, positions = skeleton.joint_transforms(arm, {})
    with pytest.raises(ValueError, match="頂點"):
        skeleton.skin(arm, ARM_VERTS[:2], rotations, positions)


def test_parent_must_come_first():
    with pytest.raises(ValueError, match="前面"):
        skeleton.Rig(["hand", "arm"], [1, -1], [(0, 1, 0), (0, 0, 0)], [[1, 0]])


def test_inner_points_follow_the_deformed_surface():
    # 一個朝 +z 的三角形（逆時針）：內部參考點應該在它後面
    verts = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0)], dtype=float)
    inner = skeleton.inner_points(verts, np.array([[0, 1, 2]]), step=0.1)
    assert np.allclose(inner[0], (1 / 3, 1 / 3, -0.1))

