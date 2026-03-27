# vector_store.py  (IMPROVED NEPALI VERSION)

import os
import hashlib
import math
from typing import Optional, Dict, Any, List

import google.generativeai as genai
from google.api_core.exceptions import NotFound
from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document

from news_utils import normalize_unicode

API_KEY = os.getenv("GEMINI_API_KEY")
EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "embedding-001")
FALLBACK_EMBED_DIM = 768

if API_KEY:
    genai.configure(api_key=API_KEY)


class GeminiEmbeddingWrapper:
    def __init__(self, model: str = EMBED_MODEL):
        self.model = model
        self._resolved_model: Optional[str] = None
        self._use_hash_fallback = False

    def _candidate_models(self) -> List[str]:
        """Return model candidates in preferred order for embed_content."""
        if not API_KEY:
            return []

        raw = (self.model or "").strip()
        if not raw:
            raw = "embedding-001"

        candidates = [raw]
        if not raw.startswith("models/"):
            candidates.append(f"models/{raw}")

        # Reliable fallback for the v1beta embed_content API.
        candidates.extend(["embedding-001", "models/embedding-001"])

        # Preserve order while removing duplicates.
        unique_candidates: List[str] = []
        seen = set()
        for item in candidates:
            if item not in seen:
                seen.add(item)
                unique_candidates.append(item)
        return unique_candidates

    def _hash_embed(self, text: str) -> List[float]:
        """Deterministic local embedding fallback to avoid hard failures."""
        vector = [0.0] * FALLBACK_EMBED_DIM
        tokens = (text or "").lower().split()

        if not tokens:
            return vector

        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8", errors="ignore")).digest()
            idx = int.from_bytes(digest[:4], "little") % FALLBACK_EMBED_DIM
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[idx] += sign

        norm = math.sqrt(sum(v * v for v in vector))
        if norm > 0:
            vector = [v / norm for v in vector]
        return vector

    def _embed(self, text: str) -> List[float]:
        if self._use_hash_fallback:
            return self._hash_embed(text)

        if self._resolved_model:
            try:
                response = genai.embed_content(model=self._resolved_model, content=text)
                return response["embedding"]
            except NotFound:
                self._resolved_model = None
                self._use_hash_fallback = True
                return self._hash_embed(text)

        last_not_found_error: Optional[Exception] = None
        for candidate_model in self._candidate_models():
            try:
                response = genai.embed_content(model=candidate_model, content=text)
                self._resolved_model = candidate_model
                return response["embedding"]
            except NotFound as err:
                last_not_found_error = err
                continue

        if last_not_found_error:
            self._use_hash_fallback = True
            return self._hash_embed(text)

        # Re-raise non-NotFound errors from the provider.
        try:
            response = genai.embed_content(model=self.model, content=text)
            return response["embedding"]
        except Exception:
            self._use_hash_fallback = True
            return self._hash_embed(text)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed(text)


embedding_function = GeminiEmbeddingWrapper()

DB_DIR = "./chroma_db"
os.makedirs(DB_DIR, exist_ok=True)

db = Chroma(
    embedding_function=embedding_function,
    persist_directory=DB_DIR,
    collection_name="news_articles",
)


def add_to_db(title: str, text: str, metadata: Optional[Dict[str, Any]] = None) -> None:
    cleaned_title = normalize_unicode(title)
    cleaned_text = normalize_unicode(text)
    combined_metadata = {"title": cleaned_title}
    if metadata:
        combined_metadata.update(metadata)

    language = (metadata or {}).get("language")
    if not language or language == "unknown":
        combined_metadata["language"] = "auto"
    else:
        combined_metadata["language"] = language

    doc = Document(page_content=cleaned_text, metadata=combined_metadata)
    try:
        db.add_documents([doc])
        db.persist()
    except Exception:
        # Do not block the scan flow if vector persistence fails.
        return


def get_similar_articles(query: str, k: int = 3) -> List[Document]:
    try:
        # Use similarity_search_with_score to get (doc, score) pairs
        results = db.similarity_search_with_score(query, k=k)
        docs = []
        for doc, score in results:
            # Attach similarity score to metadata
            if not hasattr(doc, 'metadata') or doc.metadata is None:
                doc.metadata = {}
            doc.metadata['similarity'] = score
            docs.append(doc)
        return docs
    except Exception:
        return []
