"""對話框：聊天、複習題、讀書統計、插圖視窗，以及在背景執行工作的 Worker。"""
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from . import theme


class Worker(QThread):
    """在另一條執行緒執行比較慢的工作（例如呼叫 AI），畫面才不會卡住。

    做完後用 done 訊號把結果送回主執行緒；工作出錯時結果是 None。
    """
    done = Signal(object)

    def __init__(self, fn, *args):
        super().__init__()
        self._fn = fn
        self._args = args

    def run(self):
        try:
            result = self._fn(*self._args)
        except Exception:
            result = None
        self.done.emit(result)


class ChatDialog(QDialog):
    """跟貓聊天的視窗。使用者送出文字時發出 message_sent 訊號，由主視窗交給 AI。

    畫面像通訊軟體：貓的話在左邊（白色泡泡、前面有貓的頭像），自己的話在右邊（橘色泡泡）。
    """
    message_sent = Signal(str)
    BUBBLE_WIDTH = 250       # 泡泡最寬多少，太長的話會換行

    def __init__(self, parent=None, avatar: QPixmap | None = None):
        """avatar：貓的大頭貼（sprites.portrait()），會裁成圓形放在標題和每則訊息旁邊。"""
        super().__init__(parent)
        self.setWindowTitle("跟喵伴聊天")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.resize(400, 540)
        self.setStyleSheet(theme.CHAT_STYLE)
        self._face = theme.circle_badge(avatar, 30) if avatar is not None else None   # 每則訊息旁的小頭像
        self._typing = None      # 「喵伴正在想…」那一列

        # ---- 上方：貓的大頭貼和名字 ----
        header = QFrame(objectName="header")
        top = QHBoxLayout(header)
        top.setContentsMargins(14, 10, 14, 10)
        if avatar is not None:
            badge = QLabel()
            badge.setPixmap(theme.circle_badge(avatar, 44))
            top.addWidget(badge)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(QLabel("喵伴", objectName="title"))
        names.addWidget(QLabel("陪你讀書的貓・問我筆記、天氣或開番茄鐘", objectName="subtitle"))
        top.addLayout(names, 1)

        # ---- 中間：對話紀錄（可以捲動）----
        box = QWidget(objectName="messages")
        self.messages = QVBoxLayout(box)
        self.messages.setContentsMargins(12, 12, 12, 12)
        self.messages.setSpacing(10)
        self.messages.addStretch(1)      # 訊息都插在這個彈簧前面，所以會從上往下排
        self.scroll = QScrollArea()
        self.scroll.setWidget(box)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # 內容變高（加了新訊息）時自動捲到最下面
        self.scroll.verticalScrollBar().rangeChanged.connect(self.scroll_to_bottom)

        # ---- 下方：輸入框、送出按鈕、隱私提醒 ----
        self.input = QLineEdit(objectName="input")
        self.input.setPlaceholderText("例如：幫我讀 30 分鐘、什麼是 RAG？")
        self.input.setMaxLength(300)
        self.send_button = QPushButton("送出", objectName="send")
        self.send_button.setCursor(Qt.PointingHandCursor)
        bar = QFrame(objectName="inputBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 4, 4, 4)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_button)
        notice = QLabel("提醒：你輸入的話和檢索到的少量筆記段落會傳送給 AI 服務，請不要輸入個人資料。",
                        objectName="notice")
        notice.setWordWrap(True)

        bottom = QVBoxLayout()
        bottom.setContentsMargins(12, 6, 12, 10)
        bottom.setSpacing(6)
        bottom.addWidget(bar)
        bottom.addWidget(notice)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addWidget(self.scroll, 1)
        layout.addLayout(bottom)

        self.send_button.clicked.connect(self._send)
        self.input.returnPressed.connect(self._send)

    def _send(self):
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self.add_line("你", text)
        self.set_waiting(True)
        self.message_sent.emit(text)

    def set_waiting(self, waiting: bool):
        """等 AI 回覆時先鎖住輸入，避免同時送出兩個問題，並顯示「喵伴正在想…」。"""
        self.input.setEnabled(not waiting)
        self.send_button.setEnabled(not waiting)
        self.send_button.setText("…" if waiting else "送出")
        if waiting and self._typing is None:
            self._typing = self._cat_row(QLabel("喵伴正在想…", objectName="typing"))
        elif not waiting:
            if self._typing is not None:         # 拿掉「正在想…」
                self.messages.removeWidget(self._typing)
                self._typing.setParent(None)
                self._typing.deleteLater()
                self._typing = None
            self.input.setFocus()

    def add_line(self, speaker: str, text: str, note: str = ""):
        """加一則訊息。speaker 是「你」就放右邊，其他（喵伴）放左邊；note 是灰色小字（例如出處）。"""
        bubble = self._text_label(text, "userBubble" if speaker == "你" else "catBubble")
        if speaker == "你":
            row = QHBoxLayout()
            row.addStretch(1)
            row.addWidget(bubble)
            self._insert(row)
            return
        column = QVBoxLayout()
        column.setSpacing(3)
        column.addWidget(bubble)
        if note:
            column.addWidget(self._text_label(note, "note"))
        self._cat_row(column)
        if self._typing is not None:             # 「正在想…」永遠留在最下面
            self.messages.removeWidget(self._typing)
            self.messages.insertWidget(self.messages.count() - 1, self._typing)

    def _text_label(self, text: str, name: str) -> QLabel:
        """會自動換行的文字。寬度依文字長度決定：短的話剛好包住文字，長的話最寬 BUBBLE_WIDTH。"""
        label = QLabel(text, self, objectName=name)   # 先掛在視窗底下，才會套到視窗的樣式表（字型）
        label.setTextFormat(Qt.PlainText)        # 只當純文字顯示，輸入 < > 這些符號也不會被當成 HTML
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)   # 可以選取複製
        label.ensurePolished()                   # 先套用樣式表，量到的字寬才是對的
        # 自動換行的 QLabel 預設會縮得很窄，所以自己算寬度：文字寬 + 左右留白
        margins = 30 if name.endswith("Bubble") else 10
        width = label.fontMetrics().horizontalAdvance(text) + margins
        label.setFixedWidth(min(width, self.BUBBLE_WIDTH))
        return label

    def _cat_row(self, content) -> QWidget:
        """貓說的一列：左邊是小頭像，右邊是內容（泡泡，或泡泡加出處）。"""
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        if self._face is not None:
            face = QLabel()
            face.setPixmap(self._face)
            face.setAlignment(Qt.AlignTop)
            row.addWidget(face, 0, Qt.AlignTop)
        if isinstance(content, QWidget):
            row.addWidget(content)
        else:
            row.addLayout(content)
        row.addStretch(1)
        self._insert(row_widget)
        return row_widget

    def _insert(self, item):
        index = self.messages.count() - 1        # 插在最後的彈簧前面
        if isinstance(item, QWidget):
            self.messages.insertWidget(index, item)
        else:
            self.messages.insertLayout(index, item)

    def scroll_to_bottom(self, *args):
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())


