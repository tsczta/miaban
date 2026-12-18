"""音效的測試：合成出來的聲音範圍正確、存成 WAV 讀得回來、靜音時不播放。"""
import wave

import numpy as np
import pytest

from miaoban.ui import sounds


@pytest.mark.parametrize("name", sorted(sounds.SOUNDS))
def test_every_sound_is_a_clean_short_clip(name):
    samples = sounds.SOUNDS[name]()
    assert 0.05 < len(samples) / sounds.RATE < 2.5          # 短短的，不會吵太久
    assert np.abs(samples).max() <= 1.0                       # 不會爆音
    assert np.abs(samples).max() > 0.3                        # 不是一片安靜
    # 開頭和結尾都是淡入淡出，不會「啪」一聲（咬飼料本來就是突然的「喀」，開頭不算）
    edge = int(0.002 * sounds.RATE)
    if name != "crunch":
        assert np.abs(samples[:edge]).max() < 0.3
    assert np.abs(samples[-edge:]).max() < 0.05


def test_meow_pitch_goes_up_then_down():
    samples = sounds.meow()
    # 每一小段用「通過零點的次數」粗估音高；中間要比開頭和結尾高
    parts = np.array_split(samples, 6)
    crossings = [np.count_nonzero(np.diff(np.sign(part)) != 0) for part in parts]
    assert max(crossings[1:4]) > crossings[0] and max(crossings[1:4]) > crossings[-1]


def test_wav_round_trip(tmp_path):
    samples = sounds.ding()
    path = tmp_path / "ding.wav"
    sounds.write_wav(path, samples)
    with wave.open(str(path), "rb") as file:
        assert file.getnchannels() == 1
        assert file.getframerate() == sounds.RATE
        assert file.getnframes() == len(samples)
        data = np.frombuffer(file.readframes(file.getnframes()), dtype="<i2") / 32767
    assert np.allclose(data, samples, atol=1e-4)


class FakeEffect:
    """假的 QSoundEffect：只記錄被叫了幾次。"""
    def __init__(self):
        self.played = 0
        self.volume = None

    def setSource(self, url):
        self.source = url

    def setVolume(self, volume):
        self.volume = volume

    def play(self):
        self.played += 1


def test_player_plays_only_when_enabled(tmp_path):
    player = sounds.SoundPlayer(tmp_path, enabled=True, effect_class=FakeEffect)
    assert set(player.effects) == set(sounds.SOUNDS)
    assert all((tmp_path / f"{name}.wav").exists() for name in sounds.SOUNDS)
    player.play("meow")
    player.play("沒有這個音效")                               # 名字打錯也不會當掉
    assert player.effects["meow"].played == 1
    player.enabled = False                                     # 靜音
    player.play("meow")
    assert player.effects["meow"].played == 1
