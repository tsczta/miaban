"""喵伴：生成式 AI 讀書陪伴貓咪桌寵 —— 程式進入點。

執行方式：python main.py

AI 使用聲明：本專案使用生成式 AI（Claude）協助規劃架構與撰寫程式碼，
詳細說明見 README.md 的「生成式 AI 使用聲明」。
"""
import sys

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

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

    # 0. 同一時間只能有一隻貓：用「鎖定檔」當記號，第二次啟動時發現檔案被鎖住就直接結束。
    #    程式結束（包含當掉）後，鎖會自動解開。
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(config.DATA_DIR / "miaoban.lock"))
    if not lock.tryLock(100):              # 最多等 0.1 秒
        QMessageBox.information(None, "喵伴", "喵伴已經在執行了喵！\n（在貓身上按右鍵 →「結束」可以關掉牠）")
        return 0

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
    app.aboutToQuit.connect(window.wait_workers)   # 從別的途徑結束時也等背景工作
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
