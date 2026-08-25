from dataclasses import dataclass
from pathlib import Path
import json

import numpy as np

from app.retrieval.embeddings import EmbeddingService
from app.retrieval.ingest import load_knowledge_base


@dataclass
class RetrievedChunk:
    text: str
    filename: str
    heading: str
    score: float
    metadata: dict


class Retriever:
    def __init__(
        self,
        knowledge_base_dir: str = "knowledge-base",
        index_dir: str = "storage",
    ):
        self.knowledge_base_dir = knowledge_base_dir
        self.index_dir = Path(index_dir)

        self.embedding_service = EmbeddingService()

        self.chunks = load_knowledge_base(knowledge_base_dir)
        self.embeddings = None

    def build_index(self):
        """Create and save embeddings for all knowledge-base chunks."""

        texts = [
            f"{chunk.get('title', '')}\n"
            f"{chunk.get('heading', '')}\n"
            f"{chunk['text']}"
            for chunk in self.chunks
        ]

        print(f"Creating embeddings for {len(texts)} chunks...")

        embeddings = self.embedding_service.embed_texts(texts)

        self.embeddings = np.array(embeddings, dtype=np.float32)

        self.index_dir.mkdir(parents=True, exist_ok=True)

        np.save(
            self.index_dir / "embeddings.npy",
            self.embeddings,
        )

        with open(
            self.index_dir / "chunks.json",
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(
                self.chunks,
                file,
                ensure_ascii=False,
                indent=2,
            )

        print(
            f"Saved {len(self.chunks)} chunks and embeddings to {self.index_dir}"
        )

    def load_index(self):
        """Load existing local vector index."""

        embeddings_path = self.index_dir / "embeddings.npy"
        chunks_path = self.index_dir / "chunks.json"

        if not embeddings_path.exists():
            raise FileNotFoundError(
                f"Missing embeddings index: {embeddings_path}"
            )

        if not chunks_path.exists():
            raise FileNotFoundError(
                f"Missing chunk metadata: {chunks_path}"
            )

        self.embeddings = np.load(embeddings_path)

        with open(chunks_path, "r", encoding="utf-8") as file:
            self.chunks = json.load(file)

    @staticmethod
    def cosine_similarity(query_vector, document_vectors):
        """Calculate cosine similarity."""

        query_vector = np.asarray(query_vector, dtype=np.float32)
        document_vectors = np.asarray(document_vectors, dtype=np.float32)

        query_norm = np.linalg.norm(query_vector)

        document_norms = np.linalg.norm(
            document_vectors,
            axis=1,
        )

        return (
            document_vectors @ query_vector
        ) / (
            document_norms * query_norm + 1e-10
        )

    def search(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        """Search using semantic similarity + metadata ranking."""

        if self.embeddings is None:
            self.load_index()

        query_embedding = self.embedding_service.embed_query(query)

        semantic_scores = self.cosine_similarity(
            query_embedding,
            self.embeddings,
        )

        ranked_candidates = []

        for index, semantic_score in enumerate(semantic_scores):

            chunk = self.chunks[index]

            final_score = float(semantic_score)

            # Prefer active documents
            if chunk.get("status") == "active":
                final_score += 0.08

            # Penalize superseded documents
            elif chunk.get("status") == "superseded":
                final_score -= 0.15

            # Prefer official authority
            if chunk.get("policy_authority") == "official":
                final_score += 0.03

            # Strongly penalize internal documents
            if chunk.get("audience") == "internal":
                final_score -= 0.20

            ranked_candidates.append(
                (
                    final_score,
                    float(semantic_score),
                    index,
                )
            )

        ranked_candidates.sort(
            key=lambda item: item[0],
            reverse=True,
        )

        results = []

        for final_score, semantic_score, index in ranked_candidates[:top_k]:

            chunk = self.chunks[index]

            metadata = dict(chunk)
            metadata["semantic_score"] = semantic_score

            results.append(
                RetrievedChunk(
                    text=chunk["text"],
                    filename=chunk["filename"],
                    heading=chunk["heading"],
                    score=final_score,
                    metadata=metadata,
                )
            )

        return results   