"""Train full historical factorization; publish only supported item parameters."""
import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import shutil

from .matrix_factorization import (MatrixFactorization, MFConfig, METHOD, MIN_PUBLIC_RATINGS,
                                   FOLD_IN_REGULARIZATION, MIN_PROFILE_RATINGS)
from .ranking_evaluation import Dataset, load_dataset


def public_matrix(dataset: Dataset, catalog_ids: set[int], origin: str, config: MFConfig = MFConfig()) -> dict:
    mapping_counts = Counter(dataset.tmdb_ids.values())
    model = MatrixFactorization(dataset.ratings, frozenset(r.movie for r in dataset.ratings), config)
    items = {}
    for movie, tmdb in sorted(dataset.tmdb_ids.items()):
        if tmdb in catalog_ids and mapping_counts[tmdb] == 1 and model.counts[movie] >= MIN_PUBLIC_RATINGS:
            items[tmdb] = {'bias': round(model.item_bias[movie], 10), 'vector': [round(x, 10) for x in model.items[movie]],
                           'rating_count': model.counts[movie]}
    return {'method': METHOD, 'source': origin, 'file_sha256': dataset.hashes,
            'attribution': 'MovieLens — GroupLens Research, University of Minnesota (Harper & Konstan, 2015)',
            'license': 'movielens-license.txt', 'noncommercial_only': True,
            'config': asdict(config), 'mean': model.mean, 'training_ratings': len(dataset.ratings),
            'minimum_item_ratings': MIN_PUBLIC_RATINGS, 'minimum_profile_ratings': MIN_PROFILE_RATINGS,
            'fold_in_regularization': FOLD_IN_REGULARIZATION, 'covered_movies': len(items), 'items': items,
            'training_rmse': {'initial': model.initial_rmse, 'final': model.final_rmse}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--catalog', type=Path, required=True)
    parser.add_argument('--origin', required=True)
    args = parser.parse_args()
    catalog = json.loads(args.catalog.read_text(encoding='utf-8'))
    if catalog.get('source') != 'tmdb' or not catalog.get('movies') or any(
            m.get('source') != 'tmdb' or not isinstance(m.get('id'), int) or m['id'] <= 0 for m in catalog['movies']):
        parser.error('A real TMDB catalog is required')
    dataset = load_dataset(args.dataset)
    matrix = public_matrix(dataset, {m['id'] for m in catalog['movies']}, args.origin)
    if matrix['covered_movies'] < MIN_PROFILE_RATINGS:
        parser.error('Insufficient supported item vectors in catalog')
    shutil.copyfile(args.dataset / 'README.txt', args.catalog.parent / 'movielens-license.txt')
    catalog['matrix'] = matrix
    args.catalog.write_text(json.dumps(catalog, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f"Matrix factorization coverage: {matrix['covered_movies']} movies, {matrix['config']['factors']} factors; {matrix['training_ratings']} historical ratings; item parameters only.")
    print(f"Training RMSE: {matrix['training_rmse']['initial']:.4f} -> {matrix['training_rmse']['final']:.4f} (not held-out error).")


if __name__ == '__main__':
    main()
