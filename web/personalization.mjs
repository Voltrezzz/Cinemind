// Browser-only profile for static catalogs. No account, password, or network storage.
import {similarity, pairEvidence} from './vector_catalog.mjs';
export const STORAGE_KEY = "cinemind.demo.preferences.v1";
const REAL_KEY = "cinemind.tmdb.preferences.v1";
const validRating = rating => rating === null || (Number.isFinite(rating) && Number.isInteger(rating*2) && rating >= .5 && rating <= 5);
const storageKey = source => source === 'tmdb' ? REAL_KEY : STORAGE_KEY;
const validId = (id, source) => source === 'tmdb' ? /^[1-9]\d*$/.test(id) : /^-[1-9]\d*$/.test(id);

export function readPreferences(storage, source = 'demo') {
  const raw = storage.getItem(storageKey(source));
  if (!raw) return {};
  const value = JSON.parse(raw);
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("Invalid saved profile");
  return Object.fromEntries(Object.entries(value).filter(([id, pref]) =>
    validId(id, source) && pref && typeof pref.watchlisted === "boolean" &&
    validRating(pref.rating) && (pref.seen===undefined || typeof pref.seen==="boolean") &&
    (pref.rating !== null || pref.watchlisted || pref.seen===true)));
}

export function savePreference(storage, id, preference, source = 'demo') {
  if (!Number.isInteger(id) || !validId(String(id), source) || typeof preference.watchlisted !== "boolean" ||
      (!validRating(preference.rating) || (preference.seen!==undefined && typeof preference.seen!=="boolean"))) {
    throw new Error("Invalid catalog preference");
  }
  const prefs = readPreferences(storage, source);
  const next = {...prefs[id],...preference};
  if (next.rating === null && !next.watchlisted && !next.seen) delete prefs[id];
  else prefs[id] = next;
  storage.setItem(storageKey(source), JSON.stringify(prefs));
  return prefs;
}

export function rankPreview(data, preferences, limit = 10) {
  if (!Number.isInteger(limit) || limit < 1 || limit > 50) throw new Error("Invalid limit");
  const movies = data.movies;
  const signals = movies.filter(movie => preferences[movie.id]).map(movie => {
    const pref = preferences[movie.id];
    return [movie, pref.rating !== null ? (pref.rating - 3) / 2 : (pref.watchlisted ? 0.35 : 0)];
  }).filter(([, weight]) => weight !== 0);
  const denominator = Math.max(1, signals.reduce((sum, [, weight]) => sum + Math.abs(weight), 0));
  const maxVotes = Math.max(0, ...movies.map(movie => movie.vote_count));
  const round = value => Math.round(value * 1e6) / 1e6;
  const items = movies.filter(movie => !preferences[movie.id]).map(movie => {
    const contributions = signals.map(([seed, weight]) => [seed, weight * similarity(data, seed.id, movie.id)]);
    const affinity = contributions.reduce((sum, [, value]) => sum + value, 0) / denominator;
    const popularity = maxVotes ? Math.log1p(movie.vote_count) / Math.log1p(maxVotes) : 0;
    const prior = .5 * popularity + .5 * movie.rating / 10;
    const score = signals.length ? .8 * affinity + .2 * prior : prior;
    const positive = contributions.filter(([, value]) => value > 0)
      .sort((a, b) => b[1] - a[1] || a[0].id - b[0].id).slice(0, 2);
    const negative = contributions.filter(([, value]) => value < 0)
      .sort((a, b) => a[1] - b[1] || a[0].id - b[0].id).slice(0, 2);
    const because = positive.map(([seed]) => seed.title);
    const evidence = [...positive, ...negative].map(([seed, value]) => ({
      direction: value > 0 ? "positive" : "negative",
      rating: preferences[seed.id].rating,
      watchlisted: preferences[seed.id].watchlisted,
      pair: pairEvidence(data, seed, movie),
    }));
    return {movie, score: round(score), affinity: round(affinity), prior: round(prior), because, evidence};
  }).sort((a, b) => b.score - a.score || b.movie.vote_count - a.movie.vote_count || a.movie.id - b.movie.id);
  return {method: "hybrid-preferences-v1", personalized: signals.length > 0, items: items.slice(0, limit)};
}
