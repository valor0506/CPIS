"""Vector storage implementation for CPIS.

Interfaces with ChromaDB to persist document chunks, generate text embeddings,
and perform semantic similarity searches.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb

from src.core.config.config import get_settings
from src.core.exceptions.exceptions import IngestionException
from src.core.logger.logger import setup_logger
from src.models.schemas.schemas import DocumentChunk

logger = setup_logger("vector_store")


class EmbeddingsProvider:
    """Wrapper to provide embeddings using local sentence-transformers or Google Gemini API."""

    def __init__(
        self,
        gemini_api_key: Optional[str] = None,
        embedding_model: str = "gemini-embedding-001",
        provider: str = "local",
    ) -> None:
        """Initialize the embeddings provider.

        Defaults to local sentence-transformers (384-dim) so adding GEMINI_API_KEY
        for LLM calls never causes ChromaDB dimension mismatches. Set
        provider="gemini" (with a valid gemini_api_key) to use Gemini embeddings.
        """
        self.provider = (provider or "local").lower()
        self.gemini_api_key = gemini_api_key
        self.embedding_model = embedding_model
        self._local_model = None
        self._genai_client = None

        if self.provider == "gemini" and self.gemini_api_key:
            logger.info(f"Using Google GenAI Embeddings ({self.embedding_model})...")
            from google import genai

            self._genai_client = genai.Client(api_key=self.gemini_api_key)
        else:
            if self.provider == "gemini" and not self.gemini_api_key:
                logger.warning("EMBEDDING_PROVIDER=gemini set without GEMINI_API_KEY; falling back to local.")
            logger.info("Initializing local SentenceTransformer (all-MiniLM-L6-v2)...")
            from sentence_transformers import SentenceTransformer

            try:
                self._local_model = SentenceTransformer("all-MiniLM-L6-v2", local_files_only=True)
            except Exception:
                self._local_model = SentenceTransformer("all-MiniLM-L6-v2")

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for a list of document texts."""
        if not texts:
            return []

        if self._genai_client is not None:
            try:
                from google.genai import types

                response = self._genai_client.models.embed_content(
                    model=self.embedding_model,
                    contents=texts,
                    config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
                )
                return [list(emb.values) for emb in response.embeddings]
            except Exception as e:
                raise IngestionException(f"Failed to generate Gemini embeddings: {str(e)}", original_exception=e)
        else:
            try:
                embeddings = self._local_model.encode(texts)
                return [emb.tolist() for emb in embeddings]
            except Exception as e:
                raise IngestionException(
                    f"Failed to generate local SentenceTransformer embeddings: {str(e)}", original_exception=e
                )

    def embed_query(self, text: str) -> List[float]:
        """Generate embedding for a single query text."""
        if self._genai_client is not None:
            try:
                from google.genai import types

                response = self._genai_client.models.embed_content(
                    model=self.embedding_model,
                    contents=text,
                    config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY"),
                )
                return list(response.embeddings[0].values)
            except Exception as e:
                raise IngestionException(f"Failed to generate Gemini query embedding: {str(e)}", original_exception=e)
        else:
            try:
                embedding = self._local_model.encode(text)
                return embedding.tolist()
            except Exception as e:
                raise IngestionException(
                    f"Failed to generate local SentenceTransformer query embedding: {str(e)}", original_exception=e
                )


class BaseVectorStore(ABC):
    """Abstract Base Class for CPIS Vector Stores."""

    @abstractmethod
    def add_chunks(self, chunks: List[DocumentChunk]) -> None:
        """Embed and persist list of document chunks into the store."""
        pass

    @abstractmethod
    def similarity_search(self, query: str, k: int = 4) -> List[DocumentChunk]:
        """Query the vector store for semantic matches."""
        pass

    @abstractmethod
    def delete_document(self, sha256: str) -> None:
        """Delete all database records associated with the original document hash."""
        pass


