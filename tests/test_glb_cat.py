"""GLB 模型的測試：檔案讀得對、顏色正確、骨架完整、擺姿勢有作用、每個動作都有影格。"""
import json
import struct

import numpy as np
import pytest

from miaoban import state_machine, validator
from miaoban.ui import effects3d, glb_cat, glb_loader, mesh3d
from miaoban.ui.mesh3d import Mesh

needs_model = pytest.mark.skipif(not glb_cat.GLB_FILE.exists(), reason="沒有 assets/cat.glb")


# ---------------- glb_loader：用自己組出來的小檔案測，不依賴貓的模型 ----------------
def _tiny_glb(tmp_path, magic=b"glTF"):
    """組一個最小的 GLB：一個三角形的 3 個頂點座標。"""
    positions = np.array([[0, 0, 0], [1, 0, 0], [0, 2, 0]], dtype=np.float32).tobytes()
    gltf = {"asset": {"version": "2.0"},
            "buffers": [{"byteLength": len(positions)}],
            "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(positions)}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}]}
    text = json.dumps(gltf).encode("utf-8")
    text += b" " * (-len(text) % 4)                      # 每一段的長度要是 4 的倍數
    body = (struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(positions), b"BIN\x00") + positions)
    path = tmp_path / "tiny.glb"
    path.write_bytes(struct.pack("<4sII", magic, 2, 12 + len(body)) + body)
    return path


def test_read_glb_and_accessor(tmp_path):
    gltf, binary = glb_loader.read_glb(_tiny_glb(tmp_path))
    points = glb_loader.read_accessor(gltf, binary, 0)
    assert points.shape == (3, 3)
    assert points[2].tolist() == [0, 2, 0]


def test_read_glb_rejects_other_files(tmp_path):
    with pytest.raises(ValueError):
        glb_loader.read_glb(_tiny_glb(tmp_path, magic=b"nope"))


def test_load_glb_needs_a_skinned_mesh(tmp_path):
    # 只有一個三角形、沒有骨架的檔案（像不小心匯出了預設方塊），要清楚地拒絕
    with pytest.raises(ValueError, match="骨架"):
        glb_loader.load_glb(_tiny_glb(tmp_path))


def test_local_matrix_from_translation_rotation_scale():
    half = np.sqrt(0.5)
    node = {"translation": [1, 2, 3], "rotation": [0, half, 0, half], "scale": [2, 2, 2]}   # 繞 y 軸轉 90 度
    matrix = glb_loader._local_matrix(node)
    moved = matrix @ np.array([0, 0, 1, 1.0])            # 原本朝 +z 的點，轉 90 度後朝 +x，再放大 2 倍、平移
    assert np.allclose(moved[:3], [3, 2, 3])


def test_to_srgb():
    assert np.allclose(glb_cat.to_srgb([0, 255]), [0, 255])
    assert glb_cat.to_srgb([55])[0] > 55 * 2             # 暗的顏色會被拉亮很多
    # 模型裡毛的線性顏色，換算後就是規格指定的橘色 #D9772F
    assert np.allclose(glb_cat.to_srgb([176.2, 47.6, 6.9]), [217, 119, 47], atol=1.5)


# ---------------- 貓的模型 ----------------
@needs_model
def test_model_is_consistent():
    data = glb_cat.model()
    assert data.faces.max() < len(data.verts)
    assert len(data.colors) == len(data.faces)
    assert data.rig.weights.shape == (len(data.verts), len(data.rig.names))
    assert np.allclose(data.rig.weights.sum(axis=1), 1.0)           # 每個頂點的權重加起來是 1
    assert np.isclose(np.ptp(data.verts[:, 1]), glb_cat.HEIGHT)
    assert np.isclose(data.verts[:, 1].min(), 0.0)                  # 腳底在地面


@needs_model
def test_every_joint_has_a_readable_name():
    assert set(glb_cat.model().rig.names) == set(glb_cat.JOINT_NAMES.values())


