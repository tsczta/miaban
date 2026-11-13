# 喵伴：生成式 AI 讀書陪伴貓咪桌寵

一隻住在電腦桌面上的貓。牠會陪你跑番茄鐘、提醒你休息，可以聊天，也能根據你的讀書筆記回答問題、出複習題。

**核心原則：Python 決定貓的狀態與規則，AI 只負責貓說什麼。** AI 斷線、額度用完或輸出不合格時，貓會改說內建台詞，程式照常運作。

## 功能

| 功能 | 說明 | 用到 AI？ |
| --- | --- | --- |
| 桌寵本體 | 透明無邊框視窗、永遠在最上層、可拖曳；貓是低多邊形 3D 模型，由程式自己算出每個動作的畫面 | 否 |
| 需求數值與狀態機 | 飽足、心情、精力隨時間變化，決定貓待機、走路、睡覺、討摸或喊餓 | 否 |
| 番茄鐘 | 專注 25 分鐘（可調 5–60）、休息 5 分鐘，到點貓走到畫面中央提醒 | 台詞用 AI |
| 存檔與記憶 | 數值、名字、讀書紀錄存在本機 JSON，重開後補算關閉期間的變化 | 否 |
| AI 對話 | 左鍵點貓聊天，AI 依貓的狀態回話並指定動作 | 是（AISuite） |
| 工具呼叫 | 對貓說「幫我讀 40 分鐘」「我這週讀多久」「桃園天氣如何」 | 是（AI Agent） |
| 筆記問答 | 把筆記放進 `notes/`，貓根據筆記回答並附出處 | 是（RAG） |
| 複習題 | 專注結束後或從右鍵選單，貓從筆記出一題單選題 | 是（RAG） |
| 讀書統計 | 右鍵選單可看最近 7 天的專注時間長條圖 | 否 |
| 本週插圖（選用） | 右鍵選單「畫一張本週插圖」，依貓的狀態和這週讀書時間畫一張圖 | 是（Diffusers，本機執行） |

## 安裝與執行

需要 Python 3.12。

```bash
python -m venv .venv
```

```bash
.venv\Scripts\activate
```

```bash
pip install -r requirements.txt
```

```bash
python main.py
```

> 專案放在 OneDrive 資料夾時，建議把虛擬環境建在 OneDrive 以外的位置（例如 `C:\Users\你的帳號\.venvs\miaoban`），避免同步幾千個套件檔案。

### 設定 AI 金鑰

1. 把 `.env.example` 複製一份，改名為 `.env`
2. 到 <https://aistudio.google.com/apikey> 申請 Gemini 免費金鑰，填在 `GEMINI_API_KEY=` 後面
   （也可以到 <https://console.groq.com/keys> 申請 Groq 金鑰當備援，填在 `GROQ_API_KEY=`）
3. 重新執行程式

沒有設定金鑰也能執行，貓會用內建台詞說話，只是不能聊天、問筆記和出題。`.env` 已列在 `.gitignore`，不會上傳到 GitHub。**不要把金鑰寫進程式碼或貼給任何人。**

模型清單由 `.env` 的 `MIAOBAN_MODELS` 決定，格式是「服務:模型」，用逗號分隔，前面的失敗會自動換下一個。預設順序是 Gemini → Groq → Ollama（本機）。模型名稱會隨時間更新，連不上時請先到官方文件確認目前可用的模型名稱。

### 文生圖（選用）

「畫一張本週插圖」要另外安裝 PyTorch 和 Diffusers，檔案很大（套件約 5 GB，模型約 2.5 GB），不裝也不影響其他功能。

有 NVIDIA 顯示卡時，先安裝支援顯示卡的 PyTorch：

```bash
pip install torch --index-url https://download.pytorch.org/whl/cu126
```

```bash
pip install -r requirements-image.txt
```

第一次畫圖會自動下載 Stable Diffusion v1.5 模型。模型在自己的電腦上執行，不需要金鑰，也不會上傳任何資料。沒有顯示卡也能畫，但一張要好幾分鐘。

### 操作方式

