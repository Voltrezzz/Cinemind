"""Attach only aggregated, license-attributed MovieLens item relations to TMDB."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil

from .collaborative import ItemCollaborative, METHOD, POSITIVE, MIN_SUPPORT, SHRINKAGE
from .ranking_evaluation import Dataset, load_dataset
from .hybrid import EDGE_LIMIT


def public_model(dataset: Dataset, tmdb_catalog_ids: set[int], origin: str) -> dict:
    # Ambiguous links cannot safely identify a specific catalog movie. Exclude
    # all duplicate provider mappings instead of merging unrelated ratings.
    counts = Counter(dataset.tmdb_ids.values())
    mapping = {movie: tmdb for movie, tmdb in dataset.tmdb_ids.items()
               if tmdb in tmdb_catalog_ids and counts[tmdb] == 1}
    model = ItemCollaborative(dataset.ratings, frozenset(mapping))
    neighbors = {}
    hybrid_neighbors = {}
    for movie, tmdb in sorted(mapping.items()):
        related = [{'movie_id': mapping[item.movie_id], 'score': round(item.score, 8),
                    'co_likes': item.co_likes} for item in model.associations(movie)[:EDGE_LIMIT]]
        if related:
            neighbors[tmdb] = related[:12]
            hybrid_neighbors[tmdb] = related
    return {'method': METHOD, 'source': origin, 'file_sha256': dataset.hashes,
            'attribution': 'MovieLens — GroupLens Research, University of Minnesota (Harper & Konstan, 2015)',
            'license': 'movielens-license.txt', 'noncommercial_only': True,
            'positive_rating_at_least': POSITIVE, 'minimum_pair_support': MIN_SUPPORT,
            'shrinkage': SHRINKAGE, 'mapped_movies': len(mapping),
            'covered_movies': len(neighbors), 'neighbors': neighbors,
            'hybrid_edge_limit': EDGE_LIMIT, 'hybrid_neighbors': hybrid_neighbors}


def main() -> None:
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
    model = public_model(dataset, {m['id'] for m in catalog['movies']}, args.origin)
    if not model['covered_movies']:
        parser.error('No supported MovieLens associations in TMDB catalog')
    # The original usage license travels with the transformed data; the raw
    # rating records, anonymous users, and user histories never enter the site.
    shutil.copyfile(args.dataset / 'README.txt', args.catalog.parent / 'movielens-license.txt')
    catalog['collaborative'] = model
    args.catalog.write_text(json.dumps(catalog, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f"Collaborative coverage: {model['covered_movies']} supported movies out of {model['mapped_movies']} mapped catalog movies; aggregate associations only.")


if __name__ == '__main__':
    main()