@needs_model
def test_skeleton_has_four_legs_in_the_right_places():
    rig = glb_cat.model().rig

    def at(name):
        return rig.rest[rig.index(name)]

    # 貓面向 +z：頭在前、尾巴在後；牠的左邊在 +x
    assert at("head")[2] > at("pelvis")[2] > at("tail6")[2]
    assert abs(at("shoulders")[0] - at("pelvis")[0]) < 0.02            # 脊椎已經轉正
    for part in ("front", "hind"):
        top = "arm" if part == "front" else "hip"
        end = "paw" if part == "front" else "foot"
        assert at(f"{part}_left_{top}")[0] > 0 > at(f"{part}_right_{top}")[0]
        for side in ("left", "right"):
            assert at(f"{part}_{side}_{top}")[1] > at(f"{part}_{side}_{end}")[1]      # 腿由上往下
    assert at("front_left_arm")[2] > at("hind_left_hip")[2]            # 前腿在後腿前面
    # 每條腿都有頂點真的跟著它動
    main = np.array(rig.names)[rig.weights.argmax(axis=1)]
    for leg in ("front_left", "front_right", "hind_left", "hind_right"):
        assert np.char.startswith(main, leg).sum() > 300


@needs_model
def test_colors():
    data = glb_cat.model()
    fur = np.median(data.colors, axis=0)
    assert np.allclose(fur, (217, 119, 47), atol=2)                   # 橘色 #D9772F
    tail_end = data.rig.weights[:, data.rig.index("tail5")][data.faces].mean(axis=1) > 0.5
    assert data.colors[tail_end].mean() < fur.mean()                  # 尾巴後段是深色


@needs_model
def test_eyes_are_found_on_the_head():
    data = glb_cat.model()
    assert 2 <= data.eyes.sum() <= 12
    head_height = data.rig.rest[data.rig.index("head")][1]
    assert data.verts[data.faces[data.eyes]][:, :, 1].mean() > head_height


@needs_model
def test_closed_eyes_are_lighter():
    data = glb_cat.model()
    opened, closed = glb_cat.pose(eyes="open"), glb_cat.pose(eyes="closed")
    assert closed.colors[data.eyes].mean() > opened.colors[data.eyes].mean()
    assert np.array_equal(closed.colors[~data.eyes], opened.colors[~data.eyes])


@needs_model
def test_rest_pose_equals_the_model():
    assert np.allclose(glb_cat.pose(settle=False).verts, glb_cat.model().verts, atol=1e-6)


@needs_model
def test_settle_puts_front_and_hind_feet_on_the_ground():
    data = glb_cat.model()
    assert abs(glb_cat._settle({})) < 2                    # 站姿本來就是平的，幾乎不用調
    for mesh in (glb_cat.sitting(), glb_cat.sleeping(), glb_cat.standing(front_reach=50)):
        # 前腳、後腳的最低點一樣高，而且貼近地面（趴著時肚子會比腳低一點點）
        assert abs(mesh.verts[data.front, 1].min() - mesh.verts[data.hind, 1].min()) < 0.03
        assert mesh.verts[data.front, 1].min() < 0.1
        assert np.isclose(mesh.verts[:, 1].min(), 0.0)


@needs_model
def test_tail_rests_on_the_ground_when_sitting():
    data = glb_cat.model()
    for mesh in (glb_cat.sitting(), glb_cat.sleeping()):
        ground = mesh.verts[~data.tail, 1].min()                      # 身體其他部分的最低點
        assert abs(mesh.verts[data.tail, 1].min() - ground) < 0.06     # 尾巴不會插進地面，也不會懸空
        middle = data.rig.weights[:, data.rig.index("tail4")] > 0.5
        assert mesh.verts[middle, 1].mean() - ground < 0.2             # 尾巴中段貼著地面，沒有整條翹起來


@needs_model
def test_three_base_poses_have_different_heights():
    sit, stand, sleep = glb_cat.sitting(), glb_cat.standing(), glb_cat.sleeping()

    def head_height(mesh):
        data = glb_cat.model()
        return mesh.verts[data.rig.weights[:, data.rig.index("head")] > 0.9, 1].mean()

    def pelvis_height(mesh):
        data = glb_cat.model()
        return mesh.verts[data.rig.weights[:, data.rig.index("rump")] > 0.5, 1].mean()

    assert min(head_height(sit), head_height(stand)) > head_height(sleep) + 0.3     # 趴著時頭最低
    assert pelvis_height(sit) < pelvis_height(stand) * 0.7                # 坐下時屁股放低