- **左鍵點貓**：開啟聊天視窗
- **按住拖曳**：移動貓
- **右鍵**：功能選單（番茄鐘、餵食、摸頭、複習題、重新讀取筆記、讀書統計、畫一張本週插圖、設定名字、結束）

### 使用自己的筆記

把 `.md`、`.txt`、`.pdf` 檔案放進 `notes/` 資料夾，再從右鍵選單選「重新讀取筆記」。`notes/` 裡現有的三份是範例，可以刪掉。第一次使用筆記功能時會自動下載嵌入模型（約 200 MB）。

## 程式架構

```
main.py                 程式進入點
miaoban/
  config.py             所有設定值（數值規則、門檻、AI 限制）
  needs.py              需求數值：飽足、心情、精力
  state_machine.py      狀態機：依數值決定貓的狀態
  pomodoro.py           番茄鐘
  stats.py              讀書紀錄與統計圖
  pet.py                把上面幾個組合成一隻貓
  storage.py            JSON 存檔與讀檔
  validator.py          檢查 AI 的輸出
  fallback_lines.py     內建台詞庫
  tools.py              AI 可以呼叫的工具與參數檢查
  weather.py            查天氣（中央氣象署開放資料）
  llm_client.py         用 AISuite 呼叫語言模型（逾時與備援）
  rag.py                筆記檢索（LangChain + Chroma）
  agent.py              AI 大腦：組提示詞、工具呼叫、驗證、備援
  imagegen.py           文生圖：組提示詞、呼叫 Diffusers、檢查圖片
  ui/
    mesh3d.py           3D 繪圖：旋轉、明暗、遮擋，把三角形算成一張圖（只用 numpy）
    cat3d.py            3D 貓：讀模型檔，組出每個動作的姿勢
    cat_model.npz       貓的模型檔（由 scripts/build_cat_model.py 產生）
    sprites.py          把 3D 畫面交給 Qt，加上影子、愛心等小圖案，並做快取
    pet_window.py       桌寵主視窗
    dialogs.py          聊天、複習題、統計、插圖視窗
tests/                  pytest 測試
scripts/
  eval_retrieval.py     計算筆記檢索的命中率與拒答率
  ai_pass_rate.py       統計 AI 回應的合格率
  preview_sprites.py    把貓咪所有影格排成一張圖
  build_cat_model.py    產生貓的模型檔（修改造型時才需要）
notes/                  讀書筆記（範例）
data/                   存檔、向量資料庫、AI 紀錄（不上傳）
```

## 3D 貓是怎麼畫出來的

貓沒有使用任何外部圖檔或 3D 引擎，分成兩個階段：

**1. 建模（事先做好，結果存成 `cat_model.npz`）**——`scripts/build_cat_model.py`

1. 用「距離函數」描述形狀：整隻貓由圓球、膠囊組成，用平滑聯集融在一起，所以腿和身體之間沒有接縫。
2. 把空間切成小格子，用 marching cubes（scikit-image）找出表面，得到幾萬個小三角形。
3. 用網格簡化（fast-simplification）合併成幾百個大三角形，就是低多邊形的樣子。

**2. 繪圖（每次啟動時執行）**——`miaoban/ui/mesh3d.py`，只用 numpy

1. 旋轉：頂點座標乘上旋轉矩陣。
2. 明暗：每個面的法向量和光線方向做內積，越正對光源越亮。
3. 遮擋：深度緩衝區（z-buffer），每個像素只留下最靠近的面。
4. 平滑：先畫成 2 倍大再縮小取平均，消除鋸齒。

頭、四條腿是獨立的零件，可以各自轉動，所以轉頭、走路、伸懶腰都是用同一組模型擺出來的。
算好的影格會快取在 `data/sprite_cache/`，第二次啟動直接讀檔。

修改造型的方法：調整 `scripts/build_cat_model.py` 裡的形狀數字，然後執行

```bash
pip install -r requirements-model.txt
```

```bash
python scripts/build_cat_model.py
```

```bash
python scripts/preview_sprites.py
```

## 課程技術對照（生成式 AI 課）

