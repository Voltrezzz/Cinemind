// Request adapter for static Pages catalogs; the real backend still uses HTTP.
import {similarMovies} from './vector_catalog.mjs';
export function previewRequest(data, path) {
  const url = new URL(path, "https://cinemind.invalid");
  const movies = data.movies;
  if (url.pathname === "/api/genres") {
    return {items: [...new Set(movies.flatMap(movie => movie.genres))].sort()};
  }
  if (url.pathname === "/api/movies") {
    const p = url.searchParams;
    const q = (p.get("q") || "").trim().toLowerCase();
    const genre = p.get("genre") || "";
    const year = p.get("year") ? Number(p.get("year")) : null;
    const rating = Number(p.get("min_rating") || 0);
    const page = Number(p.get("page") || 1);
    const pageSize = Number(p.get("page_size") || 24);
    const sort = p.get("sort") || "popular";
    const compare = {
      popular: (a, b) => b.vote_count - a.vote_count,
      rating: (a, b) => b.rating - a.rating || b.vote_count - a.vote_count,
      newest: (a, b) => (b.release_year ?? -Infinity) - (a.release_year ?? -Infinity),
      title: (a, b) => a.title.toLowerCase().localeCompare(b.title.toLowerCase()),
    }[sort];
    if (!compare || !Number.isInteger(page) || page < 1 ||
        !Number.isInteger(pageSize) || pageSize < 1 || pageSize > 100) {
      throw new Error("Invalid catalog parameters");
    }
    const result = movies.filter(movie =>
      movie.rating >= rating && (!genre || movie.genres.includes(genre)) &&
      (year === null || movie.release_year === year) &&
      (!q || movie.title.toLowerCase().includes(q) || movie.overview.toLowerCase().includes(q))
    ).sort((a, b) => compare(a, b) || a.id - b.id);
    return {
      items: result.slice((page - 1) * pageSize, page * pageSize),
      total: result.length, page, page_size: pageSize,
      total_pages: Math.ceil(result.length / pageSize),
    };
  }
  const match = url.pathname.match(/^\/api\/movies\/(-?\d+)(\/recommendations)?$/);
  if (match) {
    const movie = movies.find(item => item.id === Number(match[1]));
    if (!movie) throw new Error("Movie not found");
    if (!match[2]) return movie;
    const limit = Number(url.searchParams.get("limit") || 10);
    if (!Number.isInteger(limit) || limit < 1 || limit > 50) throw new Error("Invalid limit");
    return {
      movie_id: movie.id, method: data.method, catalog_size: movies.length,
      items: similarMovies(data, movie, limit),
    };
  }
  throw new Error("Unknown preview path");
}
