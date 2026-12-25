"""桌寵主視窗：透明、無邊框、永遠在最上層，可以拖曳。

這個檔案只負責「畫面與操作」。貓的狀態由 Pet 決定，貓說的話由 CatAgent 決定。
- 每秒：呼叫 pet.tick() 更新數值與狀態（不需要 AI）
- 每 0.1 秒：換下一張影格，走路時順便移動視窗
- 左鍵點貓：開聊天視窗；右鍵：功能選單；按住拖曳：移動貓
- 不按鍵在貓身上來回移動：摸貓；待機時貓的頭會跟著游標轉（判斷規則在 mouse.py）
- 摸頭、餵食、番茄鐘、答題、收到回覆時播放音效（sounds.py 用 numpy 合成）
"""
import random
import time

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QAction, QCursor, QGuiApplication
from PySide6.QtWidgets import (QApplication, QInputDialog, QLabel, QMenu, QVBoxLayout,
                               QWidget)

from .. import config, fallback_lines, mouse, storage
from .. import pomodoro as pomo
from .. import state_machine as sm
from ..agent import CatAgent, ChatResult
from .. import imagegen
from ..pet import Pet
from ..rag import NotesRAG
from ..stats import save_week_chart
from . import glb_cat, sounds, sprites, theme
from .dialogs import ChatDialog, ImageDialog, QuizDialog, StatsDialog, Worker

FRAME_MS = 100            # 動畫換影格的間隔（每秒 10 格）
WALK_STEP = 4             # 走路時每個影格移動幾個像素
BUBBLE_SECONDS = 7        # 對話泡泡顯示多久
ACTION_SECONDS = 5        # AI 指定的動作播放多久
EAT_SECONDS = 3           # 餵食後先吃幾秒，再接開心的動作
AUTOSAVE_SECONDS = 60


