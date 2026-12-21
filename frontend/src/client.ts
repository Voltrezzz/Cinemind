import { previewRequest } from '../../web/preview.mjs';
import { createBrowserSearch } from '../../web/semantic.mjs';
import { rankPreview, readPreferences, savePreference } from '../../web/personalization.mjs';
import type { CatalogStatus, CatalogPage, Filters, Source, Movie, SimilarItem, SemanticItem, Profile, LibraryItem, Preference, Preferences, PersonalResult } from './types';

// The Vite demo mode uses only exported fictional records. The normal build
// always talks to the same-origin FastAPI app; no provider key is in JavaScript.
export const isDemo = import.meta.env.MODE === 'demo';
interface DemoData { source: string; method: string; movies: Movie[]; recommendations: Record<string, SimilarItem[]>; similarities: Record<string, Record<string,number>> }
let demoPromise: Promise<DemoData> | undefined;
const demoData = () => demoPromise ??= import('../../docs/static/catalog.json').then(m => m.default as unknown as DemoData).catch(error => { demoPromise = undefined; throw error; });
const searchLocal = createBrowserSearch() as unknown as (movies: Movie[], q: string, limit: number, progress: (s: string) => void) => Promise<SemanticItem[]>;

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  if (isDemo) {
    const data = await demoData();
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
    if (isDemo) return { counts: { tmdb: 0, demo: (await demoData()).movies.length }, active_source: 'demo' };
    return request('/api/catalog', signal);
  },
  async genres(source: Source, signal?: AbortSignal): Promise<string[]> {
    return (await request<{items: string[]}>(`/api/genres?source=${source}`, signal)).items;
  },
  async movies(source: Source, filters: Filters, page: number, signal?: AbortSignal): Promise<CatalogPage> {
    if (isDemo && source !== 'demo') return { items: [], total: 0, page, total_pages: 0 };
    return request(`/api/movies?${query({ ...filters, source, page: String(page), page_size: '24' })}`, signal);
  },
  movie(id: number, signal?: AbortSignal): Promise<Movie> { return request(`/api/movies/${id}`, signal); },
  async similar(id: number, signal?: AbortSignal): Promise<SimilarItem[]> {
    return (await request<{items: SimilarItem[]}>(`/api/movies/${id}/recommendations?limit=8`, signal)).items;
  },
  async semantic(source: Source, q: string, onProgress: (s: string) => void, signal?: AbortSignal): Promise<SemanticItem[]> {
    if (isDemo) return searchLocal((await demoData()).movies, q, 12, onProgress);
    return (await request<{items: SemanticItem[]}>(`/api/semantic-search?${query({source, q, limit:'12'})}`, signal)).items;
  },
  async profile(): Promise<Profile | null> {
    if (isDemo) return { username: 'Local viewer' };
    try { return await privateRequest<Profile>('/api/me'); } catch { return null; }
  },
  auth(mode: 'login' | 'register', username: string, password: string): Promise<Profile> {
    return privateRequest(`/api/auth/${mode}`, 'POST', { username, password });
  },
  async signOut(): Promise<void> { await privateRequest('/api/auth/logout', 'POST'); },
  async library(): Promise<LibraryItem[]> {
    if (isDemo) {
      const prefs = readPreferences(localStorage) as Preferences;
      const data = await demoData();
      return data.movies.filter(m => prefs[m.id]).map(movie => ({movie, ...prefs[movie.id]}));
    }
    return (await privateRequest<{items: LibraryItem[]}>('/api/me/preferences')).items;
  },
  async save(id: number, pref: Preference): Promise<void> {
    if (isDemo) { savePreference(localStorage, id, pref); return; }
    await privateRequest(`/api/me/preferences/${id}`, 'PUT', pref);
  },
  async personalized(source: Source): Promise<PersonalResult> {
    if (isDemo) return rankPreview(await demoData(), readPreferences(localStorage), 24) as unknown as PersonalResult;
    return privateRequest(`/api/me/recommendations?source=${source}&limit=24`);
  },
};