@needs_model
def test_head_turn_moves_only_the_front_of_the_body():
    data = glb_cat.model()
    turns = {}
    glb_cat._head(turns, yaw=30)
    turned = glb_cat.pose(turns, settle=False)
    moved = np.linalg.norm(turned.verts - data.verts, axis=1) > 1e-6
    assert moved.any()
    assert data.verts[moved, 2].min() > 0                 # 會動的頂點都在身體前半（頭和脖子）


@needs_model
def test_leg_swing_moves_that_paw_forward():
    data = glb_cat.model()
    paw = data.rig.weights[:, data.rig.index("front_left_paw")] > 0.9
    other = data.rig.weights[:, data.rig.index("front_right_paw")] > 0.9
    still, swung = glb_cat.standing(), glb_cat.standing(legs=(25, 0, 0, 0))
    assert swung.verts[paw, 2].mean() > still.verts[paw, 2].mean() + 0.2
    assert np.allclose(swung.verts[other][:, [0, 2]], still.verts[other][:, [0, 2]], atol=1e-6)   # 另一隻腳沒有前後移動


@needs_model
def test_begging_raises_the_right_paw():
    data = glb_cat.model()
    paw = data.rig.weights[:, data.rig.index("front_right_paw")] > 0.9
    for angles in glb_cat.BEG_PAWS:
        raised = glb_cat.sitting(paw=angles)
        # 前腳要真的舉高（舉到身體一半以上的高度），不是往前伸、貼著地面
        assert raised.verts[paw, 1].mean() > 0.5 * raised.verts[:, 1].max()


@needs_model
def test_sleeping_hind_feet_stay_under_the_body():
    # 趴睡時後腳要收在身體下面，不能伸出屁股後面（看起來像往後蹬）
    data = glb_cat.model()
    names = data.rig.names
    limbs = [i for i, name in enumerate(names) if name.startswith(("hind_", "front_", "tail"))]
    body = data.rig.weights[:, limbs].sum(axis=1) < 0.2
    sleep = glb_cat.sleeping()
    for side in ("left", "right"):
        foot = data.rig.weights[:, names.index(f"hind_{side}_foot")] > 0.5
        assert sleep.verts[foot, 2].mean() > sleep.verts[body, 2].min() + 0.2
        assert sleep.verts[foot, 1].min() < 0.15                # 腳掌差不多貼地（模型左右不完全對稱）


@needs_model
def test_breathing_changes_height():
    assert glb_cat.sleeping(1.0).verts[:, 1].max() > glb_cat.sleeping(0.0).verts[:, 1].max()


@needs_model
def test_blend_is_between_two_poses():
    start, end = glb_cat.standing(), glb_cat.sitting()
    assert np.allclose(glb_cat.blend(start, end, 0.0).verts, start.verts)
    assert np.allclose(glb_cat.blend(start, end, 1.0).verts, end.verts)
    assert np.allclose(glb_cat.blend(start, end, 0.5).verts, (start.verts + end.verts) / 2)


@needs_model
def test_frames_cover_every_state_action_and_transition():
    frames = glb_cat.build_frames()
    for name in list(state_machine.ALL_STATES) + list(validator.ALLOWED_ACTIONS) + ["walk_left"]:
        assert frames[name], f"{name} 沒有影格"
    poses = set(glb_cat.POSE_OF.values()) - {"eat"}
    pairs = [(old, new) for old in poses for new in poses - {old}] + [("sit", "eat"), ("eat", "sit")]
    for old, new in pairs:
        assert len(frames[f"{old}>{new}"]) == glb_cat.TRANSITION_STEPS
    # 所有影格的貓都用同一組面（有飯碗、愛心、Zzz 的影格後面多接了它們）；而且都放得進畫面
    data = glb_cat.model()
    for name, items in frames.items():
        for mesh, view in items:
            cat_faces = mesh.faces[:len(data.faces)]
            assert np.array_equal(cat_faces, data.faces)
            extra = glb_cat.bowl_spot(name) is not None or name in ("purr", "sleep")   # 飯碗、愛心、Zzz
            assert len(mesh.faces) > len(data.faces) if extra else len(mesh.faces) == len(data.faces)
            assert mesh.verts[:, 1].min() > -0.01, name                 # 沒有陷進地面
            # 轉到這個影格的角度、畫到畫面上之後，上下左右都不能超出圖片
            # （圖片中心是 VIEW_CENTER = (0.12, 1.66)，半邊寬 80 像素 ÷ 38 ≈ 2.1 個單位）
            on_screen = mesh.verts @ (mesh3d.rotate_x(effects3d.TILT) @ mesh3d.rotate_y(view)).T
            assert np.abs(on_screen[:, 0] - 0.12).max() < 2.05, name
            assert np.abs(on_screen[:, 1] - 1.66).max() < 2.05, name


