"""Compare learned semantic retrieval with literal lexical-overlap ranking.

Requires the semantic extra. The labels are a tiny fictional smoke test, not
an independent benchmark or evidence of real-world recommendation quality.
"""
from collections import Counter
import json
import re

from .demo import DEMO_MOVIES
from .evaluation import metrics
from .recommendation import STOP_WORDS
from .semantic import SemanticSearch, movie_document

QUERIES = {
    "receiving a mysterious message from the future": {-1},
    "a story about discovering a secret underground place": {-3},
    "a heartwarming film about reconnecting with loved ones": {-5},
    "an adventure in a strange desert": {-4},
}


def words(text):
    return Counter(word for word in re.findall(r"[^\W\d_]+", text.casefold())
                   if len(word) > 1 and word not in STOP_WORDS)


def lexical_baseline(movies, query, k):
    terms = words(query)
    scores = [(sum((terms & words(movie_document(movie))).values()), movie.id)
              for movie in movies]
    return [movie_id for score, movie_id in sorted(scores, key=lambda x: (-x[0], x[1]))
            if score > 0][:k]


def evaluate(search=None, k=2):
    search = search or SemanticSearch()
    rows = []
    for query, relevant in QUERIES.items():
        semantic = [item["movie"]["id"] for item in search.search(DEMO_MOVIES, query, k)]
        lexical = lexical_baseline(DEMO_MOVIES, query, k)
        rows.append({"query": query, "relevant_ids": sorted(relevant),
                     "semantic_ids": semantic, "lexical_ids": lexical,
                     "semantic": metrics(semantic, relevant, k),
                     "lexical": metrics(lexical, relevant, k)})
    return {"dataset": "fictional_demo", "queries": len(rows), "k": k,
            "mean_metrics": {method: {
                metric: sum(row[method][metric] for row in rows) / len(rows)
                for metric in ("precision", "recall", "mrr")}
                for method in ("semantic", "lexical")},
            "per_query": rows}


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
