"""呼叫大型語言模型（第 7 週，用 AISuite 的統一介面）。

AISuite 讓不同 AI 服務用同一種寫法呼叫，模型名稱寫成「服務:模型」，
例如 gemini:gemini-2.5-flash、groq:llama-3.3-70b-versatile、ollama:llama3.2。
這裡多做兩件事：
1. 逾時：超過 LLM_TIMEOUT_SECONDS 秒沒回應就放棄
   每次請求都開一條新的背景執行緒去送。逾時後那條執行緒可能還卡在網路上，
   但它不佔任何共用的位子，下一個模型可以馬上開始；它是 daemon 執行緒，也不會擋住程式結束。
2. 備援：第一個模型失敗（斷線、額度用完、沒金鑰）就自動換下一個
"""
import threading
from typing import Callable, Optional

from . import config


class LLMUnavailable(Exception):
    """所有模型都呼叫失敗。"""


class LLMClient:
    def __init__(self, models: Optional[list] = None,
                 timeout: float = config.LLM_TIMEOUT_SECONDS,
                 create_fn: Optional[Callable] = None):
        """create_fn 是真正送出請求的函式；測試時可以換成假的，不必連網。"""
        self.models = list(models if models is not None else config.MODELS)
        self.timeout = timeout
        self._create_fn = create_fn
        self.last_model = ""      # 最後一次成功使用的模型
        self.last_error = ""      # 最後一次失敗的原因（給開發時除錯用）

    def _create(self, **kwargs):
        if self._create_fn is None:
            import aisuite  # 用到時才載入，沒安裝也不影響其他功能
            # Gemini 的 v1 版 API 不接受系統提示詞，會回 400 錯誤，所以指定用 v1beta
            client = aisuite.Client(
                {"gemini": {"http_options": {"api_version": "v1beta"}}})
            self._create_fn = client.chat.completions.create
        return self._create_fn(**kwargs)

    def _create_with_timeout(self, **kwargs):
        """在新的背景執行緒送出請求，最多等 timeout 秒；等不到就丟出 TimeoutError。"""
        box = {}                                  # 背景執行緒把結果或錯誤放在這裡

        def run():
            try:
                box["response"] = self._create(**kwargs)
            except Exception as error:
                box["error"] = error

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        worker.join(self.timeout)                 # 最多等 timeout 秒
        if worker.is_alive():
            raise TimeoutError
        if "error" in box:
            raise box["error"]
        return box["response"]

    def chat(self, messages: list, tools: Optional[list] = None):
        """送出對話，回傳 AI 的訊息物件（有 content，可能有 tool_calls）。"""
        errors = []               # 每個模型失敗的原因都記下來，方便找問題
        for model in self.models:
            kwargs = {"model": model, "messages": messages, "temperature": 0.7}
            if tools:
                kwargs["tools"] = tools
            try:
                response = self._create_with_timeout(**kwargs)
                message = response.choices[0].message
            except TimeoutError:
                errors.append(f"{model} 逾時")
                continue
            except Exception as error:  # 各家服務的錯誤型別都不同，所以全部接住
                errors.append(f"{model} 失敗：{type(error).__name__}")
                continue
            self.last_model = model
            return message
        self.last_error = "；".join(errors) or "沒有設定任何模型"
        raise LLMUnavailable(self.last_error)
