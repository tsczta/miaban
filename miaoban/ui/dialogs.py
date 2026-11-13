"""對話框：聊天、複習題、讀書統計、插圖視窗，以及在背景執行工作的 Worker。"""
import html

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTextBrowser, QVBoxLayout)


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
    """跟貓聊天的視窗。使用者送出文字時發出 message_sent 訊號，由主視窗交給 AI。"""
    message_sent = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("跟喵伴聊天")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.resize(380, 420)

        self.history = QTextBrowser()
        self.input = QLineEdit()
        self.input.setPlaceholderText("跟貓說話，例如：幫我讀 30 分鐘、什麼是 RAG？")
        self.input.setMaxLength(300)
        self.send_button = QPushButton("送出")
        notice = QLabel("提醒：你輸入的話和檢索到的少量筆記段落會傳送給 AI 服務，請不要輸入個人資料。")
        notice.setWordWrap(True)
        notice.setStyleSheet("color: gray; font-size: 11px;")

        row = QHBoxLayout()
        row.addWidget(self.input)
        row.addWidget(self.send_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.history)
        layout.addLayout(row)
        layout.addWidget(notice)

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
        """等 AI 回覆時先鎖住輸入，避免同時送出兩個問題。"""
        self.input.setEnabled(not waiting)
        self.send_button.setEnabled(not waiting)
        self.send_button.setText("思考中…" if waiting else "送出")
        if not waiting:
            self.input.setFocus()

    def add_line(self, speaker: str, text: str, note: str = ""):
        # html.escape：把 < > 等符號轉掉，文字才不會被當成 HTML 標籤
        line = f"<b>{html.escape(speaker)}：</b>{html.escape(text)}"
        if note:
            line += f"<br><span style='color:gray;font-size:11px'>{html.escape(note)}</span>"
        self.history.append(line)


class QuizDialog(QDialog):
    """複習題：一題四個選項，作答後顯示正確答案與出處。"""
    answered = Signal(bool)

    def __init__(self, quiz: dict, parent=None):
        super().__init__(parent)
        self.quiz = quiz
        self.setWindowTitle("喵伴的複習題")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)
        question = QLabel(quiz["question"])
        question.setWordWrap(True)
        question.setStyleSheet("font-size: 15px; font-weight: bold;")
        layout.addWidget(question)

        self.buttons = []
        for index, option in enumerate(quiz["options"]):
            button = QPushButton(f"{'ABCD'[index]}. {option}")
            button.setStyleSheet("text-align: left; padding: 6px;")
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
