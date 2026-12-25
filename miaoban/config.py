"""集中放設定值：檔案路徑、數值規則、AI 相關限制。

把數字集中在這裡，之後想調整（例如貓餓得快一點）只要改這個檔案。
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# 專案根目錄（這個檔案的上一層的上一層）
BASE_DIR = Path(__file__).resolve().parent.parent

# 讀取 .env 裡的金鑰；金鑰不寫在程式碼裡
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"          # 存檔、向量資料庫、AI 紀錄（不上傳 GitHub）
SAVE_FILE = DATA_DIR / "save.json"
AI_LOG_FILE = DATA_DIR / "ai_log.jsonl"
CHROMA_DIR = DATA_DIR / "chroma"
IMAGE_DIR = DATA_DIR / "images"       # 文生圖畫出來的插圖
NOTES_DIR = BASE_DIR / "notes"        # 使用者把讀書筆記放在這裡

# ---- 需求數值規則（每小時變化量）----
FULLNESS_DECAY_PER_HOUR = 8.0
MOOD_DECAY_PER_HOUR = 4.0
ENERGY_DECAY_PER_HOUR = 6.0
ENERGY_RECOVER_PER_HOUR = 30.0        # 睡覺時精力恢復的速度
FEED_FULLNESS = 25.0
FEED_MOOD = 5.0
PET_MOOD = 10.0
MAX_OFFLINE_HOURS = 24.0              # 關閉超過一天，也只算一天的變化

# ---- 狀態機門檻 ----
SLEEP_BELOW_ENERGY = 20.0             # 精力低於這個值一定去睡
WAKE_ABOVE_ENERGY = 60.0              # 睡到精力高於這個值才醒
HUNGRY_BELOW_FULLNESS = 30.0
BEG_BELOW_MOOD = 30.0

# ---- 滑鼠互動 ----
RUB_STROKE_PIXELS = 25                # 游標往同一邊移動超過這麼多才算摸一下
RUB_STROKES = 4                       # 短時間內來回幾下算摸了一次
RUB_WINDOW_SECONDS = 1.5
RUB_COOLDOWN_SECONDS = 6.0            # 摸完多久後才能再摸出反應
LOOK_FULL_PIXELS = 600                # 游標離貓這麼遠（水平）時，頭轉到最旁邊

# ---- 番茄鐘 ----
DEFAULT_FOCUS_MINUTES = 25
DEFAULT_BREAK_MINUTES = 5
MIN_FOCUS_MINUTES = 5
MAX_FOCUS_MINUTES = 60

# ---- AI ----
DEFAULT_MODELS = "gemini:gemini-2.5-flash,groq:openai/gpt-oss-120b,ollama:llama3.2"
MODELS = [m.strip() for m in os.getenv("MIAOBAN_MODELS", DEFAULT_MODELS).split(",") if m.strip()]
LLM_TIMEOUT_SECONDS = 10
MAX_TOOL_ROUNDS = 3                   # 一次對話最多呼叫幾輪工具
MAX_REPLY_CHARS = 60                  # 一般聊天：對話泡泡放得下
MAX_NOTE_REPLY_CHARS = 150            # 筆記問答：可以長一點
HISTORY_TURNS = 4                     # 保留最近幾輪對話

# ---- RAG ----
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CHUNK_SIZE = 150                      # 每段筆記最多幾個字（用 scripts/eval_retrieval.py 比較後選定）
CHUNK_OVERLAP = 30
TOP_K = 3                             # 每次找最相近的幾段
MIN_RELEVANCE = 0.30                  # 相似度低於這個值就當作「筆記裡找不到」

# ---- 文生圖（選用，要另外安裝 requirements-image.txt）----
IMAGE_MODEL = "stable-diffusion-v1-5/stable-diffusion-v1-5"
IMAGE_SIZE = 512                      # 這個模型是用 512×512 的圖訓練的
IMAGE_STEPS = 25                      # 去雜訊的步數：越多越細緻，也越慢
IMAGE_GUIDANCE = 7.5                  # 多聽提示詞的話：太低會亂畫，太高顏色會太濃
IMAGE_MIN_STDDEV = 8.0                # 亮度標準差低於這個值，當作畫壞了（幾乎單一顏色）
