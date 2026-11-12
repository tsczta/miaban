"""喵伴：生成式 AI 讀書陪伴貓咪桌寵 —— 程式進入點。

執行方式：python main.py

AI 使用聲明：本專案使用生成式 AI（Claude）協助規劃架構與撰寫程式碼，
詳細說明見 README.md 的「生成式 AI 使用聲明」。
"""
import sys

from PySide6.QtWidgets import QApplication

from miaoban import config, storage
from miaoban.agent import CatAgent
from miaoban.llm_client import LLMClient
from miaoban.pet import Pet
from miaoban.rag import NotesRAG
from miaoban.tools import ToolContext
from miaoban.ui.pet_window import PetWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)   # 關掉聊天視窗時，貓不要跟著結束

    # 1. 建立貓，讀入上次的存檔（會補算關閉期間的數值變化）
    pet = Pet()
    pet.load_dict(storage.load_json(config.SAVE_FILE))

    # 2. 準備 AI：語言模型、筆記檢索、工具
    rag = NotesRAG()
    tool_ctx = ToolContext(pet=pet, search_notes=rag.search)
    agent = CatAgent(LLMClient(), pet, tool_ctx)

    # 3. 顯示桌寵
    window = PetWindow(pet, agent, rag)
    window.show()
    app.aboutToQuit.connect(window.save)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
