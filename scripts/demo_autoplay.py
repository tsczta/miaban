"""錄製 Demo 影片用：啟動真正的喵伴，並依腳本自動操作（餵食、聊天、工具、問筆記、複習題、統計、文生圖）。

用法：
    python scripts/demo_autoplay.py            # 倒數 15 秒後開始，倒數期間請開始螢幕錄影
    python scripts/demo_autoplay.py --skip-image   # 不展示文生圖（時間不夠或沒顯卡時）

游標是真的 Windows 游標：腳本會移動滑鼠、對貓按右鍵、點選單項目、左鍵點貓開聊天、按「送出」，
錄影時看得到每一步點了哪裡。打字是一個字一個字填進聊天輸入框。錄影期間請不要動滑鼠。AI 回應的時間不固定，所以每一步都會等貓回完話再繼續。
"""
import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPoint, QTimer
from PySide6.QtWidgets import QApplication, QPushButton

from miaoban import config, storage
from miaoban.agent import CatAgent
from miaoban.llm_client import LLMClient
from miaoban.pet import Pet
from miaoban.rag import NotesRAG
from miaoban.tools import ToolContext
from miaoban.ui.pet_window import PetWindow

COUNTDOWN_S = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--countdown=")), 15))
TYPE_MS = 90                 # 每個字之間的間隔
CHAT_TIMEOUT_MS = 90_000
IMAGE_TIMEOUT_MS = 15 * 60_000

CHAT_STEPS = [
    "我今天有點累",
    "幫我讀 40 分鐘",
    "我這週讀多久",
    "桃園天氣如何",
    "RAG 是什麼？",          # 筆記內：要附出處
    "第 12 週的擴散模型在筆記裡是怎麼說的？",   # 筆記只有第 4、9、10 週：查不到出處，要老實說找不到
]


def build_window():
    pet = Pet()
    pet.load_dict(storage.load_json(config.SAVE_FILE))
    rag = NotesRAG()
    agent = CatAgent(LLMClient(), pet, ToolContext(pet=pet, search_notes=rag.search))
    window = PetWindow(pet, agent, rag)
    window.show()
    return window


# ---------- 真的滑鼠：移動 Windows 的游標並點擊，錄影才看得到「點了哪裡」 ----------
user32 = ctypes.windll.user32
LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP = 0x0002, 0x0004, 0x0008, 0x0010


def _to_pixels(point: QPoint) -> tuple[int, int]:
    """Qt 的座標是邏輯座標，SetCursorPos 要實際像素，高 DPI 螢幕要乘上縮放比例。"""
    ratio = QApplication.primaryScreen().devicePixelRatio()
    return int(point.x() * ratio), int(point.y() * ratio)


def _cursor_logical() -> QPoint:
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    ratio = QApplication.primaryScreen().devicePixelRatio()
    return QPoint(int(pt.x / ratio), int(pt.y / ratio))


def move_to(target, steps: int = 30):
    """產生器：游標平滑移到 target（QPoint 或回傳 QPoint 的函式，貓在走動時會跟著新位置）。"""
    start = _cursor_logical()
    for i in range(1, steps + 1):
        end = target() if callable(target) else target
        t = i / steps
        t = t * t * (3 - 2 * t)                      # 慢—快—慢
        point = QPoint(int(start.x() + (end.x() - start.x()) * t), int(start.y() + (end.y() - start.y()) * t))
        user32.SetCursorPos(*_to_pixels(point))
        yield 20


def click(button: str = "left"):
    down, up = (LEFT_DOWN, LEFT_UP) if button == "left" else (RIGHT_DOWN, RIGHT_UP)
    user32.mouse_event(down, 0, 0, 0, 0)
    yield 90
    user32.mouse_event(up, 0, 0, 0, 0)
    yield 500


def cat_center(w: PetWindow) -> QPoint:
    # 視窗上半是透明的對話泡泡區，點下去會穿過去；要點貓本體（sprite）的中心
    return w.sprite.mapToGlobal(w.sprite.rect().center())


def widget_center(widget) -> QPoint:
    return widget.mapToGlobal(widget.rect().center())


def menu_item_center(text: str):
    """找出目前打開的右鍵選單裡某個項目的螢幕座標。"""
    menu = QApplication.activePopupWidget()
    if menu is None:
        return None
    for action in menu.actions():
        if action.text() == text:
            return menu.mapToGlobal(menu.actionGeometry(action).center())
    return None


def right_click_menu(w: PetWindow, text: str):
    """對貓按右鍵 → 游標移到選單項目 → 左鍵點下去。"""
    yield from move_to(lambda: cat_center(w))
    yield 300
    yield from click("right")
    yield 500
    pos = menu_item_center(text)
    if pos is None:                                  # 選單項目名稱找不到：直接放棄這次選單
        print(f"  找不到選單項目：{text}", flush=True)
        menu = QApplication.activePopupWidget()
        if menu is not None:
            menu.close()
        return
    yield from move_to(pos)
    yield 400
    yield from click("left")


def left_click_cat(w: PetWindow):
    yield from move_to(lambda: cat_center(w))
    yield 300
    yield from click("left")


def say_to_cat(w: PetWindow, text: str):
    """在聊天輸入框一個字一個字打出來，再用滑鼠按「送出」。"""
    w.chat_dialog.input.setFocus()
    for i in range(1, len(text) + 1):
        w.chat_dialog.input.setText(text[:i])
        yield TYPE_MS
    yield 600
    yield from move_to(widget_center(w.chat_dialog.send_button))
    yield 300
    yield from click("left")


