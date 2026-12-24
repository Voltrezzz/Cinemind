"""Query-balanced linear pairwise learning to rank (RankNet-style loss).

Train on out-of-time feature rows, not on the final evaluation fold. Sampled
unlabelled candidates are contrast examples, not asserted dislikes. Only
aggregate coefficients and diagnostics are exported.
"""
from heapq import nsmallest
from math import exp, isfinite, log1p
from random import Random

from .hybrid import CHANNELS, fuse

METHOD = 'pairwise-logistic-ltr-v1'
FEATURES = (*CHANNELS, 'collaborative_supported', 'matrix_supported')
CONFIG = {'seed': 2026, 'positive_limit': 32, 'hard_negatives': 8,
          'random_negatives': 8, 'epochs': 100, 'learning_rate': .5, 'l2': .01}


def feature_vector(features, movie):
    # Missing scores are neutral; support indicators let the learner distinguish
    # neutral evidence from an absent edge/factor. All features are bounded.
    return tuple(features.get(c, {}).get(movie, .5) - .5 for c in CHANNELS) + (
        float(movie in features.get('collaborative', {})),
        float(movie in features.get('matrix', {})))


def dot(weights, vector):
    return sum(w * x for w, x in zip(weights, vector))


def score(features, movie, weights):
    if len(weights) != len(FEATURES) or not all(isfinite(w) for w in weights):
        raise ValueError('Invalid learned coefficients')
    if not any(features.get(c) for c in CHANNELS[:-1]):
        return features.get('popularity', {}).get(movie, 0.)
    return dot(weights, feature_vector(features, movie))


class PairwiseTrainer:
    def __init__(self):
        self.rng = Random(CONFIG['seed'])
        self.queries = []

    def add_query(self, unseen, features, relevant):
        """One query's bounded pairs using only its available feature table.

        The hard-sampling ranker is fixed uniform fusion, independent of tuned
        weights and of labels except for excluding known positives.
        """
        positives = sorted(unseen & relevant)
        pool = sorted(unseen - relevant)
        if not positives or not pool:
            return
        positives = self.rng.sample(positives, min(len(positives), CONFIG['positive_limit']))
        scores = fuse(features, (.25,) * 4, pool, features.get('popularity', {}))
        hard = nsmallest(CONFIG['hard_negatives'], pool, key=lambda m: (-scores[m], m))
        rest = sorted(set(pool) - set(hard))
        negatives = hard + self.rng.sample(rest, min(len(rest), CONFIG['random_negatives']))
        vectors = {m: feature_vector(features, m) for m in positives + negatives}
        self.queries.append([tuple(a - b for a, b in zip(vectors[p], vectors[n]))
                             for p in positives for n in negatives])

    def fit(self):
        if not self.queries:
            raise ValueError('No eligible training pairs')
        # Each query has equal objective weight, regardless of number of pairs.
        rows = [(delta, 1 / (len(self.queries) * len(pairs)))
                for pairs in self.queries for delta in pairs]
        weights = [0.] * len(FEATURES)

        def loss_gradient():
            loss = CONFIG['l2'] / 2 * dot(weights, weights)
            grad = [CONFIG['l2'] * w for w in weights]
            for x, weight in rows:
                margin = dot(weights, x)
                # Stable softplus(-margin) and sigmoid(-margin).
                loss += weight * (max(0., -margin) + log1p(exp(-abs(margin))))
                z = exp(-abs(margin))
                slope = -weight * (z / (1 + z) if margin >= 0 else 1 / (1 + z))
                for i, value in enumerate(x):
                    grad[i] += slope * value
            return loss, grad

        initial, _ = loss_gradient()
        for _ in range(CONFIG['epochs']):
            _, gradient = loss_gradient()
            weights = [w - CONFIG['learning_rate'] * g for w, g in zip(weights, gradient)]
        final, _ = loss_gradient()
        return {'method': METHOD, 'features': list(FEATURES), 'coefficients': weights,
                'config': dict(CONFIG), 'training_queries': len(self.queries), 'training_pairs': len(rows),
                'initial_objective': initial, 'final_objective': final}


def learned_ranker(scorer, model):
    weights = tuple(model['coefficients'])
    if model.get('features') != list(FEATURES) or len(weights) != len(FEATURES) or not all(isfinite(w) for w in weights):
        raise ValueError('Invalid learned model schema')

    def rank(user, history, k):
        unseen, features = scorer.features(history)
        personalized = any(features.get(c) for c in CHANNELS[:-1])
        scores = {m: dot(weights, feature_vector(features, m)) if personalized else scorer.popularity[m]
                  for m in unseen}
        return nsmallest(k, unseen, key=lambda m: (-scores[m], -scorer.counts[m], m))
    return rank
