"""Per-process fitted catalog model cache, invalidated by committed imports."""
from collections import OrderedDict
from copy import deepcopy
from threading import Lock
from time import monotonic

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


class CatalogResponseCache:
    """Bounded LRU/TTL over public responses only; generation comes from committed DB state.

    No profile IDs, cookies, user ratings or personalized results may enter this cache.
    Holding a single lock also coalesces concurrent misses across worker threads.
    """
    def __init__(self, db, capacity=128, ttl=60, clock=monotonic):
        if capacity < 1 or ttl <= 0:
            raise ValueError("Invalid cache bounds")
        self.db, self.capacity, self.ttl, self.clock = db, capacity, ttl, clock
        self.lock = Lock()
        self.entries = OrderedDict()
        self.revision = None
        self.hits = self.misses = self.evictions = 0

    def get(self, key, load):
        with self.lock:
            revision = self.db.revision_and_source()[0]
            if self.revision != revision:
                self.entries.clear()
                self.revision = revision
            entry = self.entries.pop(key, None)
            if entry is not None and self.clock() < entry[0]:
                self.hits += 1
                self.entries[key] = entry
                return deepcopy(entry[1])
            self.misses += 1
            value = load()
            if self.db.revision_and_source()[0] == revision:
                self.entries[key] = (self.clock() + self.ttl, deepcopy(value))
                if len(self.entries) > self.capacity:
                    self.entries.popitem(last=False)
                    self.evictions += 1
            return value

    def info(self):
        with self.lock:
            return {"entries": len(self.entries), "capacity": self.capacity,
                    "hits": self.hits, "misses": self.misses, "evictions": self.evictions}
