"""RAG（檢索增強生成）：讓貓根據使用者的讀書筆記回答（第 9 週，用 LangChain 實作）。

流程：
1. 建立索引：讀取 notes 資料夾 → 切成小段 → 用嵌入模型把每段轉成向量 → 存進 Chroma
2. 查詢：把問題也轉成向量 → 找出最相近的幾段 → 相似度太低就當作找不到

向量資料庫存在本機的 data/chroma，筆記檔案不會上傳。
只有被檢索到的那幾段文字，會在回答時傳給 AI 服務。
"""
import json
import random
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import config

SUPPORTED_SUFFIXES = [".md", ".txt", ".pdf"]
COLLECTION_NAME = "notes"


@dataclass
class Chunk:
    id: int        # 段落編號（整個筆記庫中唯一），AI 引用出處時用這個編號
    source: str    # 給人看的出處，例如「第五週筆記.md 第 3 段」
    text: str
    score: float = 0.0   # 與問題的相似度，0–1，越高越相關


def default_embeddings():
    """本機的多語言嵌入模型（第一次使用會自動下載，約 200 MB）。"""
    from langchain_community.embeddings.fastembed import FastEmbedEmbeddings
    return FastEmbedEmbeddings(model_name=config.EMBEDDING_MODEL)


class NotesRAG:
    def __init__(self, notes_dir: Path = config.NOTES_DIR,
                 chroma_dir: Path = config.CHROMA_DIR,
                 embeddings=None,
                 chunk_size: int = config.CHUNK_SIZE,
                 chunk_overlap: int = config.CHUNK_OVERLAP,
                 min_relevance: float = config.MIN_RELEVANCE):
        self.notes_dir = Path(notes_dir)
        self.chroma_dir = Path(chroma_dir)
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_relevance = min_relevance
        self._embeddings = embeddings
        self._store = None
        # 建索引和查詢可能在不同執行緒同時發生，用鎖確保一次只做一件事
        self._lock = threading.RLock()

    # ---- 內部工具 ----
    def _get_store(self):
        """第一次用到時才載入嵌入模型和資料庫（載入比較慢，不要拖慢程式啟動）。"""
        if self._store is None:
            from langchain_chroma import Chroma
            if self._embeddings is None:
                self._embeddings = default_embeddings()
            self.chroma_dir.mkdir(parents=True, exist_ok=True)
            self._store = Chroma(
                collection_name=COLLECTION_NAME,
                embedding_function=self._embeddings,
                persist_directory=str(self.chroma_dir),
                collection_metadata={"hnsw:space": "cosine"},  # 用餘弦相似度比較向量
            )
        return self._store

    def _note_files(self) -> list[Path]:
        if not self.notes_dir.is_dir():
            return []
        return sorted(p for p in self.notes_dir.rglob("*")
                      if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES)

    def _fingerprint(self) -> dict:
        """記下每個筆記檔的大小和修改時間，用來判斷筆記有沒有變動。"""
        files = {str(p.relative_to(self.notes_dir)): [p.stat().st_size, int(p.stat().st_mtime)]
                 for p in self._note_files()}
        return {"files": files, "chunk_size": self.chunk_size,
                "chunk_overlap": self.chunk_overlap}

    def _read_file(self, path: Path) -> str:
        """用 LangChain 的文件載入器讀檔。"""
        from langchain_community.document_loaders import PyPDFLoader, TextLoader
        if path.suffix.lower() == ".pdf":
            docs = PyPDFLoader(str(path)).load()
        else:
            docs = TextLoader(str(path), encoding="utf-8").load()
        return "\n".join(d.page_content for d in docs)

    # ---- 建立索引 ----
    def _build_index_unlocked(self, force: bool = False) -> int:
        """建立（或更新）索引，回傳總段落數。筆記沒有變動就不重建。"""
        from langchain_text_splitters import RecursiveCharacterTextSplitter

        manifest_path = self.chroma_dir / "manifest.json"
        fingerprint = self._fingerprint()
        store = self._get_store()
        if not force and manifest_path.exists():
            try:
                old = json.loads(manifest_path.read_text(encoding="utf-8"))
            except ValueError:
                old = None
            if old == fingerprint:
                return len(store.get()["ids"])

        # 筆記有變動：清空舊資料後全部重建
        old_ids = store.get()["ids"]
        if old_ids:
            store.delete(ids=old_ids)

        # 優先在段落、句子的結尾切開，段落才不會斷在句子中間
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size, chunk_overlap=self.chunk_overlap,
            separators=["\n\n", "\n", "。", "！", "？", "；", " ", ""])

        texts, metadatas, ids = [], [], []
        for path in self._note_files():
            try:
                content = self._read_file(path)
            except Exception:
                continue  # 讀不了的檔案（例如編碼不對、PDF 損壞）就跳過
            name = str(path.relative_to(self.notes_dir)).replace("\\", "/")
            pieces = [p.strip() for p in splitter.split_text(content) if p.strip()]
            for para, piece in enumerate(pieces, start=1):
                chunk_id = len(texts) + 1
                texts.append(piece)
                metadatas.append({"id": chunk_id, "source": f"{name} 第 {para} 段"})
                ids.append(str(chunk_id))
        if texts:
            store.add_texts(texts=texts, metadatas=metadatas, ids=ids)

        manifest_path.write_text(json.dumps(fingerprint, ensure_ascii=False), encoding="utf-8")
        return len(texts)

    # ---- 查詢 ----
    def _search_unlocked(self, query: str, k: int = config.TOP_K) -> list[Chunk]:
        """找出和問題最相近的 k 段；相似度低於門檻的不算。可能回傳空清單。"""
        store = self._get_store()
        if not store.get(limit=1)["ids"]:
            return []
        results = store.similarity_search_with_relevance_scores(query, k=k)
        chunks = []
        for doc, score in results:
            if score >= self.min_relevance:
                chunks.append(Chunk(id=int(doc.metadata["id"]), source=doc.metadata["source"],
                                    text=doc.page_content, score=float(score)))
        return chunks

    def _random_chunk_unlocked(self, rng: random.Random, min_chars: int = 40) -> Optional[Chunk]:
        """隨機挑一段夠長的筆記，用來出複習題。"""
        data = self._get_store().get()
        candidates = [
            Chunk(id=int(meta["id"]), source=meta["source"], text=text)
            for text, meta in zip(data["documents"], data["metadatas"])
            if len(text) >= min_chars
        ]
        return rng.choice(candidates) if candidates else None

    # ---- 加鎖的公開版本（外面的程式都呼叫這三個）----
    def build_index(self, force: bool = False) -> int:
        with self._lock:
            return self._build_index_unlocked(force)

    def search(self, query: str, k: int = config.TOP_K) -> list[Chunk]:
        with self._lock:
            return self._search_unlocked(query, k)

    def random_chunk(self, rng: random.Random, min_chars: int = 40) -> Optional[Chunk]:
        with self._lock:
            return self._random_chunk_unlocked(rng, min_chars)
