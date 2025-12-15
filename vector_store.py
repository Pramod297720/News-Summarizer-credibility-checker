# vector_store.py  (IMPROVED NEPALI VERSION)

import os
from typing import Optional, Dict, Any, List

import google.generativeai as genai
from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document

from news_utils import normalize_unicode

API_KEY = os.getenv("GEMINI_API_KEY")
EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "text-embedding-004")

if not API_KEY:
    raise EnvironmentError("GEMINI_API_KEY is required for embeddings.")

genai.configure(api_key=API_KEY)


class GeminiEmbeddingWrapper:
    def __init__(self, model: str = EMBED_MODEL):
        self.model = model

    def _embed(self, text: str) -> List[float]:
        response = genai.embed_content(model=self.model, content=text)
        return response["embedding"]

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
    db.add_documents([doc])
    db.persist()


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
    except ValueError:
        return []
