"""Calibrate weights from pre-test ratings only and attach aggregate metadata."""
import argparse
import json
from pathlib import Path

from .hybrid import METHOD, EDGE_LIMIT
from .ranking_evaluation import load_dataset, temporal_split, calibrate_hybrid, train_ranker
from .learning_to_rank import PairwiseTrainer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--catalog', type=Path, required=True)
    parser.add_argument('--origin', required=True)
    args = parser.parse_args()
    data = json.loads(args.catalog.read_text(encoding='utf-8'))
    dataset = load_dataset(args.dataset)
    if (data.get('source') != 'tmdb' or data.get('collaborative', {}).get('file_sha256') != dataset.hashes or
            data.get('matrix', {}).get('file_sha256') != dataset.hashes or
            data['collaborative'].get('hybrid_edge_limit') != EDGE_LIMIT):
        parser.error('Require licensed matching TMDB item models from the same dataset')
    split = temporal_split(dataset.ratings)
    # Deliberately omit final test rows; this deployment never measures or tunes
    # against test labels. Production item parameters were fitted separately.
    trainer = PairwiseTrainer()
    calibration = calibrate_hybrid(split.train, split.validation, dataset.genres, pairwise_trainer=trainer)
    learned = train_ranker(trainer)
    data['hybrid'] = {'method': METHOD, 'source': args.origin, 'file_sha256': dataset.hashes,
                      'weights': calibration['selected_weights'], 'calibration': calibration,
                      'edge_limit': EDGE_LIMIT, 'license': 'movielens-license.txt', 'noncommercial_only': True}
    data['learning_to_rank'] = {**learned, 'source': args.origin, 'file_sha256': dataset.hashes,
                                'license': 'movielens-license.txt', 'noncommercial_only': True}
    args.catalog.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f"Hybrid calibrated on {calibration['queries']} pre-test queries in {len(calibration['windows'])} windows; selected weights {calibration['selected_weights']}; no test labels used.")
    print(f"Pairwise ranker trained on {learned['training_pairs']} pairs in {learned['training_queries']} pre-test queries; coefficients {learned['coefficients']}; objective {learned['initial_objective']:.6f} -> {learned['final_objective']:.6f}.")


if __name__ == '__main__':
    main()
