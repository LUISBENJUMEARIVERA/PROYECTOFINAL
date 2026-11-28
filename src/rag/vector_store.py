"""Base de conocimiento corporativa (Tecnoquímicas S.A.) con LangChain VectorStore."""

import hashlib
import math
import re
from typing import List
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.config import settings


class LocalDeterministicEmbeddings(Embeddings):
    """Embeddings deterministas basados en hashing de n-gramas para modo offline/local."""

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def _embed(self, text: str) -> List[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-záéíóúñ0-9]+", text.lower())
        if not tokens:
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:2], "big") % self.dim
            sign = 1.0 if digest[2] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed(text)


def _select_embeddings() -> Embeddings:
    if settings.openai_api_key:
        try:
            from langchain_openai import OpenAIEmbeddings
            return OpenAIEmbeddings(api_key=settings.openai_api_key)
        except Exception:
            pass
    return LocalDeterministicEmbeddings(dim=256)


class CorporateKnowledgeBase:
    def __init__(self) -> None:
        self.embeddings = _select_embeddings()
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=700,
            chunk_overlap=120,
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        self.vector_store = InMemoryVectorStore(embedding=self.embeddings)
        self.chunk_count = 0
        self._load()

    def _load(self) -> None:
        if not settings.knowledge_base_path.exists():
            return
        raw_text = settings.knowledge_base_path.read_text(encoding="utf-8")
        docs = [Document(page_content=raw_text, metadata={"source": "Tecnoquimicas_Auditada_M1"})]
        chunks = self.splitter.split_documents(docs)
        if chunks:
            self.vector_store.add_documents(chunks)
            self.chunk_count = len(chunks)

    def search(self, query: str, k: int = 4) -> list[Document]:
        if self.chunk_count == 0:
            return []
        return self.vector_store.similarity_search(query, k=k)


knowledge_base = CorporateKnowledgeBase()
