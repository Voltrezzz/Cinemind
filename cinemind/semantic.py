"""Semantic query retrieval using sentence embeddings and exact cosine search."""
from math import isfinite, sqrt
from threading import Lock

from .models import Movie


MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
SEMANTIC_METHOD = "minilm-faiss-cosine-v1"


class SemanticUnavailable(RuntimeError):
    """The optional inference stack cannot be loaded."""


def movie_document(movie: Movie) -> str:
    return f"{movie.title}. Genres: {', '.join(movie.genres)}. Plot: {movie.overview}"


def normalize(vector) -> list[float]:
    values = [float(v) for v in vector]
    if not values or not all(isfinite(v) for v in values):
        raise ValueError("Invalid embedding")
    norm = sqrt(sum(v * v for v in values))
    if not norm or not isfinite(norm):
        raise ValueError("Embedding has invalid norm")
    return [v / norm for v in values]


class ExactIndex:
    """Small reference index used to test ranking without native ML dependencies."""
    def __init__(self, vectors):
        self.vectors = [normalize(v) for v in vectors]
        if not self.vectors or len({len(v) for v in self.vectors}) != 1:
            raise ValueError("Index vectors must have a consistent dimension")

    def search(self, query, limit):
        query = normalize(query)
        if len(query) != len(self.vectors[0]):
            raise ValueError("Query embedding dimension differs from index")
        ranked = [(i, sum(a * b for a, b in zip(query, vector)))
                  for i, vector in enumerate(self.vectors)]
        return sorted(ranked, key=lambda pair: (-pair[1], pair[0]))[:limit]


class FaissIndex:
    """IndexFlatIP performs exact inner-product retrieval on normalized vectors."""
    def __init__(self, vectors):
        import faiss
        import numpy as np
        self.np = np
        matrix = np.ascontiguousarray([normalize(v) for v in vectors], dtype=np.float32)
        self.index = faiss.IndexFlatIP(matrix.shape[1])
        self.index.add(matrix)

    def search(self, query, limit):
        vector = self.np.ascontiguousarray([normalize(query)], dtype=self.np.float32)
        if vector.shape[1] != self.index.d:
            raise ValueError("Query embedding dimension differs from index")
        scores, indices = self.index.search(vector, min(limit, self.index.ntotal))
        return [(int(i), float(score)) for i, score in zip(indices[0], scores[0]) if i >= 0]


class SentenceEncoder:
    def __init__(self):
        try:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(MODEL_ID, device="cpu", trust_remote_code=False)
        except Exception as exc:
            raise SemanticUnavailable(
                "Semantic model unavailable. Install the semantic extra and allow the model download."
            ) from exc

    def encode(self, documents):
        return self.model.encode(documents, batch_size=32, normalize_embeddings=True,
                                 show_progress_bar=False, convert_to_numpy=True)


class SemanticSearch:
    def __init__(self, encoder_factory=SentenceEncoder, index_factory=FaissIndex):
        self.encoder_factory = encoder_factory
        self.index_factory = index_factory
        self.encoder = None
        self.indexes = {}
        self.lock = Lock()

    def search(self, movies: list[Movie], query: str, limit: int = 10) -> list[dict]:
        query = query.strip()
        if not query or len(query) > 500 or not 1 <= limit <= 50:
            raise ValueError("Use a query of 1–500 characters and a limit of 1–50")
        if not movies:
            return []
        if len({m.source for m in movies}) != 1:
            raise ValueError("Search one catalog source at a time")
        movies = sorted(movies, key=lambda movie: movie.id)
        if len({m.id for m in movies}) != len(movies):
            raise ValueError("Movie IDs must be unique")
        fingerprint = tuple((m.id, movie_document(m)) for m in movies)
        source = movies[0].source
        with self.lock:
            try:
                if self.encoder is None:
                    self.encoder = self.encoder_factory()
                previous = self.indexes.get(source)
                if previous is None or previous[0] != fingerprint:
                    vectors = self.encoder.encode([text for _, text in fingerprint])
                    if len(vectors) != len(movies):
                        raise ValueError("Encoder returned the wrong number of vectors")
                    self.indexes[source] = (fingerprint, self.index_factory(vectors))
                index = self.indexes[source][1]
                query_vectors = self.encoder.encode([query])
                ranked = index.search(query_vectors[0], min(limit, len(movies)))
            except (ImportError, OSError, RuntimeError) as exc:
                if isinstance(exc, SemanticUnavailable):
                    raise
                raise SemanticUnavailable("Semantic inference or vector index is unavailable.") from exc
        return [{"movie": movies[position].as_dict(),
                 "similarity": round(max(-1.0, min(1.0, score)), 6)}
                for position, score in ranked]