@needs_model
def test_bowl_sits_in_front_of_the_cat_without_touching_it():
    cat = glb_cat.sitting()
    bowl = glb_cat.bowl()
    assert abs(bowl.verts[:, 1].min()) < 1e-9                        # 碗底貼著地面
    assert bowl.verts[:, 2].min() > cat.verts[glb_cat.model().front, 2].max()   # 在前腳的前面
    center = bowl.verts.mean(axis=0)
    assert np.allclose(center[[0, 2]], glb_cat.BOWL_SPOT, atol=1e-6)


@needs_model
def test_normals_point_outward():
    # 站姿的背在上面、肚子在下面：朝上的面應該大多在身體的上半部
    mesh = glb_cat.standing()
    normals = mesh3d.face_normals(mesh.verts, mesh.faces, mesh.inner)
    centers = mesh.verts[mesh.faces].mean(axis=1)
    body = np.abs(centers[:, 2]) < 0.6                     # 只看軀幹中段
    up = body & (normals[:, 1] > 0.8)
    down = body & (normals[:, 1] < -0.8)
    assert centers[up, 1].mean() > centers[down, 1].mean() + 0.3


def test_smooth_adds_in_between_frames_that_loop_back():
    # 用兩個點當作兩個「姿勢」：中間要補上平均分布的位置，最後一段要接回第一格
    def dot(x):
        return Mesh(np.array([[x, 0.0, 0.0], [x, 1.0, 0.0], [x, 0.0, 1.0]]), np.array([[0, 1, 2]]),
                    [(0, 0, 0)], np.zeros((1, 3)))
    frames = glb_cat.smooth([(dot(0.0), 0.0), (dot(3.0), 30.0)], steps=2)
    assert [round(mesh.verts[0, 0], 6) for mesh, _ in frames] == [0, 1, 2, 3, 2, 1]
    assert [round(view, 6) for _, view in frames] == [0, 10, 20, 30, 20, 10]


def test_ease_starts_and_ends_slowly():
    assert glb_cat.ease(0) == 0 and glb_cat.ease(1) == 1 and abs(glb_cat.ease(0.5) - 0.5) < 1e-9
    assert glb_cat.ease(0.1) < 0.1 and glb_cat.ease(0.9) > 0.9


def head_mask(data):
    return data.rig.weights[:, data.rig.index("head")] > 0.3


@needs_model
def test_eating_only_lowers_the_head_over_a_bowl_of_food():
    data = glb_cat.model()
    sit, eat = glb_cat.sitting(), glb_cat.eating()
    # 身體不動：跟頭、脖子完全無關的頂點，位置跟坐著時一樣
    neck_head = data.rig.weights[:, [data.rig.index("neck"), data.rig.index("head")]].sum(axis=1)
    assert np.allclose(eat.verts[neck_head == 0], sit.verts[neck_head == 0], atol=1e-6)
    # 頭比坐著時低
    head = head_mask(data)
    assert eat.verts[head, 1].min() < sit.verts[head, 1].min() - 0.05
    # 碗在前腳前面、不壓到腳，下巴在碗口的範圍裡（往下看就是碗裡）
    spot = glb_cat.eat_spot()
    full, empty = glb_cat.bowl(food=True, spot=spot), glb_cat.bowl(spot=spot)
    assert full.verts[:, 2].min() > eat.verts[data.front, 2].max()
    chin = eat.verts[head][eat.verts[head, 1].argmin()]
    assert np.hypot(chin[0] - spot[0], chin[2] - spot[1]) < 0.42
    assert full.verts[:, 1].max() > empty.verts[:, 1].max()      # 飼料堆得比碗口高，看得到


@needs_model
def test_chewing_moves_the_head():
    data = glb_cat.model()
    head = data.rig.weights[:, data.rig.index("head")] > 0.3
    low, high = (glb_cat.eating(chew) for chew in glb_cat.EAT_CHEW)
    assert abs(high.verts[head, 1].mean() - low.verts[head, 1].mean()) > 0.02

