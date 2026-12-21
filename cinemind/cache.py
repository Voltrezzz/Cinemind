"""Per-process fitted catalog model cache, invalidated by committed imports."""
from threading import Lock

from .recommendation import Recommender


class CatalogModelCache:
    def __init__(self, db):
        self.db = db
        self._lock = Lock()
        self._revision = None
        self._models = {}

    def get(self, source="auto", movie_id=None):
        # Keep the revision check, load and fit under one lock so concurrent
        # requests cannot stampede or replace a newer cache with an older one.
        with self._lock:
            revision, resolved = self.db.revision_and_source(source, movie_id)
            if revision != self._revision:
                self._models.clear()
                self._revision = revision
            if resolved is None:
                return None
            if resolved not in self._models:
                self._models[resolved] = Recommender(self.db.semantic_movies(resolved))
            return self._models[resolved]
