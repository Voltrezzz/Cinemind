"""Small reproducible smoke benchmark with hand-labeled fictional examples."""
import json

from .demo import DEMO_MOVIES
from .recommendation import Recommender, popularity_baseline


# Hand-judged by thematic similarity in the fictional descriptions.
# These three queries are only a smoke benchmark, not user behavior data.
DEMO_RELEVANCE = {
    -1: {-3, -4},  # speculative mysteries / unusual phenomena
    -2: {-5},      # character-driven relationships
    -6: {-4},      # adventure / journeys
}


def metrics(ranked: list[int], relevant: set[int], k: int) -> dict[str, float]:
    if k < 1 or not relevant:
        raise ValueError("Require positive k and at least one relevant item")
    # Treat repeated IDs as a single hit, even if a faulty ranker returns them.
    seen = set()
    first_hit = 0.0
    hits = 0
    for position, item in enumerate(ranked[:k], 1):
        if item in relevant and item not in seen:
            hits += 1
            if not first_hit:
                first_hit = 1 / position
        seen.add(item)
    return {"precision": hits / k, "recall": hits / len(relevant), "mrr": first_hit}


def evaluate_demo(k: int = 2) -> dict:
    if not 1 <= k < len(DEMO_MOVIES):
        raise ValueError("k must be between 1 and 5 for the demo benchmark")
    recommender = Recommender(DEMO_MOVIES)
    results = []
    for seed, relevant in DEMO_RELEVANCE.items():
        recommendations = [r["movie"]["id"] for r in recommender.rank(seed, k)]
        baseline = popularity_baseline(DEMO_MOVIES, seed, k)
        results.append({
            "seed_id": seed, "relevant_ids": sorted(relevant),
            "tfidf_ids": recommendations, "popularity_ids": baseline,
            "tfidf": metrics(recommendations, relevant, k),
            "popularity": metrics(baseline, relevant, k),
        })
    summary = {
        method: {metric: sum(row[method][metric] for row in results) / len(results)
                 for metric in ("precision", "recall", "mrr")}
        for method in ("tfidf", "popularity")
    }
    return {"dataset": "fictional_demo", "queries": len(results), "k": k,
            "mean_metrics": summary, "per_query": results}


if __name__ == "__main__":
    print(json.dumps(evaluate_demo(), indent=2))