class QuizDialog(QDialog):
    """複習題：一題四個選項，作答後顯示正確答案與出處。"""
    answered = Signal(bool)

    def __init__(self, quiz: dict, parent=None):
        super().__init__(parent)
        self.quiz = quiz
        self.setWindowTitle("喵伴的複習題")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setMinimumWidth(360)
        self.setStyleSheet(theme.QUIZ_STYLE)

        layout = QVBoxLayout(self)
        question = QLabel(quiz["question"])
        question.setWordWrap(True)
        question.setStyleSheet("font-size: 15px; font-weight: bold;")
        layout.addWidget(question)

        self.buttons = []
        for index, option in enumerate(quiz["options"]):
            button = QPushButton(f"{'ABCD'[index]}. {option}")
            # index 用預設參數綁住，每個按鈕才會記得自己是第幾個選項
            button.clicked.connect(lambda _checked=False, i=index: self._choose(i))
            layout.addWidget(button)
            self.buttons.append(button)

        self.result = QLabel("")
        self.result.setWordWrap(True)
        layout.addWidget(self.result)

    def _choose(self, index: int):
        correct = index == self.quiz["answer"]
        for button in self.buttons:
            button.setEnabled(False)
        right = "ABCD"[self.quiz["answer"]]
        head = "答對了喵！" if correct else f"答錯了喵，正確答案是 {right}。"
        self.result.setText(f"{head}\n出處：{self.quiz.get('source_text', '')}")
        self.answered.emit(correct)


class StatsDialog(QDialog):
    """顯示最近 7 天的讀書統計圖。"""

    def __init__(self, summary: str, image_path: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("讀書統計")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        layout = QVBoxLayout(self)
        picture = QLabel()
        picture.setPixmap(QPixmap(image_path))
        layout.addWidget(picture)
        text = QLabel(summary)
        text.setWordWrap(True)
        layout.addWidget(text)


class ImageDialog(QDialog):
    """顯示文生圖畫出來的插圖，並標明是 AI 生成、用了什麼提示詞。"""

    def __init__(self, result: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("喵伴的本週插圖")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        layout = QVBoxLayout(self)
        title = QLabel(result["title"])
        title.setStyleSheet("font-size: 15px; font-weight: bold;")
        layout.addWidget(title)
        picture = QLabel()
        picture.setPixmap(QPixmap(result["path"]))
        layout.addWidget(picture)
        note = QLabel(f"這張圖由 AI（Stable Diffusion）在本機生成。\n"
                      f"提示詞：{result['prompt']}\n種子：{result['seed']}\n"
                      f"存檔位置：{result['path']}")
        note.setWordWrap(True)
        note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        note.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(note)
