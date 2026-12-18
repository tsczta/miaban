"""音效：用 numpy 自己合成，不使用外部音檔。

每個音效都是一串 -1 到 1 之間的數字（每秒 RATE 個），寫成 WAV 檔後交給 Qt 的 QSoundEffect 播放。
- meow    喵：音高先上升再下降，共鳴的位置從「咿」移到「啊」再到「嗚」
- purr    呼嚕：每秒約 25 下的低沉脈衝，跟著吸氣、吐氣變大變小
- crunch  喀滋喀滋：一下一下的短促雜音，像咬飼料
- ding    番茄鐘開始：一聲清脆的鈴
- chime   番茄鐘結束：三個音往上走（Do、Mi、Sol）
- correct 答對：比較快、比較高的三個音
- wrong   答錯：兩個往下走的低音，輕輕的
- pop     收到回覆：短短的「啵」
"""
import wave
from pathlib import Path

import numpy as np

RATE = 22050                    # 每秒幾個取樣點
VOLUME = 0.5                    # 播放音量（0 到 1）


def _time(seconds: float) -> np.ndarray:
    """0 到 seconds 秒，每個取樣點的時間。"""
    return np.arange(int(seconds * RATE)) / RATE


def _envelope(n: int, attack: float, release: float) -> np.ndarray:
    """音量的起伏：開頭 attack 秒淡入、最後 release 秒淡出，避免「啪」的一聲。"""
    env = np.ones(n)
    a, r = max(int(attack * RATE), 1), max(int(release * RATE), 1)
    env[:a] = np.linspace(0, 1, a)
    env[-r:] *= np.linspace(1, 0, r)
    return env


def _normalize(samples: np.ndarray, peak: float = 0.9) -> np.ndarray:
    """把最大的值調成 peak，每個音效的音量才差不多。"""
    top = np.abs(samples).max()
    return samples / top * peak if top > 0 else samples


def _lowpass(samples: np.ndarray, width: int) -> np.ndarray:
    """把相鄰 width 個取樣點平均，濾掉高頻，聲音比較悶、比較柔。"""
    return np.convolve(samples, np.ones(width) / width, mode="same")


def _bell(freq: float, seconds: float, decay: float) -> np.ndarray:
    """鈴聲：正弦波加上一點高八度的泛音，音量以指數衰減。"""
    t = _time(seconds)
    tone = np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(2 * np.pi * 2 * freq * t)
    return tone * np.exp(-t / decay) * _envelope(len(t), 0.005, 0.02)


def _notes(freqs, gap: float, seconds: float, decay: float) -> np.ndarray:
    """幾個鈴聲一個接一個（每隔 gap 秒），疊在一起。"""
    note_length = len(_time(seconds))
    starts = [int(number * gap * RATE) for number in range(len(freqs))]
    total = np.zeros(starts[-1] + note_length)            # 用整數算長度，才不會差一個點
    for start, freq in zip(starts, freqs):
        note = _bell(freq, seconds, decay)
        total[start:start + len(note)] += note
    return _normalize(total, 0.8)


# ---------------- 各個音效 ----------------
def meow(seconds: float = 0.6) -> np.ndarray:
    """喵：把很多個泛音疊起來，靠近「共鳴頻率」的泛音比較大聲。"""
    t = _time(seconds)
    x = t / seconds                                       # 0 到 1，聲音進行到哪裡
    f0 = 520 + 330 * np.sin(np.pi * x ** 0.8) - 120 * x  # 音高：先往上、再往下
    f0 *= 1 + 0.012 * np.sin(2 * np.pi * 6 * t)          # 一點點顫音，比較像活的
    formant = 1500 + 700 * np.sin(np.pi * x) - 700 * x    # 共鳴：咿 → 啊 → 嗚
    phase = 2 * np.pi * np.cumsum(f0) / RATE
    voice = np.zeros_like(t)
    for k in range(1, 14):
        loud = np.exp(-((k * f0 - formant) / 650) ** 2) + 0.25 / k
        voice += loud * np.sin(k * phase)
    breath = _lowpass(np.random.default_rng(1).standard_normal(len(t)), 4) * 0.08
    return _normalize((voice + breath) * _envelope(len(t), 0.06, 0.18))