class PetWindow(QWidget):
    def __init__(self, pet: Pet, agent: CatAgent, rag: NotesRAG, painter=None):
        super().__init__()
        self.pet = pet
        self.agent = agent
        self.rag = rag
        self.painter = painter or imagegen.ImageGenerator()   # 文生圖
        self._drawing = False     # 正在畫圖時不接受第二張
        self.rng = random.Random()

        # ---- 視窗設定：無邊框、最上層、不出現在工作列、背景透明 ----
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(sprites.SIZE + 100, sprites.SIZE + 140)   # 貓的上方留空間給對話泡泡

        # ---- 畫面元件：上面是對話泡泡，中間是貓，下面是番茄鐘倒數 ----
        self.bubble = theme.SpeechBubble()       # 有尖角指向貓的對話泡泡
        self.bubble.hide()
        self.sprite = QLabel()
        self.sprite.setFixedSize(sprites.SIZE, sprites.SIZE)
        self.timer_label = QLabel("")
        self.timer_label.setAlignment(Qt.AlignCenter)
        self.timer_label.setStyleSheet(
            "color: white; background: rgba(58,46,42,180); border-radius: 6px;"
            "padding: 1px 6px; font-size: 12px;")
        self.timer_label.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addStretch(1)                       # 把內容往下推，貓的位置才固定
        layout.addWidget(self.bubble)
        layout.addWidget(self.sprite, 0, Qt.AlignHCenter)
        layout.addWidget(self.timer_label, 0, Qt.AlignHCenter)

        # ---- 動畫 ----
        self.frames = sprites.build_frames()
        self.frame_index = 0
        self.walk_direction = 1
        self._shown = "idle"           # 目前播放的是哪一組影格
        self._transition = []          # 還沒播完的過渡影格
        self.override_action = ""      # AI 或事件指定的動作，暫時蓋過狀態動畫
        self.override_until = 0.0
        self.bubble_until = 0.0

        # ---- 拖曳 ----
        self._press_pos = None
        self._dragging = False
        # ---- 摸貓與看游標 ----
        self.rub = mouse.RubDetector()
        self._look = 0                 # 頭目前轉到第幾格（0 是正中間）
        self.setMouseTracking(True)    # 沒按滑鼠鍵也要收到游標移動
        self.sprite.setMouseTracking(True)

        # ---- 其他視窗與背景工作 ----
        self.chat_dialog = None
        self._workers = set()          # 保留參考，背景工作才不會被提早回收
        self._busy = False             # 是否正在等 AI 回覆
        self.notes_ready = False       # 筆記索引建好、而且有內容時才是 True
        self._last_tick = time.monotonic()
        self._since_save = 0.0

        self.logic_timer = QTimer(self)
        self.logic_timer.timeout.connect(self._on_logic_tick)
        self.logic_timer.start(1000)
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._on_anim_tick)
        self.anim_timer.start(FRAME_MS)

        # ---- 音效：WAV 載入需要一點時間，打招呼的喵稍微晚一點播 ----
        self.sounds = sounds.SoundPlayer(config.DATA_DIR / "sounds", enabled=pet.sound_on)

        self._move_to_corner()
        self._on_anim_tick()
        self._run(self._build_index, self._on_index_ready)
        hello = f"{pet.user_name}，" if pet.user_name else ""
        self.say(f"{hello}我來陪你讀書了喵！", "purr")
        QTimer.singleShot(500, lambda: self.sounds.play("meow"))

    # ================= 背景工作 =================
    def _run(self, fn, on_done, *args):
        worker = Worker(fn, *args)
        self._workers.add(worker)
        worker.done.connect(on_done)
        worker.finished.connect(lambda: self._workers.discard(worker))
        worker.start()

    def _build_index(self):
        return self.rag.build_index()

    def _on_index_ready(self, count):
        self.notes_ready = count is not None and count > 0

    # ================= 每秒的邏輯更新（不需要 AI）=================
    def _on_logic_tick(self):
        now = time.monotonic()
        elapsed = now - self._last_tick
        self._last_tick = now
        event = self.pet.tick(elapsed)
        if event == pomo.EVENT_FOCUS_DONE:
            self._on_focus_done()
        elif event == pomo.EVENT_BREAK_DONE:
            self._say_event("break_done", "休息時間結束了，問使用者要不要再專注一次。")

        self._update_timer_label()
        if self.bubble.isVisible() and time.monotonic() > self.bubble_until:
            self.bubble.hide()

        self._since_save += elapsed
        if self._since_save >= AUTOSAVE_SECONDS:
            self.save()

    def _update_timer_label(self):
        phase = self.pet.pomodoro.phase
        if phase == pomo.PHASE_IDLE:
            self.timer_label.hide()
            return
        minutes, seconds = divmod(self.pet.pomodoro.remaining_seconds(), 60)
        name = "專注" if phase == pomo.PHASE_FOCUS else "休息"
        self.timer_label.setText(f"{name} {minutes:02d}:{seconds:02d}")
        self.timer_label.show()

    # ================= 動畫 =================
    def current_animation(self) -> str:
        if self.override_action and time.monotonic() < self.override_until:
            return self.override_action
        self.override_action = ""
        return self.pet.state

    def _on_anim_tick(self):
        name = self.current_animation()
        # 待機時看游標。要換別的動作時，頭先轉回正中間再換，畫面才不會跳一下
        if self._shown == "idle" and not self._transition:
            target = self._look_target() if name == sm.IDLE else 0
            if target or self._look:
                self._look += (target > self._look) - (target < self._look)   # 每格只轉一步
                look = self.frames["look"]
                self.sprite.setPixmap(look[len(look) // 2 + self._look])
                self.frame_index = -1
                return
        else:
            self._look = 0
        # 往左走時用另一組面向左邊的影格
        shown = "walk_left" if name == sm.WALK and self.walk_direction < 0 else name
        if shown != self._shown:
            # 換動作了：如果基本姿勢不同（例如坐著 → 走路），先排入過渡影格
            key = f"{glb_cat.pose_of(self._shown)}>{glb_cat.pose_of(shown)}"
            self._transition = list(self.frames.get(key, []))
            self._shown = shown
            self.frame_index = -1
        if self._transition:
            self.sprite.setPixmap(self._transition.pop(0))
            return
        frames = self.frames.get(shown, self.frames["idle"])
        self.frame_index = (self.frame_index + 1) % len(frames)
        self.sprite.setPixmap(frames[self.frame_index])
        if name == sm.WALK and not self._dragging:
            self._walk_step()

    def _look_target(self) -> int:
        """游標在貓的哪一邊，頭就轉向哪一邊。拖曳中不看。"""
        if self._dragging:
            return 0
        center = self.sprite.mapToGlobal(self.sprite.rect().center())
        return mouse.look_step(QCursor.pos().x() - center.x(), glb_cat.LOOK_STEPS)

    def _screen_rect(self):
        screen = self.screen() or QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    def _walk_step(self):
        """走路：左右移動，碰到螢幕邊緣就回頭。"""
        area = self._screen_rect()
        x = self.x() + WALK_STEP * self.walk_direction
        if x < area.left():
            x, self.walk_direction = area.left(), 1
        elif x + self.width() > area.right():
            x, self.walk_direction = area.right() - self.width(), -1
        self.move(x, self.y())

    def _move_to_corner(self):
        area = self._screen_rect()
        self.move(area.right() - self.width() - 20, area.bottom() - self.height() - 10)

    def _move_to_center(self):
        area = self._screen_rect()
        self.move(area.center().x() - self.width() // 2, area.center().y() - self.height() // 2)

    # ================= 說話 =================
    def say(self, text: str, action: str = ""):
        """顯示對話泡泡，並可指定一個暫時的動作。"""
        self.bubble.setText(text)
        self.bubble.show()
        self.bubble_until = time.monotonic() + BUBBLE_SECONDS
        if action in self.frames:
            self.override_action = action
            self.override_until = time.monotonic() + ACTION_SECONDS

    def _show_result(self, result: ChatResult):
        self.say(result.reply, result.action)

    def _say_event(self, event: str, instruction: str):
        """請 AI 依事件說一句話；AI 忙碌或失敗時用內建台詞。"""
        if self._busy:
            line = fallback_lines.pick_event_line(event, self.rng)
            self.say(line["reply"], line["action"])
            return
        self._busy = True

        def done(result):
            self._busy = False
            if result is None:
                line = fallback_lines.pick_event_line(event, self.rng)
                self.say(line["reply"], line["action"])
            else:
                self._show_result(result)

        self._run(self.agent.event_line, done, event, instruction)

    # ================= 番茄鐘 =================
    def start_pomodoro(self, minutes: int = config.DEFAULT_FOCUS_MINUTES):
        try:
            self.pet.pomodoro.start(minutes)
        except ValueError as error:
            self.say(str(error))
            return
        self._after_pomodoro_started()

    def _after_pomodoro_started(self):
        self.sounds.play("ding")
        self._move_to_corner()
        line = fallback_lines.pick_event_line("focus_start", self.rng)
        self.say(line["reply"], line["action"])
        self._update_timer_label()

    def stop_pomodoro(self):
        self.pet.pomodoro.stop()
        self._update_timer_label()
        self.say("番茄鐘停止了喵。")

    def _on_focus_done(self):
        """專注時間到：走到畫面中央提醒休息，稍後出一題複習題。"""
        self.sounds.play("chime")
        self._move_to_center()
        self.save()
        self._say_event("focus_done", "使用者剛完成一段專注，提醒他休息、喝水，可以稱讚他。")
        if self.notes_ready:
            QTimer.singleShot(8000, lambda: self.ask_quiz(silent=True))

    # ================= 聊天 =================
    def open_chat(self):
        if self.chat_dialog is None:
            self.chat_dialog = ChatDialog(avatar=sprites.portrait())   # 貓的大頭貼
            self.chat_dialog.message_sent.connect(self._on_user_message)
        self.chat_dialog.show()
        self.chat_dialog.raise_()
        self.chat_dialog.activateWindow()
        self.chat_dialog.input.setFocus()

    def _on_user_message(self, text: str):
        if self._busy:
            self.chat_dialog.add_line("喵伴", "等我一下喵，我還在想上一句。")
            self.chat_dialog.set_waiting(False)
            return
        self._busy = True
        was_focusing = self.pet.pomodoro.focusing
        self._run(self.agent.chat, lambda result: self._on_chat_done(result, was_focusing), text)

    def _on_chat_done(self, result, was_focusing: bool):
        self._busy = False
        if result is None:   # 程式出了預期外的錯，仍然給一句台詞
            line = fallback_lines.pick_line(self.pet.state, self.rng)
            result = ChatResult(line["reply"], line["action"], line["emotion"], used_fallback=True)
        note = ""
        if result.sources:
            note = "出處：" + "；".join(chunk.source for chunk in result.sources)
        elif result.used_fallback:
            note = "（內建台詞）"
        if self.chat_dialog is not None:
            self.chat_dialog.add_line("喵伴", result.reply, note)
            self.chat_dialog.set_waiting(False)
        self.sounds.play("pop")
        self._show_result(result)
        # AI 透過工具啟動了番茄鐘：貓走到角落安靜陪讀
        if self.pet.pomodoro.focusing and not was_focusing:
            self._move_to_corner()
            self._update_timer_label()

    # ================= 複習題 =================
    def ask_quiz(self, silent: bool = False):
        """從筆記隨機挑一段請 AI 出題。silent=True 時，出不了題就安靜略過。"""
        if self._busy:
            if not silent:
                self.say("等我一下喵，我還在忙。")
            return
        self._busy = True
        if not silent:
            self.say("我想一題考你喵……")

        def make():
            chunk = self.rag.random_chunk(self.rng)
            if chunk is None:
                return "no_notes"
            return self.agent.make_quiz(chunk)

        def done(quiz):
            self._busy = False
            if isinstance(quiz, dict):
                dialog = QuizDialog(quiz)
                dialog.answered.connect(self._on_quiz_answered)
                dialog.setAttribute(Qt.WA_DeleteOnClose)
                self._quiz_dialog = dialog     # 保留參考，視窗才不會消失
                dialog.show()
            elif not silent:
                if quiz == "no_notes":
                    self.say("notes 資料夾裡還沒有筆記喵。")
                else:
                    self.say("我現在想不出題目喵，等等再試。")

        self._run(make, done)

    def _on_quiz_answered(self, correct: bool):
        if correct:
            self.sounds.play("correct")
            self.say("答對了！你好厲害喵～", "purr")
        else:
            self.sounds.play("wrong")
            self.say("沒關係，再看一次筆記喵。", "idle")

    # ================= 選單上的其他功能 =================
    def feed(self):
        """餵食：先趴下吃碗裡的飼料（喀滋喀滋），吃完再說謝謝、播開心的動作。"""
        self.pet.needs.feed()
        line = fallback_lines.pick_event_line("feed", self.rng)
        self.say("喀滋喀滋……", "eat")
        self.sounds.play("crunch")
        QTimer.singleShot(EAT_SECONDS * 1000, lambda: self._after_eating(line))

    def _after_eating(self, line: dict):
        self.sounds.play("meow")
        self.say(line["reply"], line["action"])

    def pet_head(self):
        self.pet.needs.pet()
        line = fallback_lines.pick_event_line("pet", self.rng)
        self.sounds.play("purr")
        self.say(line["reply"], line["action"])

    def toggle_sound(self, on: bool):
        """右鍵選單的「音效」打勾 / 取消，記在存檔裡，下次啟動也一樣。"""
        self.sounds.enabled = on
        self.pet.sound_on = on
        self.save()

    def rebuild_index(self):
        self.say("我重新讀一次筆記喵……")

        def done(count):
            self._on_index_ready(count)
            if count is None:
                self.say("讀筆記時出錯了喵。")
            else:
                self.say(f"讀完了，共 {count} 段筆記喵！")

        self._run(lambda: self.rag.build_index(force=True), done)

    def show_stats(self):
        path = save_week_chart(self.pet.log, config.DATA_DIR / "week.png")
        self._stats_dialog = StatsDialog(self.pet.log.summary(7), str(path))
        self._stats_dialog.show()

    def _say_line(self, event: str):
        line = fallback_lines.pick_event_line(event, self.rng)
        self.say(line["reply"], line["action"])

    def draw_illustration(self):
        """請擴散模型畫一張本週插圖。畫什麼由 imagegen.build_prompt 依貓的狀態決定。"""
        if not imagegen.is_installed():
            self._say_line("image_missing")
            return
        if self._drawing:
            self.say("我還在畫喵，再等一下。")
            return
        self._drawing = True
        self._say_line("image_start")
        week_minutes = sum(self.pet.log.minutes_by_day(7).values())

        def done(result):
            self._drawing = False
            if not result:
                self._say_line("image_failed")
                return
            self._say_line("image_done")
            self._image_dialog = ImageDialog(result)
            self._image_dialog.show()

        self._run(self.painter.make_illustration, done, self.pet.state, week_minutes)

    def set_name(self):
        name, ok = QInputDialog.getText(self, "設定名字", "貓要怎麼叫你？",
                                        text=self.pet.user_name)
        if ok:
            self.pet.user_name = name.strip()[:20]
            if self.pet.user_name:
                self.sounds.play("meow")
                self.say(f"{self.pet.user_name}，我記住了喵！", "purr")

    def save(self):
        self._since_save = 0.0
        storage.save_json(config.SAVE_FILE, self.pet.to_dict())

    def wait_workers(self, timeout_ms: int = 3000):
        """結束程式前，等還在跑的背景工作做完，避免「QThread 還在執行就被銷毀」。

        不用 terminate()（強制中止可能弄壞資料）；等不到就放棄，由程式結束時清理。
        """
        deadline = time.monotonic() + timeout_ms / 1000
        for worker in list(self._workers):
            remaining = int((deadline - time.monotonic()) * 1000)
            if remaining <= 0:
                break
            worker.wait(remaining)

    def quit(self):
        self.save()
        self.wait_workers()
        QApplication.quit()

    # ================= 滑鼠操作 =================
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_pos = event.globalPosition().toPoint()
            self._window_start = self.pos()
            self._dragging = False
            self.rub.reset()

    def mouseMoveEvent(self, event):
        if self._press_pos is None:
            # 沒按鍵：游標在貓身上來回移動就是摸貓
            point = event.globalPosition().toPoint()
            over_cat = self.sprite.rect().contains(self.sprite.mapFromGlobal(point))
            if not over_cat:
                self.rub.reset()
            elif self.current_animation() != "eat" and self.rub.feed(point.x(), time.monotonic()):
                self.pet_head()
            return
        delta: QPoint = event.globalPosition().toPoint() - self._press_pos
        # 移動超過幾個像素才算拖曳，否則當作點擊
        if self._dragging or delta.manhattanLength() > 4:
            if not self._dragging:          # 剛被拎起來時叫一聲
                self._dragging = True
                self.sounds.play("meow")
                self._say_line("drag")
            self.move(self._window_start + delta)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._press_pos is not None:
            if not self._dragging:
                self.open_chat()
            self._press_pos = None
            self._dragging = False

    def leaveEvent(self, event):
        self.rub.reset()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        needs = self.pet.needs
        status = QAction(f"飽足 {needs.fullness:.0f}　心情 {needs.mood:.0f}　"
                         f"精力 {needs.energy:.0f}", menu)
        status.setEnabled(False)
        menu.addAction(status)
        menu.addSeparator()
        menu.addAction("跟貓聊天", self.open_chat)
        if self.pet.pomodoro.phase == pomo.PHASE_IDLE:
            menu.addAction("開始番茄鐘（25 分鐘）", lambda: self.start_pomodoro(25))
            menu.addAction("開始番茄鐘（50 分鐘）", lambda: self.start_pomodoro(50))
        else:
            menu.addAction("停止番茄鐘", self.stop_pomodoro)
        menu.addSeparator()
        menu.addAction("餵食", self.feed)
        menu.addAction("摸頭", self.pet_head)
        menu.addSeparator()
        menu.addAction("出一題複習題", self.ask_quiz)
        menu.addAction("重新讀取筆記", self.rebuild_index)
        menu.addAction("讀書統計", self.show_stats)
        menu.addAction("畫一張本週插圖", self.draw_illustration)
        menu.addAction("設定名字", self.set_name)
        sound = menu.addAction("音效")
        sound.setCheckable(True)
        sound.setChecked(self.sounds.enabled)
        sound.toggled.connect(self.toggle_sound)
        menu.addSeparator()
        menu.addAction("結束", self.quit)
        menu.exec(event.globalPos())
