// Read the published, aggregated item model. Never use browser ratings as
// training data or invent a relationship for an unmapped title.
export function audienceMatches(data, seedId, limit = 6) {
  if (!Number.isInteger(limit) || limit < 1 || limit > 12) throw new Error('Invalid audience match limit');
  const model = data.collaborative;
  if (data.source !== 'tmdb' || model?.method !== 'item-colike-cosine-v1' || !Number.isInteger(model.minimum_pair_support) || model.minimum_pair_support < 5) return [];
  const movies = new Map(data.movies.map(movie => [movie.id, movie]));
  const rows = model.neighbors?.[seedId];
  if (!Array.isArray(rows) || !movies.has(seedId)) return [];
  const seen = new Set([seedId]);
  return rows.flatMap(row => {
    if (!row || typeof row !== 'object') return [];
    const movie = movies.get(row.movie_id);
    if (!movie || seen.has(movie.id) || !Number.isInteger(row.co_likes) || row.co_likes < model.minimum_pair_support ||
        !Number.isFinite(row.score) || row.score <= 0 || row.score > 1) return [];
    seen.add(movie.id);
    return [{movie, score: row.score, co_likes: row.co_likes}];
  }).slice(0, limit);
}
