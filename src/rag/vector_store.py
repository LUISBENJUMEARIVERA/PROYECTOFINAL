"""Base de conocimiento corporativa (Tecnoquímicas S.A.) con componentes nativos de LangChain.

Pipeline:
  1. `data/knowledge_base.txt` (texto limpio del web scraping del Módulo 1) se separa
     por secciones `=== SECCIÓN: … | FUENTE: … ===`, guardando la URL como metadato.
  2. `RecursiveCharacterTextSplitter` parte cada sección en fragmentos con solapamiento.
  3. Los fragmentos se vectorizan con `GoogleGenerativeAIEmbeddings` (Gemini) y se guardan
     en un `InMemoryVectorStore` de `langchain_core.vectorstores`.
  4. Los vectores se cachean en disco para no pagar ni esperar embeddings en cada arranque.

Si no hay API key de Google (o falla la red), se usan embeddings locales deterministas
para que el sistema arranque igual, y se avisa en la terminal.
"""

import hashlib
import json
import math
import re
from typing import List

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.config import settings

_SECTION_RE = re.compile(r"^=== SECCIÓN: (?P<title>.+?) \| FUENTE: (?P<url>\S+) ===$", re.MULTILINE)


class LocalDeterministicEmbeddings(Embeddings):
    """Embeddings de respaldo (hashing de tokens). Solo para modo sin conexión."""

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def _embed(self, text: str) -> List[float]:
        vec = [0.0] * self.dim
        for tok in re.findall(r"[a-záéíóúñü0-9]+", text.lower()):
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:2], "big") % self.dim
            vec[idx] += 1.0 if digest[2] % 2 == 0 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed(text)


class CachedEmbeddings(Embeddings):
    """Envuelve un modelo de embeddings y cachea en disco los vectores de documentos."""

    def __init__(self, inner: Embeddings, cache_name: str) -> None:
        self.inner = inner
        self.path = settings.runtime_dir / f"emb_cache_{cache_name}.json"
        try:
            self.cache: dict[str, List[float]] = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self.cache = {}

    @staticmethod
    def _key(text: str) -> str:
        return hashlib.sha1(text.encode("utf-8")).hexdigest()

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        missing = [t for t in texts if self._key(t) not in self.cache]
        if missing:
            for t, v in zip(missing, self.inner.embed_documents(missing)):
                self.cache[self._key(t)] = v
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.cache), encoding="utf-8")
        return [self.cache[self._key(t)] for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self.inner.embed_query(text)


def build_embeddings() -> tuple[Embeddings, str]:
    """Devuelve (embeddings, nombre) priorizando Gemini y cayendo a local si no hay key."""
    if settings.google_key:
        import time

        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        from src.observability import log_warn

        for attempt in range(3):  # tolera cortes de red momentáneos al arrancar
            try:
                emb = GoogleGenerativeAIEmbeddings(model=settings.embeddings_model, google_api_key=settings.google_key)
                emb.embed_query("prueba de conexión")  # falla rápido si la key no sirve
                name = settings.embeddings_model.split("/")[-1]
                return CachedEmbeddings(emb, name), name
            except Exception as exc:  # noqa: BLE001
                if attempt == 2:
                    log_warn(f"Embeddings de Gemini no disponibles ({type(exc).__name__}); uso embeddings locales.")
                else:
                    time.sleep(2 * (attempt + 1))
    return LocalDeterministicEmbeddings(dim=256), "local-hash-256"


def load_sections(raw_text: str) -> list[Document]:
    """Convierte el archivo en un Document por sección, con título y URL de origen."""
    matches = list(_SECTION_RE.finditer(raw_text))
    if not matches:
        return [Document(page_content=raw_text, metadata={"section": "General", "source": "knowledge_base.txt"})]
    docs = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw_text)
        body = raw_text[m.end() : end].strip().strip("=").strip()
        if body:
            docs.append(Document(page_content=body, metadata={"section": m["title"], "source": m["url"]}))
    return docs


class CorporateKnowledgeBase:
    def __init__(self) -> None:
        self.embeddings, self.embeddings_name = build_embeddings()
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
        chunks = self.splitter.split_documents(load_sections(raw_text))
        # El título de la sección dentro del texto mejora la recuperación.
        for c in chunks:
            c.page_content = f"[{c.metadata['section']}] {c.page_content}"
        if chunks:
            self.vector_store.add_documents(chunks)
            self.chunk_count = len(chunks)

    def search(self, query: str, k: int = 4) -> list[Document]:
        if self.chunk_count == 0 or not query.strip():
            return []
        return self.vector_store.similarity_search(query, k=k)

    def search_with_scores(self, query: str, k: int = 4) -> list[tuple[Document, float]]:
        if self.chunk_count == 0 or not query.strip():
            return []
        return self.vector_store.similarity_search_with_score(query, k=k)


knowledge_base = CorporateKnowledgeBase()
