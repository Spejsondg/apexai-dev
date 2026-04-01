"""ChromaDB vector store for semantic code search.

Stores code fragments as embeddings, enabling natural language queries
like: "How does VAT calculation work?" or "Where is user authentication handled?"
"""

import logging
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import settings

logger = logging.getLogger(__name__)


class VectorStore:
    """ChromaDB-based semantic code search.

    Stores code snippets with their embeddings for similarity search.
    Enables finding relevant code by natural language description.
    """

    def __init__(self) -> None:
        self._client: chromadb.ClientAPI | None = None
        self._collection: chromadb.Collection | None = None

    async def connect(self) -> None:
        """Initialize ChromaDB client and collection."""
        try:
            self._client = chromadb.HttpClient(
                host=settings.chroma_host,
                port=settings.chroma_port,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            self._collection = self._client.get_or_create_collection(
                name=settings.chroma_collection,
                metadata={"hnsw:space": "cosine"},
            )
            logger.info(
                "Connected to ChromaDB at %s:%d",
                settings.chroma_host,
                settings.chroma_port,
            )
        except Exception as e:
            logger.warning("ChromaDB not available: %s. Using in-memory fallback.", e)
            self._client = chromadb.Client()
            self._collection = self._client.get_or_create_collection(
                name=settings.chroma_collection,
                metadata={"hnsw:space": "cosine"},
            )

    @property
    def is_connected(self) -> bool:
        """Check if vector store is initialized."""
        return self._collection is not None

    async def add_code_fragment(
        self,
        fragment_id: str,
        code: str,
        file_path: str,
        class_name: str = "",
        method_name: str = "",
        description: str = "",
        language: str = "csharp",
    ) -> None:
        """Add a code fragment to the vector store."""
        if not self._collection:
            return

        metadata = {
            "file_path": file_path,
            "class_name": class_name,
            "method_name": method_name,
            "language": language,
        }

        document = f"{description}\n\n{code}" if description else code

        self._collection.upsert(
            ids=[fragment_id],
            documents=[document],
            metadatas=[metadata],
        )

    async def search(
        self,
        query: str,
        n_results: int = 5,
        language: str | None = None,
    ) -> list[dict[str, Any]]:
        """Search for code fragments by natural language query."""
        if not self._collection:
            return []

        where_filter = {"language": language} if language else None

        results = self._collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where_filter,
        )

        fragments = []
        if results and results["documents"]:
            for i, doc in enumerate(results["documents"][0]):
                fragment: dict[str, Any] = {
                    "id": results["ids"][0][i] if results["ids"] else "",
                    "content": doc,
                    "distance": results["distances"][0][i] if results["distances"] else 0.0,
                }
                if results["metadatas"]:
                    fragment["metadata"] = results["metadatas"][0][i]
                fragments.append(fragment)

        return fragments

    async def delete_by_file(self, file_path: str) -> None:
        """Delete all fragments from a specific file (for re-indexing)."""
        if not self._collection:
            return

        self._collection.delete(where={"file_path": file_path})

    async def clear(self) -> None:
        """Clear all stored fragments."""
        if self._client and self._collection:
            self._client.delete_collection(settings.chroma_collection)
            self._collection = self._client.get_or_create_collection(
                name=settings.chroma_collection,
                metadata={"hnsw:space": "cosine"},
            )

    async def get_stats(self) -> dict[str, int]:
        """Get vector store statistics."""
        if not self._collection:
            return {"total_fragments": 0}

        return {"total_fragments": self._collection.count()}