def purr(seconds: float = 1.4) -> np.ndarray:
    """呼嚕：低沉的嗡嗡聲，每秒約 25 下脈衝；前半吸氣、後半吐氣，兩段之間小小停一下。"""
    t = _time(seconds)
    rng = np.random.default_rng(2)
    rumble = _lowpass(rng.standard_normal(len(t)), 40) * 6 + 0.6 * np.sin(2 * np.pi * 110 * t)
    pulse = (0.5 + 0.5 * np.sin(2 * np.pi * 25 * t)) ** 3
    breath = np.abs(np.sin(np.pi * t / (seconds / 2))) ** 0.6   # 兩次呼吸
    return _normalize(rumble * pulse * breath * _envelope(len(t), 0.05, 0.1), 0.7)


def crunch(bites: int = 6, gap: float = 0.26) -> np.ndarray:
    """喀滋喀滋：每一口是幾個很短的雜音，越後面越小聲。"""
    rng = np.random.default_rng(3)
    total = np.zeros(int((bites * gap + 0.1) * RATE))
    for bite in range(bites):
        for crack in range(3):                            # 一口裡面有幾下碎裂聲
            start = int((bite * gap + crack * 0.022 + rng.uniform(0, 0.01)) * RATE)
            n = int(0.03 * RATE)
            noise = np.diff(rng.standard_normal(n + 1))    # 相減：留下高頻，聽起來比較脆
            burst = noise * np.exp(-np.arange(n) / (0.006 * RATE)) * (1 - 0.3 * crack)
            total[start:start + n] += burst * (1 - 0.08 * bite)
    return _normalize(total, 0.6)


def ding() -> np.ndarray:
    return _normalize(_bell(1319, 0.9, 0.3), 0.7)       # Mi


def chime() -> np.ndarray:
    return _notes([1047, 1319, 1568], gap=0.16, seconds=0.9, decay=0.3)   # Do、Mi、Sol


def correct() -> np.ndarray:
    return _notes([1319, 1568, 2093], gap=0.09, seconds=0.5, decay=0.15)  # Mi、Sol、高音 Do


def wrong() -> np.ndarray:
    t1, t2 = _bell(392, 0.35, 0.12), _bell(330, 0.45, 0.15)              # Sol、Mi（低音）
    later = int(0.18 * RATE)
    total = np.zeros(later + len(t2))
    total[:len(t1)] += t1
    total[later:] += t2
    return _normalize(_lowpass(total, 6), 0.5)


def pop() -> np.ndarray:
    """啵：很短的正弦波，音高快速往上滑。"""
    t = _time(0.07)
    freq = 380 + 900 * t / 0.07
    tone = np.sin(2 * np.pi * np.cumsum(freq) / RATE)
    return _normalize(tone * _envelope(len(t), 0.004, 0.04), 0.6)


SOUNDS = {"meow": meow, "purr": purr, "crunch": crunch, "ding": ding,
          "chime": chime, "correct": correct, "wrong": wrong, "pop": pop}


def write_wav(path: Path, samples: np.ndarray) -> None:
    """存成 16 位元、單聲道的 WAV 檔（Python 內建的 wave 模組）。"""
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(data.tobytes())


def write_all(folder: Path) -> dict:
    """把所有音效寫成 WAV 檔，回傳 {名字: 檔案路徑}。合成全部只要零點幾秒，每次啟動重寫就好。"""
    folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, make in SOUNDS.items():
        paths[name] = folder / f"{name}.wav"
        write_wav(paths[name], make())
    return paths


class SoundPlayer:
    """播放音效。enabled 是 False（靜音）時什麼都不做。

    QSoundEffect 適合播放短的 WAV：先載入記憶體，播放時幾乎沒有延遲。
    沒有喇叭或音效卡壞掉時，Qt 只會印警告，不會讓程式當掉。
    """

    def __init__(self, folder: Path, enabled: bool = True, effect_class=None):
        if effect_class is None:
            from PySide6.QtMultimedia import QSoundEffect
            effect_class = QSoundEffect
        from PySide6.QtCore import QUrl
        self.enabled = enabled
        self.effects = {}
        for name, path in write_all(folder).items():
            effect = effect_class()
            effect.setSource(QUrl.fromLocalFile(str(path)))
            effect.setVolume(VOLUME)
            self.effects[name] = effect

    def play(self, name: str) -> None:
        if self.enabled and name in self.effects:
            self.effects[name].play()
