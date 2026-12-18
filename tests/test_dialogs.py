"""聊天視窗與對話泡泡的測試（不開真的視窗）。"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPixmap

from miaoban.ui import theme
from miaoban.ui.dialogs import ChatDialog


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def bubbles(dialog, name):
    return [label.text() for label in dialog.findChildren(QtWidgets.QLabel, name)]


def test_messages_go_to_the_right_side(app):
    dialog = ChatDialog()
    dialog.add_line("你", "什麼是 RAG？")
    dialog.add_line("喵伴", "先找筆記再回答喵！", "出處：第09週_RAG.md 第 1 段")
    assert bubbles(dialog, "userBubble") == ["什麼是 RAG？"]
    assert bubbles(dialog, "catBubble") == ["先找筆記再回答喵！"]
    assert bubbles(dialog, "note") == ["出處：第09週_RAG.md 第 1 段"]


def test_user_text_is_shown_as_plain_text(app):
    dialog = ChatDialog()
    dialog.add_line("你", "<b>粗體</b>")
    label = dialog.findChild(QtWidgets.QLabel, "userBubble")
    assert label.textFormat() == Qt.PlainText          # 不會被當成 HTML


def test_typing_line_shows_while_waiting(app):
    dialog = ChatDialog()
    dialog.set_waiting(True)
    assert bubbles(dialog, "typing") == ["喵伴正在想…"]
    assert not dialog.input.isEnabled()
    dialog.add_line("喵伴", "好喵")
    dialog.set_waiting(False)
    assert bubbles(dialog, "typing") == []
    assert dialog.input.isEnabled()


def test_long_messages_wrap_at_the_bubble_width(app):
    dialog = ChatDialog()
    dialog.add_line("喵伴", "很長的一句話" * 20)
    dialog.add_line("你", "短")
    long_label = dialog.findChild(QtWidgets.QLabel, "catBubble")
    short_label = dialog.findChild(QtWidgets.QLabel, "userBubble")
    assert long_label.width() == ChatDialog.BUBBLE_WIDTH
    assert short_label.width() < ChatDialog.BUBBLE_WIDTH


def test_circle_badge_is_round(app):
    picture = QPixmap(100, 100)
    picture.fill(QColor("orange"))
    badge = theme.circle_badge(picture, 30).toImage()
    middle = badge.width() // 2
    assert badge.pixelColor(middle, middle).alpha() == 255      # 圓的中間有畫
    assert badge.pixelColor(1, 1).alpha() == 0                  # 四個角是透明的（裁成圓形）


def test_speech_bubble_has_a_tail_below_the_box(app):
    bubble = theme.SpeechBubble("喵")
    bubble.resize(200, 80)
    path = bubble.bubble_path()
    box_bottom = 80 - (theme.SpeechBubble.TAIL + 5)
    assert path.contains(QPointF(100, 40))                    # 泡泡中間
    assert path.contains(QPointF(100, box_bottom + 4))        # 底部中間往下：尖角
    assert not path.contains(QPointF(20, box_bottom + 4))     # 底部旁邊沒有東西
