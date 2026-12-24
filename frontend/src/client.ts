import { previewRequest } from '../../web/preview.mjs';
import { createBrowserSearch } from '../../web/semantic.mjs';
import { rankPreview, readPreferences, savePreference } from '../../web/personalization.mjs';
import { audienceMatches } from '../../web/collaborative.mjs';
import { matrixAvailable, rankMatrix } from '../../web/matrix.mjs';
import { hybridAvailable, rankHybrid } from '../../web/hybrid.mjs';
import { learnedAvailable, rankLearned } from '../../web/learning_to_rank.mjs';
import type { CatalogStatus, CatalogPage, Filters, Source, Movie, SimilarItem, SemanticItem, Profile, LibraryItem, Preference, Preferences, PersonalResult, AudienceItem, MatrixResult, HybridResult } from './types';

// Static catalog modes run in the browser; the normal build uses FastAPI.
export const isDemo = import.meta.env.MODE === 'demo';
export const isCatalog = import.meta.env.MODE === 'catalog';
export const isStatic = isDemo || isCatalog;
const staticSource: Source = isCatalog ? 'tmdb' : 'demo';
interface CatalogData { source: string; method: string; movies: Movie[]; updated_at?: string; recommendations?: Record<string, SimilarItem[]>; similarities?: Record<string, Record<string,number>>; vectors?: Record<string,Record<string,number>> }
let staticPromise: Promise<CatalogData> | undefined;
async function loadCatalog(): Promise<CatalogData> {
  if (!isCatalog) return (await import('../../docs/static/catalog.json')).default as unknown as CatalogData;
  const response = await fetch(new URL('catalog.json', document.baseURI));
  if (!response.ok) throw new Error('The TMDB catalog has not been published yet');
  const data = await response.json() as CatalogData;
  if (data.source !== 'tmdb' || !data.movies?.length || !data.vectors || data.movies.some(m => m.source !== 'tmdb' || m.id <= 0 || !data.vectors?.[m.id])) throw new Error('Invalid TMDB catalog');
  return data;
}
const staticData = () => staticPromise ??= loadCatalog().catch(error => { staticPromise = undefined; throw error; });
const searchLocal = createBrowserSearch() as unknown as (movies: Movie[], q: string, limit: number, progress: (s: string) => void) => Promise<SemanticItem[]>;

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  if (isStatic) {
    const data = await staticData();
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
    return previewRequest(data, path) as unknown as T;
  }
  const response = await fetch(path, { signal, credentials: 'same-origin' });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json() as Promise<T>;
}

async function privateRequest<T>(path: string, method = 'GET', body?: object): Promise<T> {
  const response = await fetch(path, {
    method, cache: 'no-store', credentials: 'same-origin',
    headers: { 'X-Cinemind-Action': '1', ...(body ? { 'Content-Type': 'application/json' } : {}) },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === 'string' ? error.detail : `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

const query = (params: Record<string, string>) => new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '')).toString();

export const client = {
  async status(signal?: AbortSignal): Promise<CatalogStatus> {
    if (isStatic) {
      const data = await staticData();
      return { counts: { tmdb: isCatalog ? data.movies.length : 0, demo: isDemo ? data.movies.length : 0 }, active_source: staticSource, updated_at: data.updated_at, matrix_available: isCatalog && Boolean(matrixAvailable(data)), hybrid_available: isCatalog && hybridAvailable(data), learned_available: isCatalog && learnedAvailable(data) };
    }
    return request('/api/catalog', signal);
  },
  async genres(source: Source, signal?: AbortSignal): Promise<string[]> {
    return (await request<{items: string[]}>(`/api/genres?source=${source}`, signal)).items;
  },
  async movies(source: Source, filters: Filters, page: number, signal?: AbortSignal): Promise<CatalogPage> {
    if (isStatic && source !== staticSource) return { items: [], total: 0, page, total_pages: 0 };
    return request(`/api/movies?${query({ ...filters, source, page: String(page), page_size: '24' })}`, signal);
  },
  movie(id: number, signal?: AbortSignal): Promise<Movie> { return request(`/api/movies/${id}`, signal); },
  async similar(id: number, signal?: AbortSignal): Promise<SimilarItem[]> {
    return (await request<{items: SimilarItem[]}>(`/api/movies/${id}/recommendations?limit=8`, signal)).items;
  },
  async audience(id: number, signal?: AbortSignal): Promise<AudienceItem[]> {
    if (!isCatalog) return [];
    const data = await staticData();
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
    return audienceMatches(data, id) as unknown as AudienceItem[];
  },
  async semantic(source: Source, q: string, onProgress: (s: string) => void, signal?: AbortSignal): Promise<SemanticItem[]> {
    if (isStatic) return searchLocal((await staticData()).movies, q, 12, onProgress);
    return (await request<{items: SemanticItem[]}>(`/api/semantic-search?${query({source, q, limit:'12'})}`, signal)).items;
  },
  async profile(): Promise<Profile | null> {
    if (isStatic) return { username: 'Local viewer' };
    try { return await privateRequest<Profile>('/api/me'); } catch { return null; }
  },
  auth(mode: 'login' | 'register', username: string, password: string): Promise<Profile> {
    return privateRequest(`/api/auth/${mode}`, 'POST', { username, password });
  },
  async signOut(): Promise<void> { await privateRequest('/api/auth/logout', 'POST'); },
  async library(): Promise<LibraryItem[]> {
    if (isStatic) {
      const prefs = readPreferences(localStorage, staticSource) as Preferences;
      const data = await staticData();
      return data.movies.filter(m => prefs[m.id]).map(movie => ({movie, ...prefs[movie.id]}));
    }
    return (await privateRequest<{items: LibraryItem[]}>('/api/me/preferences')).items;
  },
  async save(id: number, pref: Preference): Promise<void> {
    if (isStatic) { savePreference(localStorage, id, pref, staticSource); return; }
    await privateRequest(`/api/me/preferences/${id}`, 'PUT', pref);
  },
  async personalized(source: Source): Promise<PersonalResult> {
    if (isStatic) return rankPreview(await staticData(), readPreferences(localStorage, staticSource), 24) as unknown as PersonalResult;
    return privateRequest(`/api/me/recommendations?source=${source}&limit=24`);
  },
  async matrix(): Promise<MatrixResult> {
    if (!isCatalog) return {matchedRatings:0,ready:false,items:[]};
    return rankMatrix(await staticData(), readPreferences(localStorage, staticSource), 24) as unknown as MatrixResult;
  },
  async hybrid(): Promise<HybridResult> {
    return rankHybrid(await staticData(), readPreferences(localStorage, staticSource), 24) as unknown as HybridResult;
  },
  async learned(): Promise<HybridResult> {
    return rankLearned(await staticData(), readPreferences(localStorage, staticSource), 24) as unknown as HybridResult;
  },
};