| 週次 | 課程主題 | 在哪個檔案 |
| --- | --- | --- |
| 7 | AISuite 對話機器人 | `llm_client.py`、`agent.py` 的系統提示詞與對話歷史 |
| 9 | RAG（LangChain） | `rag.py`：文件載入、切段、嵌入、Chroma 向量檢索 |
| 10 | AI Agent：工具使用 | `tools.py`、`agent.py` 的工具呼叫迴圈 |
| 10 | AI Agent：反思 | `agent.py`：輸出不合格時把錯誤原因回傳給 AI 修正一次 |
| 12 | 文字生圖 AI（Diffusers） | `imagegen.py`：用 Stable Diffusion 畫本週插圖 |
| 4 | 詞嵌入 | `rag.py` 用嵌入模型把筆記轉成向量 |
| 6 | LLM 倫理 | 找不到出處就不回答、聊天視窗的隱私提醒、本檔的 AI 使用聲明 |

## AI 輸出怎麼驗證

AI 回覆必須是這種 JSON：

```json
{"reply": "喵～再撐一下！", "action": "stretch", "emotion": "happy", "sources": []}
```

Python 的檢查（`validator.py`）：

1. 是合法 JSON，而且有 reply、action、emotion
2. reply 一般聊天不超過 60 字，筆記問答不超過 150 字
3. action 必須是有動畫的動作；emotion 必須在清單內
4. sources 的段落編號必須都在這次檢索結果內（防止編造出處）
5. 不合格 → 附上原因請 AI 修正一次 → 仍不合格、逾時（10 秒）或連不上 → 內建台詞

工具呼叫的檢查（`tools.py`）：工具必須在白名單內，參數型別與範圍都要正確（例如番茄鐘 5–60 分鐘）；一次對話最多 3 輪工具呼叫；工具不能修改貓的數值。

文生圖的檢查（`imagegen.py`）：提示詞由 Python 依貓的狀態和這週專注時間，從固定清單組出來，使用者和語言模型都不能改；畫出來的圖要是 512×512，而且不能幾乎是單一顏色（例如被安全檢查擋成全黑）；不合格就換種子重畫一次，仍不合格就改說內建台詞。

## 測試

```bash
python -m pytest
```

測試不需要網路和金鑰：AI 用「假的 AI」照劇本回話，番茄鐘用假時鐘，RAG 用假的嵌入模型，文生圖用假的畫家。3D 繪圖用簡單的正方形檢查旋轉、明暗和遮擋是否正確。

評估真正的檢索品質（會用到真正的嵌入模型）：

```bash
python scripts/eval_retrieval.py
```

統計實際使用時 AI 回應的合格率：

```bash
python scripts/ai_pass_rate.py
```

## 隱私

- 存檔、讀書紀錄、筆記的向量資料庫都只存在本機的 `data/`
- 會傳給 AI 服務的只有：貓的狀態、你輸入的話、使用者名字，以及筆記問答時檢索到的少量段落
- 整份筆記檔案不會上傳
- 文生圖完全在本機執行，畫出來的圖存在 `data/images/`
- `data/ai_log.jsonl` 只記錄每次呼叫的結果類別，不記錄對話內容

## 素材與授權

- 貓咪圖片：3D 模型由 `scripts/build_cat_model.py` 用數學函數產生，畫面由 `miaoban/ui/mesh3d.py` 算出，沒有使用外部素材（全部影格見 `docs/貓咪外觀預覽.png`）。造型參考了網路上常見的低多邊形紙模型風格，但形狀是自己用程式定義的，沒有使用他人的模型檔。
- `notes/` 的三份範例筆記：為了示範而寫的課程重點摘要
- 本週插圖：由 Stable Diffusion v1.5 生成（模型授權為 CreativeML Open RAIL-M），視窗中會標明是 AI 生成並列出提示詞

## 生成式 AI 使用聲明

本專案使用生成式 AI（Claude）協助：

- 發想題目、撰寫與修改計畫書
- 規劃程式架構
- 撰寫程式碼、測試與本說明文件的初稿

測試的期望結果依計畫書中的規則訂定。〔請在這裡補上你自己的部分：哪些規則和數值是你決定或調整的、你怎麼檢查和修改 AI 寫的程式、與中央機房 myGPTs 討論了什麼。〕
