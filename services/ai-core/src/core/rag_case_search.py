"""
rag_case_search.py - RAG-based Similar Case Search

Uses embedding models via inference abstraction layer and ChromaDB for vector storage
to find similar past deepfake detection cases for improved verdict accuracy.
Supports hybrid inference: Ollama (dev) ↔ vLLM (production) via INFERENCE_ENGINE.
"""

import asyncio
import json
from typing import List, Dict, Any, Optional
from pathlib import Path
from loguru import logger

from core.inference_client import get_inference_provider, get_current_engine

try:
    import chromadb
    CHROMADB_AVAILABLE = True
except ImportError:
    CHROMADB_AVAILABLE = False
    logger.warning("ChromaDB not installed - RAG case search disabled")


class RAGCaseSearch:
    """RAG-based similar case search using embedding model via inference provider."""

    def __init__(self, collection_name: str = "truthlens_cases",
                 embed_model: str = "nomic-embed-text"):
        """
        Initialize RAG case search.

        Args:
            collection_name: ChromaDB collection name
            embed_model: Embedding model name (Ollama or HuggingFace)
        """
        self.collection_name = collection_name
        self.embed_model = embed_model
        self._provider = get_inference_provider()
        self.cases_dir = Path(__file__).parent.parent / "data" / "cases"
        self.cases_dir.mkdir(parents=True, exist_ok=True)
        self._db = None  # Lazy ChromaDB init
        logger.info(f"RAGCaseSearch initialized (model={embed_model}, engine={get_current_engine()})")

    def _get_embedding(self, text: str) -> List[float]:
        """Get embedding from inference provider.

        Args:
            text: Text to embed

        Returns:
            Embedding vector
        """
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Sync fallback when in running event loop
                return self._get_embedding_sync(text)
            return loop.run_until_complete(
                self._provider.embeddings(self.embed_model, text)
            )
        except RuntimeError:
            return self._get_embedding_sync(text)

    def _get_embedding_sync(self, text: str) -> List[float]:
        """Sync fallback for embedding generation."""
        import requests
        engine = get_current_engine()
        if engine == "vllm":
            from core.inference_client import VLLM_BASE_URL
            resp = requests.post(
                f"{VLLM_BASE_URL}/v1/embeddings",
                json={"model": self.embed_model, "input": text},
                headers={"Authorization": "Bearer EMPTY"},
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]
        else:
            from core.inference_client import OLLAMA_BASE_URL
            resp = requests.post(
                f"{OLLAMA_BASE_URL}/api/embeddings",
                json={"model": self.embed_model, "prompt": text},
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json()["embedding"]

    def _get_db(self):
        """Lazy-init ChromaDB collection."""
        if self._db is None:
            if not CHROMADB_AVAILABLE:
                logger.warning("ChromaDB not available")
                return None
            try:
                db_path = str(self.cases_dir / "chromadb")
                client = chromadb.PersistentClient(path=db_path)
                self._db = client.get_or_create_collection(
                    name=self.collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
                logger.info(f"ChromaDB initialized at {db_path}")
            except Exception as e:
                logger.error(f"ChromaDB initialization failed: {e}")
                return None
        return self._db

    def add_case(self, case_id: str, case_summary: str,
                 metadata: Optional[Dict[str, Any]] = None) -> bool:
        """Add a detection case to the database.

        Args:
            case_id: Unique case identifier
            case_summary: Text summary of the case
            metadata: Additional metadata (verdict, confidence, etc.)

        Returns:
            True if successfully added
        """
        db = self._get_db()
        if db is None:
            return False

        try:
            # Ensure metadata values are simple types for ChromaDB
            clean_metadata = {}
            if metadata:
                for k, v in metadata.items():
                    if isinstance(v, (str, int, float, bool)):
                        clean_metadata[k] = v
                    else:
                        clean_metadata[k] = str(v)

            embedding = self._get_embedding(case_summary)
            db.add(
                ids=[case_id],
                embeddings=[embedding],
                documents=[case_summary],
                metadatas=[clean_metadata] if clean_metadata else None,
            )
            logger.info(f"Case added to RAG: {case_id}")
            return True

        except Exception as e:
            logger.warning(f"Failed to add case to RAG: {e}")
            return False

    def search_similar(self, query_summary: str,
                       n_results: int = 5) -> List[Dict[str, Any]]:
        """Search for similar past cases.

        Args:
            query_summary: Text description of the current case
            n_results: Number of results to return

        Returns:
            List of similar cases with id, document, metadata, and distance
        """
        db = self._get_db()
        if db is None:
            return []

        try:
            # Check if collection has any items
            if db.count() == 0:
                return []

            embedding = self._get_embedding(query_summary)
            results = db.query(
                query_embeddings=[embedding],
                n_results=min(n_results, db.count()),
            )

            cases = []
            for i in range(len(results["ids"][0])):
                cases.append({
                    "id": results["ids"][0][i],
                    "doc": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else 0.0,
                })

            logger.info(f"RAG search returned {len(cases)} similar cases")
            return cases

        except Exception as e:
            logger.warning(f"RAG search failed: {e}")
            return []

    def get_case_count(self) -> int:
        """Get the number of cases in the database."""
        db = self._get_db()
        if db is None:
            return 0
        return db.count()

    def clear_cases(self) -> bool:
        """Clear all cases from the database."""
        if not CHROMADB_AVAILABLE:
            return False
        try:
            db_path = str(self.cases_dir / "chromadb")
            client = chromadb.PersistentClient(path=db_path)
            client.delete_collection(self.collection_name)
            self._db = None
            logger.info("RAG case database cleared")
            return True
        except Exception as e:
            logger.warning(f"Failed to clear RAG database: {e}")
            return False


if __name__ == "__main__":
    rag = RAGCaseSearch()
    print(f"Case count: {rag.get_case_count()}")

    # Test add
    rag.add_case(
        "test_001",
        "verdict=FAKE, confidence=0.85, media_type=video, fusion_final=0.72",
        {"verdict": "FAKE", "confidence": 0.85},
    )
    print(f"After add: {rag.get_case_count()}")

    # Test search
    results = rag.search_similar("video deepfake detection high confidence fake")
    for r in results:
        print(f"  - [{r['distance']:.3f}] {r['doc']}")
