# 產生期末簡報 HTML，再用 Edge 轉成 PDF。要改內容就改這個檔，再執行一次。
import html
from pathlib import Path
HERE = Path(__file__).parent
GITHUB = "https://github.com/tsczta/miaban"
slides = []   # (key, html)

def S(key, title, body, kicker=""):
    k = f'<div class="kicker">{kicker}</div>' if kicker else ""
    slides.append((key, f'<section>{k}<h2>{title}</h2>{body}</section>'))
def ul(*a): return "<ul>" + "".join(f"<li>{x}</li>" for x in a) + "</ul>"
def two(l, r, w="1fr 1fr"): return f'<div class="two" style="grid-template-columns:{w}"><div>{l}</div><div>{r}</div></div>'
def img(name, cap="", h=None):
    st = f' style="max-height:{h}px"' if h else ""
    c = f'<div class="cap">{cap}</div>' if cap else ""
    return f'<figure><img src="img/{name}"{st}>{c}</figure>'
def row(*items):
    return '<div class="imgrow">' + "".join(items) + "</div>"
def ph(t, h=260): return f'<div class="ph" style="height:{h}px">【貼上截圖】{t}</div>'
def table(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><tr>{th}</tr>{tr}</table>'
def note(t): return f'<div class="note">{t}</div>'

# 1 封面
slides.append(("cover", f'''<section class="cover"><div><h1>喵伴</h1><p class="sub">生成式 AI 讀書陪伴貓咪桌寵</p>
<p class="tag">Python 決定貓的狀態與規則，AI 只負責貓說什麼</p></div>
<div class="links"><p>▶ Demo 影片（2 分 42 秒）：<b><a href="https://youtu.be/Qkse6vjk6ic">youtu.be/Qkse6vjk6ic</a></b></p>
<p>GitHub：<b><a href="{GITHUB}">{GITHUB.replace("https://","")}</a></b></p>
<p class="who2">本專案是 Python 桌面程式（非 Colab 實作），以 GitHub 連結與操作截圖呈現成果。</p>
<p class="who">生成式 AI 與 Python 整合・期末專案　姓名：林楷崋　學號：113403018</p></div></section>'''))

# 2 目錄（頁碼最後回填）
slides.append(("toc", "TOC"))

S("models", "一、使用的模型與工具", table(["模型／工具", "在專案中做了什麼", "產出"], [
 ["Gemini（gemini-2.5-flash）<br>經 AISuite 呼叫；備援 Groq、Ollama", "對話、工具呼叫、出複習題；前面的模型失敗自動換下一個", "貓的回覆、工具呼叫決策、複習題"],
 ["多語嵌入模型<br>paraphrase-multilingual-MiniLM-L12-v2 + Chroma", "把筆記轉成向量，LangChain 切段後做相似度檢索（RAG）", "筆記問答的出處"],
 ["Stable Diffusion v1.5（Diffusers）", "在自己的電腦上畫「本週插圖」，不上傳資料", "AI 生成插圖（第 4、20 頁）"],
 ["Tripo（AI 3D 生成）", "產生低多邊形橘貓的模型與骨架（再另外上色）", "assets/cat.glb（第 5 頁）"],
 ["Claude（Claude Code）", "協助規劃架構、撰寫程式與測試初稿、剪輯 Demo 影片、製作簡報初稿", "見第 6、7 頁的說明與截圖"],
 ["Windows 內建語音（Hanhan）", "Demo 影片的旁白", "影片旁白"],
 ["<b>非生成式、自己寫的部分</b>", "狀態機、番茄鐘、驗證規則、numpy 3D 繪圖（GLB 解析、骨架蒙皮、z-buffer）、音效合成", "全部在 GitHub"],
], "w"), "一、介紹你使用的模型")

S("genimg", "AI 生成圖片：Stable Diffusion 本週插圖", two(
 img("gen_original.png", "生成原圖（512×512，存於 data/images/）", 470),
 img("s_image_ui.png", "操作介面：視窗標明「這張圖由 AI（Stable Diffusion）在本機生成」並列出提示詞與種子", 470)),
 "一、介紹你使用的模型") 

S("tripo", "AI 生成 3D 模型：Tripo", two(
 ul("<b>Tripo 以 2D 參考圖生成 3D 模型</b>（圖生 3D，沒有用文字提示詞），並產生骨架（36 個關節）", "<b>上色與細節修改：用 Claude 協助</b>，把頂點顏色塗成橘色 #D9772F，並調整細節", "模型 2,462 個三角面、頂點顏色", "<b>讀檔、轉正、擺姿勢、繪圖都是自己用 numpy 寫的</b>，沒有使用 3D 引擎") + img("cat3d_compare.png", "Tripo 產生的貓與參考圖比較", 200),
 img("tripo_ui.png", "Tripo 操作介面：左側是上傳的 2D 參考圖，中間是產生出的低多邊形貓，AI 模型為 H3.5", 420), "1fr 1.25fr"), "一、介紹你使用的模型")

S("aiuse", "生成式 AI 協助說明（Claude）", table(["項目", "AI 協助的部分", "我自己做的部分"], [
 ["題目與規劃", "依作業說明協助整理發想文件：簡介、使用技術、AI 的角色與輸出驗證、可行性、風險與 AI 使用揭露、系統架構", "決定做「讀書陪伴貓咪」，因為我自己讀書容易分心；決定 AI 只負責說話、規則由 Python 管；決定要做番茄鐘、筆記問答、複習題與文生圖"],
 ["3D 貓咪", "Claude 協助替 Tripo 產生的模型上色並修改細節，並寫讀檔、骨架、繪圖程式", "我用 Tripo 產生模型與骨架；選定橘貓外觀；檢查各姿勢是否自然，發現後腳骨架缺失就重新生成"],
 ["程式與測試", "撰寫程式碼、測試與 README 初稿；除錯（Gemini 與 AISuite 連線問題）", "訂定規則與數值：專注 25 分（5–60）、聊天 60 字／筆記問答 150 字、檢索門檻 0.30；貼上金鑰並實測每個功能"],
 ["Demo 影片與簡報", "協助剪輯影片、合成旁白與字幕、製作簡報初稿", "設計 Demo 流程與要展示的功能；確認內容正確並修改文字"],
 ["我的理解", "—", "AI 是會出錯的：所以每個輸出都要由 Python 檢查格式、字數與出處；RAG 是先查筆記再回答，查不到就拒答；工具呼叫要有白名單與參數檢查"],
], "w"), "註二：AI 協助說明")

S("prompts", "Prompt 與生成結果截圖（Claude）", two(img("claude_plan_c.png", "規劃：依作業說明請 Claude 建立專案發想文件，逐節填寫", 420),
 img("claude_fix_c.png", "除錯：貼上金鑰後仍連不上 AI，Claude 找出兩個原因並實測各功能", 420)) +
 '<div class="note" style="margin-top:6px;padding:6px 14px;font-size:16px"><b>我的理解：</b>左圖是我讓 Claude 依作業說明先建立專案文件，我再檢查每一節是否符合我的想法。右圖的 AI 連不上，原因有兩個：（1）Gemini 的 v1 API 不接受系統提示詞，會回 400 錯誤，所以改指定 v1beta；（2）AISuite 要用工具呼叫時需要 mcp 套件，沒裝就會當掉，所以補裝並加進 requirements.txt。之前只用假的 AI 測，所以沒發現；有了真的金鑰實測，才找到這兩個問題。修好後，我實際操作各項功能（聊天、番茄鐘、筆記問答、複習題）確認都能正常回應。</div>', "註二：Prompt 截圖")

S("target", "二、目標使用者與問題", two(ul("<b>目標使用者</b>：在電腦前讀書、準備考試的學生", "一個人讀書容易分心，也不容易休息", "筆記越寫越多，很難回頭複習", "一般番茄鐘只會倒數，沒有陪伴，也不會幫你複習"),
 ul("<b>設計動機</b>：把讀書需要的功能放進一隻住在桌面上的貓", "番茄鐘：陪你專注、到點提醒休息", "對話：累了可以跟牠聊", "筆記問答與複習題：根據<b>自己的筆記</b>回答與出題", "週插圖：把這週讀書的樣子畫成一張圖")), "二、專案想達成的目的")

S("principle", "專案目的與核心設計原則", ul("<b>Python 決定貓的狀態與規則，AI 只負責貓說什麼</b>", "AI 斷線、額度用完或輸出不合格時，貓改說內建台詞，程式照常運作", "AI 的輸出必須通過 Python 檢查才會顯示（JSON 格式、字數、動作清單、出處編號）", "筆記問答找不到出處就拒答，不亂編", "資料留在本機；送出去的只有貓的狀態、使用者的話、少量檢索到的筆記段落", "文生圖完全在本機執行，提示詞由 Python 組，使用者與語言模型都不能改"), "二、專案想達成的目的")

S("arch", "創意與創新角度：架構", '''<div class="arch">
<div class="box py">Python 規則層<br><small>needs.py 需求數值 ・ state_machine.py 狀態機 ・ pomodoro.py ・ validator.py 驗證 ・ tools.py 工具白名單</small></div>
<div class="arrow">↕</div>
<div class="row"><div class="box ai">AI 層（agent.py）<br><small>AISuite → Gemini / Groq / Ollama<br>只負責「說什麼」</small></div>
<div class="box ai">RAG（rag.py）<br><small>LangChain + Chroma<br>嵌入模型檢索筆記</small></div>
<div class="box ai">文生圖（imagegen.py）<br><small>Diffusers + Stable Diffusion v1.5<br>本機執行</small></div></div>
<div class="arrow">↕</div>
<div class="box ui">桌寵視窗（PySide6）＋ 自製 3D 繪圖（numpy）＋ 合成音效</div></div>''' + note("創新點：不是把 AI 當成整個系統，而是讓 Python 規則層把關每一個 AI 輸出。"), "二、專案想達成的目的")

S("useful", "實用性：它怎麼幫助讀書", table(["讀書的問題", "喵伴怎麼處理", "用到的技術"], [
 ["容易分心", "開番茄鐘，貓走到角落安靜陪你；時間到走到畫面中央提醒", "狀態機、番茄鐘、AI 台詞"],
 ["累了、孤單", "左鍵點貓聊天，貓依牠的狀態回話", "AISuite 對話"],
 ["想快速問筆記", "根據自己的 notes/ 回答並附出處；找不到就說找不到", "RAG"],
 ["不知道有沒有懂", "專注結束後從筆記出單選題，答完顯示解答與出處", "RAG + 出題"],
 ["不知道這週讀多少", "說「我這週讀多久」或看統計圖", "工具呼叫、統計"],
], "w"), "二、專案想達成的目的")

S("p_pet", "過程｜桌寵本體與需求數值", row(img("s_feed.png", "餵食：貓趴下吃飼料（喀滋喀滋），再說謝謝", 290), img("s_wave.png", "摸頭後開心揮手", 290)) +
 ul("飽足、心情、精力隨時間變化，決定貓待機、走路、睡覺、討摸或喊餓；透明無邊框、永遠在最上層、可拖曳", "右鍵選單：番茄鐘、餵食、摸頭、複習題、重新讀取筆記、統計、本週插圖、音效", "數值存在本機 JSON，重開後補算關閉期間的變化；音效（喀滋聲、喵、呼嚕、鈴聲）用 numpy 自己合成"), "三、過程｜調整與引導")

S("p_pomo", "過程｜番茄鐘", row(img("s_pomodoro.png", "開始番茄鐘：貓走到角落安靜陪讀，下方顯示倒數", 290), img("s_focusdone.png", "專注結束：貓走到畫面中央，由 AI 說一句提醒", 290)) +
 ul("專注 25 分鐘（可調 5–60）、休息 5 分鐘；到點由 <b>AI</b> 依貓的狀態說提醒，AI 失敗時用內建台詞", "時間到後稍待幾秒，會自動從筆記出一題複習題") + note("Demo 影片為了縮短展示，直接觸發「時間到」，沒有真的等 25 分鐘。"), "三、過程｜調整與引導")

S("p_3d", "過程｜3D 貓的外觀迭代", two(table(["版本", "做法", "問題"], [
 ["1", "2D 像素圖 → 2D 向量圖", "不夠立體"],
 ["2", "距離函數 + marching cubes + 網格簡化", "造型接縫明顯、網格簡化挑形狀"],
 ["3", "Blender 建模與骨架（OBJ）", "流程複雜，說明起來太多"],
 ["4", "脊椎放樣成單一網格", "姿勢變化有限"],
 ["5", "<b>Tripo 生成 GLB + 自己寫的骨架動畫</b>", "第一個 GLB 骨架缺後腳，重新生成第二個（36 關節）"],
], "w"), img("cat3d_compare.png", "現成 GLB 模型與參考圖", 250)) + note("取捨：自己建模成本高，改用 AI 生成模型，把力氣放在讀檔、骨架、姿勢與繪圖（旋轉、明暗、z-buffer、抗鋸齒）。"), "三、過程｜調整與引導")

S("p_chat", "過程｜AI 對話與輸出驗證", two(img("s_chat1.png", "聊天視窗（含輸入與貓的回覆）", 470), ul("AI 必須回傳 JSON：reply、action、emotion、sources", "Python 檢查：合法 JSON、字數上限（聊天 60 字、筆記問答 150 字）、action 與 emotion 在清單內、sources 在這次檢索結果內", "不合格 → 附上原因請 AI 修正一次 → 仍不合格、逾時 10 秒或連不上 → 內建台詞", "聊天視窗下方有隱私提醒：不要輸入個人資料"), "1fr 1.3fr"), "三、過程｜調整與引導")

S("p_tool", "過程｜工具呼叫（AI Agent）", two(img("s_chat_tool.png", "「幫我讀 40 分鐘」→ 開始番茄鐘；「我這週讀多久」→ 查讀書紀錄", 400), img("s_chat_weather.png", "「桃園天氣如何」→ 查中央氣象署開放資料", 400)) + note("安全：工具必須在白名單內；參數型別與範圍都要通過（例如番茄鐘 5–60 分鐘）；一次對話最多 3 輪工具呼叫；工具不能修改貓的數值。"), "三、過程｜調整與引導")

S("p_rag", "過程｜筆記問答（RAG）", two(img("s_chat_rag.png", "問「RAG 是什麼？」→ 回答並附出處；問筆記沒有的第 12 週 → 老實說找不到", 480),
 ul("把 .md／.txt／.pdf 放進 notes/，右鍵「重新讀取筆記」", "LangChain 切段（150 字、重疊 30 字）→ 嵌入模型 → Chroma", "相似度門檻 0.30；回答的 sources 必須在檢索結果內", "查過筆記卻沒有合格回答時，寧可說找不到", "評估：範例題組命中率 11/12（92%）、筆記外問題拒答率 5/5（100%）"), "1fr 1.2fr"), "三、過程｜調整與引導")

S("p_quiz", "過程｜複習題", row(img("s_quiz.png", "從筆記出單選題", 300), img("s_quiz_ans.png", "答完顯示正確答案與筆記出處（影片中示範的是答錯的畫面）", 300)) +
 ul("專注結束後自動出題，也可從右鍵選單手動出題", "題目由 AI 依檢索到的筆記段落產生，同樣通過 Python 驗證；答對、答錯有不同的音效"), "三、過程｜調整與引導")

S("p_stats", "過程｜讀書統計", two(img("s_stats.png", "最近 7 天專注時間長條圖", 330), ul("右鍵「讀書統計」顯示最近 7 天的專注時間", "讀書紀錄存在本機 JSON", "AI 的「我這週讀多久」也是讀這份紀錄") + note("說明：這張截圖拍攝時還沒有累積讀書紀錄，所以圖是空的（0 分鐘）；有專注紀錄後，長條圖就會顯示每天的時間。")), "三、過程｜調整與引導")

S("p_img", "過程｜文生圖：提示詞設計與驗證", two(img("s_image_ui.png", "操作介面（標明 AI 生成、提示詞、種子）", 420), ul("提示詞由 Python 依貓的狀態與這週專注時間，從固定清單組出", "使用者和語言模型都不能改提示詞", "檢查：必須是 512×512，而且不能幾乎是單一顏色（例如被安全檢查擋成全黑）", "不合格就換種子重畫一次，仍失敗就改說內建台詞", "在本機執行，實測約 1 分鐘出一張圖（有 NVIDIA 顯示卡）", "本例提示詞：an orange tabby cat looking up with big eyes… cute children's book illustration"), "1fr 1.3fr"), "三、過程｜調整與引導")

S("problems", "開發遇到的問題與解決方法", table(["問題", "原因", "解決方法"], [
 ["連不上 Gemini", "AISuite 要用 v1beta API，且缺 mcp 套件", "修正設定並補裝套件，之後用真正的 AI 驗證各功能"],
 ["免費額度偶爾失敗", "疑似每分鐘次數限制", "模型備援（Gemini → Groq → Ollama）＋內建台詞；54 次呼叫中 3 次失敗"],
 ["第一個 GLB 做不出站和走", "骨架沒有後腳關節鏈", "重新生成 36 關節的模型，自己寫骨架動畫"],
 ["坐下時四腳沒著地、尾巴懸空", "同一個模型用角度擺姿勢", "用二分法算傾斜角，讓前後腳同時著地；尾巴貼地"],
 ["AI 可能亂編出處", "語言模型會幻想", "sources 必須在檢索結果內，否則改說找不到"],
 ["筆記外的問題也會硬答", "模型想幫忙", "系統提示詞規定：筆記問題只能依檢索結果，查不到就說找不到"],
], "w"), "三、過程｜調整與引導")

S("results", "四、最終成果｜功能完成度", table(["功能", "狀態", "頁碼"], [
 ["桌寵本體、需求數值、狀態機、存檔", "✓ 完成", "12"], ["番茄鐘（開始、陪讀、提醒）", "✓ 完成", "13"],
 ["自製 3D 貓與姿勢動畫", "✓ 完成", "14"], ["AI 對話與輸出驗證", "✓ 完成", "15"],
 ["工具呼叫（番茄鐘、讀書紀錄、天氣）", "✓ 完成", "16"], ["筆記問答 RAG（附出處、拒答）", "✓ 完成", "17"],
 ["複習題", "✓ 完成", "18"], ["讀書統計", "✓ 完成（需累積紀錄）", "19"], ["文生圖：本週插圖", "✓ 完成（選用，本機執行）", "20"],
], "w"), "四、專案最終成果")

S("tests", "測試與穩定性", two(table(["項目", "結果"], [
 ["pytest（假 AI、假時鐘、假嵌入、假畫家，不需網路與金鑰）", "<b>251 個測試通過</b>"],
 ["筆記檢索：筆記內 12 題", "命中前 3 名 11/12（92%）"],
 ["筆記檢索：筆記外 5 題", "全部拒答 5/5（100%）"],
 ["實際使用的 AI 呼叫（ai_pass_rate.py）", "54 次：51 次成功、3 次因額度或連線失敗而改用內建台詞；成功回覆的一次合格率 100%"],
], "w"), ul("<b>測過的情境</b>：無金鑰、斷網、AI 輸出格式錯誤、逾時、筆記外問題、工具參數超出範圍", "<b>真實使用</b>：Demo 影片中用真正的 Gemini 跑完聊天、工具呼叫、筆記問答、出題與文生圖，沒有退回內建台詞", "<b>AI 失效時</b>貓仍照常運作") + note("<b>同學試用回饋</b>：一位同學試用後覺得非常好用。桌寵的互動很可愛；番茄鐘、天氣查詢等功能都很實用，尤其是筆記問答（RAG），他認為相比其他 AI 教學，附上出處的作法更可靠；文生圖讓他覺得讀完的一週有一張圖片的回饋感。<br>評估筆記是範例題組；換成自己的筆記後要重新評估檢索門檻。"), "1.5fr 1fr"), "四、專案最終成果")

S("reflect", "反思：取捨、限制與未來改進", two(ul("<b>取捨</b>", "穩定性優先：AI 只負責說話，規則由 Python 把關", "3D 外觀用 AI 生成的模型，時間投入在讀檔、骨架與繪圖", "文生圖在本機跑：隱私好，但要下載大檔案、需要顯示卡", "<b>設計動機</b>：把讀書需要的陪伴、提醒、複習放在同一隻貓身上"),
 ul("<b>限制</b>", "貓的影格約 140 張，第一次啟動要算 30–40 秒（之後有快取）", "文生圖無顯卡時要數分鐘", "Gemini 免費額度偶爾失敗", "檢索門檻依範例筆記調整；尚未大量使用者測試", "<b>未來改進</b>", "更多動作與互動、語音輸入、更多筆記格式、更完整的使用者測試與讀書紀錄的長期統計")), "四、專案最終成果")

slides.append(("last", f'''<section class="last"><h2>Demo 影片與連結</h2><div class="big">▶ YouTube（2 分 42 秒）：<b><a href="https://youtu.be/Qkse6vjk6ic">https://youtu.be/Qkse6vjk6ic</a></b></div>
<div class="big">GitHub：<b><a href="{GITHUB}">{GITHUB}</a></b></div>
<p class="muted">影片內容：桌寵互動 → 番茄鐘 → 筆記讀取 → AI 對話 → 工具呼叫 → 筆記問答 → 複習題 → 讀書統計 → 文生圖</p></section>'''))

keys = [k for k, _ in slides]; P = {k: i + 1 for i, k in enumerate(keys)}
toc = f'''<section><h2>目錄｜評分項目對照</h2><div class="two" style="grid-template-columns:1fr 1fr"><div>{table(["老師的要求", "頁碼"], [
 ["YouTube 介紹影片（三分鐘內）放首頁", f"{P['cover']}、{P['last']}"], ["一、介紹使用的模型", f"{P['models']}~{P['prompts']}"],
 ["二、專案想達成的目的", f"{P['target']}~{P['useful']}"], ["三、文字＋截圖呈現重點（調整、引導）", f"{P['p_pet']}~{P['problems']}"],
 ["四、專案最終成果", f"{P['results']}~{P['last']}"], ["註二：AI 協助說明、Prompt 截圖", f"{P['aiuse']}~{P['prompts']}"],
 ["特別注意：圖片生成原圖與操作介面", f"{P['genimg']}、{P['p_img']}"], ["作品連結與重點截圖", f"{P['cover']}、{P['last']}"]], "w")}</div><div>{table(["評分項目", "頁碼"], [
 ["完整度：預計功能是否完成", P['results']], ["完整度：成果完整呈現", f"{P['p_pet']}~{P['p_img']}"], ["完整度：細節與穩定、測試情境", P['tests']],
 ["創意實用：目標使用者與問題", P['target']], ["創意實用：真的能解決、實用性", P['useful']], ["創意實用：自己的想法、創新角度", f"{P['principle']}~{P['arch']}"],
 ["反思：設計動機", f"{P['target']}、{P['reflect']}"], ["反思：開發問題與解決方法", f"{P['p_3d']}、{P['problems']}"], ["反思：取捨、限制、未來改進", P['reflect']], ["反思：Demo 影片", f"{P['cover']}、{P['last']}"]], "w")}</div></div></section>'''
out = []
for i, (k, h) in enumerate(slides, 1):
    h = toc if h == "TOC" else h
    h = h.replace("</section>", f'<div class="pn">{i}</div></section>', 1) if i > 1 else h
    out.append(h)
css = '''@page{size:1280px 720px;margin:0}*{box-sizing:border-box}body{margin:0;font-family:"Microsoft JhengHei",sans-serif;color:#2b2b2b}
section{width:1280px;height:720px;padding:34px 60px 40px 66px;page-break-after:always;overflow:hidden;background:#fffaf3;position:relative}
section::before{content:"";position:absolute;left:0;top:0;width:14px;height:100%;background:#d9772f}
.kicker{font-size:17px;color:#d9772f;font-weight:bold;margin-bottom:2px}h2{font-size:35px;margin:0 0 16px;color:#b85a14}
li{font-size:22px;line-height:1.5;margin-bottom:5px}ul{margin:0;padding-left:26px}
.two{display:grid;gap:30px;align-items:start}figure{margin:0 0 10px}figure img{max-width:100%;max-height:420px;border-radius:10px;border:1px solid #e3cdb4;display:block;margin:0 auto}
.imgrow{display:flex;gap:26px;justify-content:center;align-items:flex-start;margin-bottom:8px}.imgrow figure{flex:1;margin:0}.imgrow figure img{max-width:100%}th{white-space:nowrap}.cap{font-size:16px;color:#6b5a4c;text-align:center;margin-top:6px}
table{border-collapse:collapse;width:100%;font-size:19px}th,td{border:1px solid #d9b99a;padding:7px 11px;text-align:left;vertical-align:top}th{background:#f6d9bd}table.w{background:#fff}
.ph{border:3px dashed #d9772f;background:#fff1e0;color:#b85a14;font-size:20px;display:flex;align-items:center;justify-content:center;text-align:center;padding:10px}
.note{margin-top:14px;padding:10px 16px;background:#fff1e0;border-left:6px solid #d9772f;font-size:19px;line-height:1.45}
.pn{position:absolute;right:30px;bottom:14px;font-size:16px;color:#a08a76}
.cover{display:flex;flex-direction:column;justify-content:space-between;padding:80px 90px}.cover h1{font-size:130px;margin:0;color:#b85a14}.sub{font-size:44px;margin:0}.tag{font-size:26px;color:#6b5a4c}
.links p{font-size:27px;margin:8px 0}.links .who2{font-size:20px;color:#6b5a4c}.links .who{font-size:21px;color:#6b5a4c}
.arch{display:flex;flex-direction:column;gap:6px;align-items:stretch}.box{border-radius:14px;padding:14px 18px;font-size:22px;text-align:center;font-weight:bold}
.box small{font-weight:normal;font-size:17px}.py{background:#d9772f;color:#fff}.ai{background:#fff;border:2px solid #d9772f;flex:1}.ui{background:#f6d9bd}.row{display:flex;gap:14px}.arrow{text-align:center;font-size:22px;color:#b85a14;line-height:1}
.last{display:flex;flex-direction:column;justify-content:center;gap:22px}.last .big{font-size:32px}a{color:inherit;text-decoration:none}.muted{font-size:21px;color:#6b5a4c}'''
doc = f'<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><title>喵伴 期末專案簡報</title><style>{css}</style><body>' + "".join(out) + "</body></html>"
(HERE / "喵伴_期末簡報.html").write_text(doc, encoding="utf8")
print(len(slides), "頁", P)
