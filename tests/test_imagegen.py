"""文生圖的測試：用「假的畫家」回傳事先做好的圖，不必載入幾 GB 的模型。

測的是 Python 這一側的規則：提示詞怎麼組、圖怎麼檢查、畫壞了怎麼處理。
"""
import random

from PIL import Image

from miaoban import config, imagegen, state_machine

SIZE = config.IMAGE_SIZE


def good_image():
    """左半黑、右半白：亮度有變化，算合格。"""
    image = Image.new("RGB", (SIZE, SIZE), "black")
    image.paste("white", (SIZE // 2, 0, SIZE, SIZE))
    return image


def black_image():
    return Image.new("RGB", (SIZE, SIZE), "black")


class FakePainter:
    """照順序回傳劇本裡的圖；劇本裡放例外就會丟出例外。"""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def __call__(self, prompt, negative, seed):
        self.calls.append((prompt, negative, seed))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_generator(tmp_path, script):
    painter = FakePainter(script)
    generator = imagegen.ImageGenerator(output_dir=tmp_path / "images", pipe_fn=painter,
                                        rng=random.Random(1))
    return generator, painter


# ---- 提示詞由 Python 決定 ----
def test_every_state_has_a_scene():
    for state in state_machine.ALL_STATES:
        assert state in imagegen.SCENES


def test_prompt_follows_cat_state():
    assert "sleeping" in imagegen.build_prompt("sleep", 0)["prompt"]
    assert "empty food bowl" in imagegen.build_prompt("hungry", 0)["prompt"]


def test_unknown_state_uses_idle_scene():
    assert imagegen.SCENES["idle"] in imagegen.build_prompt("flying", 0)["prompt"]


def test_title_follows_study_minutes():
    assert imagegen.build_prompt("idle", 0)["title"] == "這週還沒開始讀書喵。"
    assert imagegen.build_prompt("idle", 1)["title"] == "這週開始讀書了喵。"
    assert imagegen.build_prompt("idle", 119)["title"] == "這週開始讀書了喵。"
    assert imagegen.build_prompt("idle", 120)["title"] == "這週有在努力喵。"
    assert imagegen.build_prompt("idle", 300)["title"] == "這週超級認真喵！"


def test_prompt_always_has_style_and_negative():
    plan = imagegen.build_prompt("walk", 50)
    assert imagegen.STYLE in plan["prompt"]
    assert "human" in plan["negative"]


# ---- 檢查畫出來的圖 ----
def test_check_accepts_normal_image():
    assert imagegen.check_image(good_image(), SIZE) == ""


def test_check_rejects_black_image():
    assert "單一顏色" in imagegen.check_image(black_image(), SIZE)


def test_check_rejects_wrong_size_and_none():
    assert "尺寸" in imagegen.check_image(Image.new("RGB", (64, 64), "white"), SIZE)
    assert imagegen.check_image(None, SIZE) == "沒有產生圖片"


# ---- 整個流程 ----
def test_good_image_is_saved(tmp_path):
    generator, painter = make_generator(tmp_path, [good_image()])
    result = generator.make_illustration("sleep", 200)
    assert result["title"] == "這週有在努力喵。"
    assert Image.open(result["path"]).size == (SIZE, SIZE)
    assert painter.calls[0][0] == result["prompt"]
    assert painter.calls[0][2] == result["seed"]


def test_bad_image_is_redrawn_once_with_new_seed(tmp_path):
    generator, painter = make_generator(tmp_path, [black_image(), good_image()])
    result = generator.make_illustration("idle", 0)
    assert result is not None
    assert len(painter.calls) == 2
    assert painter.calls[0][2] != painter.calls[1][2]      # 第二次換了種子


def test_two_bad_images_give_up_and_save_nothing(tmp_path):
    generator, painter = make_generator(tmp_path, [black_image(), black_image()])
    assert generator.make_illustration("idle", 0) is None
    assert len(painter.calls) == 2                          # 不會一直重畫
    assert not (tmp_path / "images").exists()
    assert "單一顏色" in generator.last_error


def test_error_while_drawing_returns_none(tmp_path):
    generator, _ = make_generator(tmp_path, [RuntimeError("CUDA out of memory")])
    assert generator.make_illustration("idle", 0) is None
    assert "RuntimeError" in generator.last_error
