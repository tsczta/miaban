"""文生圖：用 Diffusers 在自己的電腦上畫一張「本週插圖」（第 12 週）。

延續整個專案的原則：
- Python 決定畫什麼：提示詞由貓的狀態和這週的讀書時間，從固定的清單組出來，
  使用者和語言模型都不能直接改提示詞。
- 擴散模型只負責畫。
- Python 檢查畫出來的圖（尺寸對不對、是不是一片黑），不合格就換一個種子重畫一次，
  還是不行就回傳 None，由介面改說內建台詞。

模型在本機執行，不需要金鑰，也不會把任何資料傳到網路上。
第一次使用會從 Hugging Face 下載模型（約 2.5 GB）。
"""
import random
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from . import config

# 每一張圖都會加上的畫風描述，讓不同次畫出來的風格接近
STYLE = "cute children's book illustration, soft pastel colors, simple background, cozy"
NEGATIVE = ("photo, realistic, human, person, text, watermark, signature, "
            "extra legs, extra tails, deformed, blurry, scary")

# 貓的狀態 → 畫面主題（狀態名稱和 state_machine.py 一致）
SCENES = {
    "idle": "an orange tabby cat sitting next to a pile of books on a desk",
    "walk": "an orange tabby cat walking across a desk with books and pencils",
    "sleep": "an orange tabby cat sleeping curled up on an open book",
    "beg": "an orange tabby cat looking up with big eyes, asking to be petted",
    "hungry": "an orange tabby cat sitting beside an empty food bowl",
}

# 這週專注幾分鐘以上 → 氣氛與標題。由上往下找第一個符合的。
LEVELS = [
    (300, "a small trophy and sparkles, proud and joyful mood", "這週超級認真喵！"),
    (120, "a warm desk lamp, a cup of tea, calm and happy mood", "這週有在努力喵。"),
    (1, "a small desk lamp, quiet evening mood", "這週開始讀書了喵。"),
    (0, "a window with a night sky, lazy relaxed mood", "這週還沒開始讀書喵。"),
]


def build_prompt(state: str, week_minutes: int) -> dict:
    """依貓的狀態和這週專注分鐘數組出提示詞。回傳 prompt、negative、title。"""
    scene = SCENES.get(state, SCENES["idle"])      # 不認得的狀態就用待機的畫面
    for minimum, mood, title in LEVELS:
        if week_minutes >= minimum:
            break
    return {"prompt": f"{scene}, {mood}, {STYLE}", "negative": NEGATIVE, "title": title}


def check_image(image, size: int) -> str:
    """檢查畫出來的圖。合格回傳空字串，不合格回傳原因。"""
    from PIL import ImageStat   # Pillow：處理圖片的套件

    if image is None or not hasattr(image, "size"):
        return "沒有產生圖片"
    if image.size != (size, size):
        return f"尺寸不對：{image.size}"
    # 把圖轉成灰階後算亮度的標準差：整張同一個顏色（例如全黑）時會接近 0。
    # 模型的安全檢查擋下圖片，或半精度運算出錯時，就會得到這種圖。
    spread = ImageStat.Stat(image.convert("L")).stddev[0]
    if spread < config.IMAGE_MIN_STDDEV:
        return "圖片幾乎是單一顏色"
    return ""


def is_installed() -> bool:
    """有沒有安裝文生圖需要的套件（選用功能，沒裝也能執行其他功能）。"""
    try:
        import diffusers  # noqa: F401
        import torch      # noqa: F401
    except ImportError:
        return False
    return True


class ImageGenerator:
    def __init__(self, output_dir: Path = config.IMAGE_DIR,
                 pipe_fn: Optional[Callable] = None,
                 rng: Optional[random.Random] = None):
        """pipe_fn(prompt, negative, seed) 回傳一張圖；測試時換成假的，不必載入模型。"""
        self.output_dir = Path(output_dir)
        self._pipe_fn = pipe_fn
        self._pipeline = None
        self.rng = rng or random.Random()
        self._lock = threading.Lock()     # 一次只畫一張，避免顯示卡記憶體不夠
        self.last_error = ""

    def _load_pipeline(self):
        """載入 Stable Diffusion。很慢（要讀幾 GB 的模型），所以只做一次。"""
        import torch
        from diffusers import StableDiffusionPipeline

        if torch.cuda.is_available():
            # 有 NVIDIA 顯示卡：用半精度（float16），省記憶體也比較快
            pipeline = StableDiffusionPipeline.from_pretrained(
                config.IMAGE_MODEL, torch_dtype=torch.float16, variant="fp16")
            pipeline = pipeline.to("cuda")
        else:
            pipeline = StableDiffusionPipeline.from_pretrained(config.IMAGE_MODEL)
        pipeline.set_progress_bar_config(disable=True)
        return pipeline

    def _draw(self, prompt: str, negative: str, seed: int):
        if self._pipe_fn is not None:
            return self._pipe_fn(prompt, negative, seed)
        import torch

        if self._pipeline is None:
            self._pipeline = self._load_pipeline()
        # 固定種子：同一個提示詞加同一個種子會畫出同一張圖，方便重現
        generator = torch.Generator(device="cpu").manual_seed(seed)
        result = self._pipeline(
            prompt, negative_prompt=negative, generator=generator,
            num_inference_steps=config.IMAGE_STEPS, guidance_scale=config.IMAGE_GUIDANCE,
            height=config.IMAGE_SIZE, width=config.IMAGE_SIZE)
        return result.images[0]

    def make_illustration(self, state: str, week_minutes: int) -> Optional[dict]:
        """畫一張本週插圖並存檔。成功回傳 path、title、prompt、seed；失敗回傳 None。"""
        plan = build_prompt(state, week_minutes)
        with self._lock:
            for _attempt in range(2):                 # 最多畫兩次
                seed = self.rng.randrange(2 ** 31)
                try:
                    image = self._draw(plan["prompt"], plan["negative"], seed)
                except Exception as error:            # 沒裝套件、記憶體不足、下載失敗…
                    self.last_error = f"{type(error).__name__}: {error}"[:200]
                    return None
                self.last_error = check_image(image, config.IMAGE_SIZE)
                if not self.last_error:
                    self.output_dir.mkdir(parents=True, exist_ok=True)
                    name = datetime.now().strftime("cat_%Y%m%d_%H%M%S.png")
                    path = self.output_dir / name
                    image.save(path)
                    return {"path": str(path), "title": plan["title"],
                            "prompt": plan["prompt"], "seed": seed}
        return None
