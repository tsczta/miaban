"""影格快取的測試：算過的影格要存起來，下次啟動直接讀檔、不再重算。"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")   # 不開視窗也能用 Qt 畫圖
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from miaoban.ui import glb_cat, mesh3d, sprites


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def tiny_frames():
    """用一個小碗代替貓，畫起來很快。名稱有 > 的是過渡影格。"""
    mesh = mesh3d.lathe([(0.0, 0.0), (0.5, 0.0), (0.5, 0.5), (0.0, 0.5)], [(200, 120, 60)] * 3, 6)
    return {"idle": [(mesh, 0.0)], "sit>sleep": [(mesh, 0.0), (mesh, 10.0)]}


def test_every_frame_is_read_from_cache_the_second_time(app, tmp_path, monkeypatch):
    monkeypatch.setattr(sprites, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(glb_cat, "build_frames", tiny_frames)
    first = sprites.build_images()
    assert [len(first[name]) for name in ("idle", "sit>sleep")] == [1, 2]

    # 第二次不能再算：所有影格（包含名稱有 > 的過渡影格）都要從快取讀出來，
    # 連 3D 姿勢都不用重算
    def no_work(*args):
        raise AssertionError("快取沒有用到，又重算了一次")
    monkeypatch.setattr(sprites, "_render", no_work)
    monkeypatch.setattr(glb_cat, "build_frames", no_work)
    second = sprites.build_images()
    assert {name: len(images) for name, images in second.items()} == {"idle": 1, "sit>sleep": 2}
    assert all(not image.isNull() for images in second.values() for image in images)


def test_missing_cached_frame_is_rendered_again(app, tmp_path, monkeypatch):
    monkeypatch.setattr(sprites, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(glb_cat, "build_frames", tiny_frames)
    sprites.build_images()
    folder = next(tmp_path.iterdir())
    (folder / "sit_to_sleep_1.png").unlink()          # 快取少了一張
    images = sprites.build_images()
    assert not images["sit>sleep"][1].isNull()
    assert (folder / "sit_to_sleep_1.png").exists()


@pytest.mark.skipif(not glb_cat.GLB_FILE.exists(), reason="沒有 assets/cat.glb")
def test_portrait_is_a_close_up_of_the_head(app):
    picture = sprites.portrait(48).toImage()
    assert picture.width() == 96                               # 畫成 2 倍
    middle = picture.width() // 2
    assert picture.pixelColor(middle, middle).alpha() == 255   # 正中間是貓的臉，不是透明的背景
