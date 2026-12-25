"""Experimental sparse random-hyperplane LSH; never substitutes the exact recommender."""
from collections import defaultdict
from hashlib import blake2b
from heapq import nsmallest
from math import isfinite

from .recommendation import sparse_cosine


class SparseLSH:
    def __init__(self, vectors, *, bands=6, bits=8, seed=42):
        if not 1 <= bands <= 12 or not 2 <= bits <= 12:
            raise ValueError("Invalid LSH configuration")
        self.vectors, self.bands, self.bits, self.seed = vectors, bands, bits, seed
        self.masks = {}
        self.tables = [defaultdict(set) for _ in range(bands)]
        for mid, vector in vectors.items():
            for table, signature in zip(self.tables, self.signature(vector)):
                table[signature].add(mid)

    def mask(self, feature):
        if feature not in self.masks:
            payload = f"{self.seed}:{feature}".encode("utf-8")
            self.masks[feature] = int.from_bytes(blake2b(payload,digest_size=24).digest(), "little")
        return self.masks[feature]

    def signature(self, vector):
        totals = [0.0] * (self.bands*self.bits)
        for feature, value in sorted(vector.items()):
            if not isfinite(value):
                raise ValueError("Invalid sparse vector")
            mask = self.mask(feature)
            for i in range(len(totals)):
                totals[i] += value if mask & (1 << i) else -value
        return [sum((1 << j) for j in range(self.bits) if totals[i*self.bits+j] > 0) for i in range(self.bands)]

    def candidates(self, movie_id, *, probes=1):
        if probes not in (0,1):
            raise ValueError("Use exact buckets or one-bit multiprobe")
        result = set()
        for table, signature in zip(self.tables, self.signature(self.vectors[movie_id])):
            result.update(table.get(signature, ()))
            if probes:
                for bit in range(self.bits):
                    result.update(table.get(signature ^ (1 << bit), ()))
        result.discard(movie_id)
        return result


def top_k(vectors, movie_id, candidates, votes, k):
    query = vectors[movie_id]
    pairs = ((mid, sparse_cosine(query, vectors[mid])) for mid in candidates if mid != movie_id)
    return nsmallest(k, ((mid, score) for mid, score in pairs if score > 0),
                     key=lambda item: (-item[1], -votes[item[0]], item[0]))
