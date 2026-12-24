// Compact static catalogs store the exact fitted Python vectors instead of
// quadratic duplicated metadata. Pair scores/evidence are computed on demand.
export function similarity(data, a, b) {
  if (!data.vectors) return data.similarities[a][b];
  const av = data.vectors[a], bv = data.vectors[b];
  if (!av || !bv) return 0;
  return Math.min(1, Object.entries(av).reduce((s, [key, v]) => s + v * (bv[key] ?? 0), 0));
}

const round = n => Math.round(n * 1e6) / 1e6;
const excerpt = (overview, term) => {
  if (!overview) return '';
  if (term) for (const match of overview.matchAll(/\p{L}+/gu)) {
    if (match[0].toLowerCase() === term) {
      const start = Math.max(0, Math.min(match.index - 90, overview.length - 180));
      return overview.slice(start, start + 180);
    }
  }
  return overview.slice(0, 180);
};

export function pairEvidence(data, seed, movie) {
  if (!data.vectors) return data.recommendations[seed.id].find(item => item.movie.id === movie.id)?.explanation;
  const a = data.vectors[seed.id], b = data.vectors[movie.id];
  const shared = Object.keys(a).filter(key => Object.hasOwn(b, key));
  const genres = movie.genres.filter(g => seed.genres.some(s => s.toLowerCase() === g.toLowerCase())).sort();
  const terms = shared.filter(key => key.startsWith('plot:')).sort((x, y) => b[y]*a[y]-a[x]*b[x] || (x < y ? -1 : x > y ? 1 : 0)).slice(0, 5).map(k => k.slice(5));
  return {method: 'catalog-evidence-v1', shared_genres: genres, shared_terms: terms,
    genre_contribution: round(shared.filter(k => k.startsWith('genre:')).reduce((s,k) => s+a[k]*b[k], 0)),
    plot_contribution: round(shared.filter(k => k.startsWith('plot:')).reduce((s,k) => s+a[k]*b[k], 0)),
    sources: [seed, movie].map(m => ({movie_id:m.id,title:m.title,source:m.source,overview_excerpt:excerpt(m.overview,terms[0])}))};
}

export function similarMovies(data, movie, limit) {
  if (!data.vectors) return data.recommendations[movie.id].slice(0, limit);
  return data.movies.filter(m => m.id !== movie.id).map(m => [m, similarity(data,movie.id,m.id)])
    .filter(([,score]) => score > 0).sort((a,b) => b[1]-a[1] || b[0].vote_count-a[0].vote_count || a[0].id-b[0].id)
    .slice(0,limit).map(([candidate,score]) => {
      const explanation = pairEvidence(data,movie,candidate);
      return {movie:candidate,similarity:round(score),shared_genres:explanation.shared_genres,shared_terms:explanation.shared_terms,explanation};
    });
}