def quiz_visible(w):
    try:
        return getattr(w, "_quiz_dialog", None) is not None and w._quiz_dialog.isVisible()
    except RuntimeError:
        return False


def image_demo(w: PetWindow, log):
    log("右鍵 → 畫一張本週插圖（本機生成，可能要數分鐘；這段等待錄完後可以剪掉）")
    yield from right_click_menu(w, "畫一張本週插圖")
    yield 1000
    yield (lambda: getattr(w, "_image_dialog", None) is not None and w._image_dialog.isVisible(), IMAGE_TIMEOUT_MS)
    yield 9000
    w._image_dialog.close()
    yield 1500


def script(w: PetWindow, skip_image: bool):
    """產生器：yield 數字＝等幾毫秒；yield (條件函式, 逾時毫秒)＝等條件成立。"""
    def log(msg):
        print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

    for s in range(COUNTDOWN_S, 0, -1):
        print(f"  {s} 秒後開始，請現在開始錄影…（錄影期間請不要動滑鼠）", flush=True)
        yield 1000
    log("開始")
    yield 2000
    if "--only-image" in sys.argv:       # 只測文生圖
        yield from image_demo(w, log)
        log("文生圖測試結束")
        return

    # 1. 餵食、摸頭（右鍵選單）
    log("右鍵 → 餵食")
    yield from right_click_menu(w, "餵食")
    yield 5000
    log("右鍵 → 摸頭")
    yield from right_click_menu(w, "摸頭")
    yield 5000

    # 2. 番茄鐘：右鍵 → 開始 → 貓走到角落陪讀 → 再右鍵停止
    log("右鍵 → 開始番茄鐘")
    yield from right_click_menu(w, "開始番茄鐘（25 分鐘）")
    yield 7000
    log("右鍵 → 停止番茄鐘")
    yield from right_click_menu(w, "停止番茄鐘")
    yield 3000

    # 3. 重新讀取筆記
    log("右鍵 → 重新讀取筆記")
    yield from right_click_menu(w, "重新讀取筆記")
    yield 1500
    yield (lambda: not w._busy, CHAT_TIMEOUT_MS)
    yield 5000

    # 4. 左鍵點貓 → 聊天視窗；工具呼叫與筆記問答
    log("左鍵點貓 → 開聊天視窗")
    yield from left_click_cat(w)
    yield 1500
    for text in CHAT_STEPS:
        log(f"聊天：{text}")
        yield from say_to_cat(w, text)
        yield 800
        yield (lambda: not w._busy, CHAT_TIMEOUT_MS)
        yield 6000                       # 停久一點，方便暫停截圖
    if w.pet.pomodoro.focusing:
        w.stop_pomodoro()                # 把「讀 40 分鐘」的番茄鐘收掉
    yield 1000
    w.chat_dialog.hide()
    yield 1500

    # 5. 專注結束：貓走到畫面中央，AI 說一句話，稍後自動出複習題
    #    （直接呼叫「時間到」的處理函式，不用真的等 25 分鐘）
    log("專注結束 → 提醒 → 自動出複習題")
    yield from right_click_menu(w, "開始番茄鐘（25 分鐘）")
    yield 3000
    w._on_focus_done()
    yield 12000
    yield (lambda: quiz_visible(w), 40_000)
    if not quiz_visible(w):
        log("自動出題沒出來 → 右鍵 → 出一題複習題")
        yield from right_click_menu(w, "出一題複習題")
        yield 800
        yield (lambda: quiz_visible(w), CHAT_TIMEOUT_MS)
    yield 5000
    buttons = [b for b in w._quiz_dialog.findChildren(QPushButton) if b.text()[:2] in ("A.", "B.", "C.", "D.")]
    if buttons:
        yield from move_to(widget_center(buttons[0]))
        yield 400
        yield from click("left")
    yield 6000
    try:                                 # 視窗答完可能已自動關閉並被刪除
        if w._quiz_dialog.isVisible():
            w._quiz_dialog.close()
    except RuntimeError:
        pass
    if w.pet.pomodoro.phase != "idle" and w.pet.pomodoro.focusing:
        yield from right_click_menu(w, "停止番茄鐘")
    yield 1500

    # 6. 讀書統計
    log("右鍵 → 讀書統計")
    yield from right_click_menu(w, "讀書統計")
    yield 7000
    w._stats_dialog.close()
    yield 1500

    # 7. 文生圖
    if not skip_image:
        yield from image_demo(w, log)

    log("結束，可以停止錄影了")
    # 結尾也由 AI 說（不是寫死的台詞）；AI 失敗時才會是內建台詞
    w._say_event("focus_done", "示範影片到這裡結束了，請用貓的口吻向觀眾道別，一句話。")
    yield 8000


def main() -> int:
    skip_image = "--skip-image" in sys.argv
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    window = build_window()
    app.aboutToQuit.connect(window.save)
    app.aboutToQuit.connect(window.wait_workers)

    gen = script(window, skip_image)
    state = {"cond": None, "deadline": 0.0}

    def advance():
        if state["cond"] is not None:
            cond = state["cond"]
            if not cond() and time.monotonic() < state["deadline"]:
                QTimer.singleShot(300, advance)
                return
            state["cond"] = None
        try:
            item = next(gen)
        except StopIteration:
            return          # 腳本跑完，貓繼續留在桌面，由你自己關掉
        if isinstance(item, tuple):
            state["cond"], timeout = item
            state["deadline"] = time.monotonic() + timeout / 1000
            QTimer.singleShot(300, advance)
        else:
            QTimer.singleShot(int(item), advance)

    QTimer.singleShot(2000, advance)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