class ChromaVectorStore(BaseVectorStore):
    """Concrete implementation of BaseVectorStore utilizing ChromaDB."""

    def __init__(self, collection_name: str = "cpis_documents", settings=None) -> None:
        """Initialize ChromaClient and connect to/create the target collection."""
        self.settings = settings or get_settings()
        db_path = self.settings.VECTOR_DB_PATH

        # Ensure parent folder for persistent storage exists
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(path=db_path)
        self.embeddings_provider = EmbeddingsProvider(
            gemini_api_key=self.settings.GEMINI_API_KEY,
            embedding_model=self.settings.GEMINI_EMBEDDING_MODEL,
            provider=getattr(self.settings, "EMBEDDING_PROVIDER", "local"),
        )
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(f"Connected to ChromaDB collection '{collection_name}' at path '{db_path}'")

    def add_chunks(self, chunks: List[DocumentChunk]) -> None:
        """Embed and upsert chunks into the Chroma collection."""
        if not chunks:
            logger.warning("No chunks provided to store.")
            return

        ids = [c.id for c in chunks]
        texts = [c.text for c in chunks]
        metadatas = [c.metadata for c in chunks]

        # Generate embeddings
        embeddings = self.embeddings_provider.embed_documents(texts)

        try:
            self.collection.add(
                ids=ids,
                documents=texts,
                metadatas=metadatas,
                embeddings=embeddings,
            )
            logger.info(f"Successfully added {len(chunks)} chunks to vector store.")
        except Exception as e:
            raise IngestionException(f"ChromaDB insert failed: {str(e)}", original_exception=e)

    def similarity_search(self, query: str, k: int = 4) -> List[DocumentChunk]:
        """Find top k document chunks matching the query string semantically."""
        matches = self.similarity_search_with_scores(query=query, k=k)
        return [
            DocumentChunk(
                id=match["id"],
                text=match["text"],
                metadata=match["metadata"],
            )
            for match in matches
        ]

    def similarity_search_with_scores(
        self,
        query: str,
        k: int = 4,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Find top k matching chunks along with vector distances and similarity scores."""
        if not query.strip() or k <= 0:
            return []

        try:
            count = self.collection.count()
            if count == 0:
                return []

            n_results = min(k, count)
            query_embedding = self.embeddings_provider.embed_query(query)
            query_kwargs: Dict[str, Any] = {
                "query_embeddings": [query_embedding],
                "n_results": n_results,
                "include": ["documents", "metadatas", "distances"],
            }
            if where:
                query_kwargs["where"] = where

            results = self.collection.query(**query_kwargs)
            matches: List[Dict[str, Any]] = []

            if results and results.get("ids") and len(results["ids"][0]) > 0:
                ids = results["ids"][0]
                documents = results["documents"][0]
                metadatas = results["metadatas"][0]
                distances = (results.get("distances") or [[]])[0]

                for idx in range(len(ids)):
                    distance = float(distances[idx]) if idx < len(distances) else None
                    score = round(max(0.0, 1.0 - distance), 4) if distance is not None else None
                    matches.append(
                        {
                            "id": ids[idx],
                            "text": documents[idx],
                            "metadata": metadatas[idx] or {},
                            "distance": distance,
                            "score": score,
                        }
                    )

            return matches
        except IngestionException:
            raise
        except Exception as e:
            raise IngestionException(f"ChromaDB query failed: {str(e)}", original_exception=e)

    def get_document_chunks(self, sha256: str) -> List[DocumentChunk]:
        """Retrieve all stored chunks for a document SHA-256 ordered by chunk_index."""
        if not sha256:
            return []

        try:
            results = self.collection.get(
                where={"sha256": sha256},
                include=["documents", "metadatas"],
            )
            ids = results.get("ids") or []
            documents = results.get("documents") or []
            metadatas = results.get("metadatas") or []

            chunks = [
                DocumentChunk(
                    id=ids[idx],
                    text=documents[idx],
                    metadata=metadatas[idx] or {},
                )
                for idx in range(len(ids))
            ]
            chunks.sort(key=lambda c: int(c.metadata.get("chunk_index", 0)))
            return chunks
        except Exception as e:
            raise IngestionException(f"ChromaDB fetch failed: {str(e)}", original_exception=e)

    def delete_document(self, sha256: str) -> None:
        """Remove all chunks tagged with the given original file hash."""
        if not sha256:
            return

        try:
            # Chroma supports dictionary-based where conditions on metadata
            self.collection.delete(where={"sha256": sha256})
            logger.info(f"Deleted all database chunks with SHA-256: {sha256}")
        except Exception as e:
            raise IngestionException(f"ChromaDB deletion failed: {str(e)}", original_exception=e)
