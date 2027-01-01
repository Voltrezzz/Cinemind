import { previewRequest } from '../../web/preview.mjs';
import { createWorkerSearch } from '../../web/semantic_worker_client.mjs';
import { createHybridSearch } from '../../web/search_engine.mjs';
import { graphFor } from '../../web/knowledge_graph.mjs';
import { discoveryTurn } from '../../web/discovery.mjs';
import { spellerFor } from '../../web/spelling.mjs';
import { rankPreview, readPreferences, savePreference } from '../../web/personalization.mjs';
import { audienceMatches } from '../../web/collaborative.mjs';
import { matrixAvailable, rankMatrix } from '../../web/matrix.mjs';
import { hybridAvailable, rankHybrid } from '../../web/hybrid.mjs';
import { learnedAvailable, rankLearned } from '../../web/learning_to_rank.mjs';
import { rankGroup } from '../../web/group.mjs';
import { supabaseAccounts } from './supabaseAccounts';
import type { GroupItem, CommunityRatings, SocialData, FriendAction, FriendRating } from './types';
import type { GuestRatings } from './guestRatings';
import type { CatalogStatus, CatalogPage, Filters, Source, Movie, SimilarItem, SemanticItem, SearchMode, SearchResult, GraphItem, DiscoveryState, DiscoveryReply, Profile, LibraryItem, Preference, Preferences, PersonalResult, AudienceItem, MatrixResult, HybridResult } from './types';

// Static catalog modes run in the browser; the normal build uses FastAPI.
export const isDemo = import.meta.env.MODE === 'demo';
export const isCatalog = import.meta.env.MODE === 'catalog';
export const isStatic = isDemo || isCatalog;
const staticSource: Source = isCatalog ? 'tmdb' : 'demo';
interface CatalogData { source: string; method: string; movies: Movie[]; updated_at?: string; recommendations?: Record<string, SimilarItem[]>; similarities?: Record<string, Record<string,number>>; vectors?: Record<string,Record<string,number>> }
let staticPromise: Promise<CatalogData> | undefined;
let hostedSnapshot = false;
async function loadCatalog(): Promise<CatalogData> {
  if (isDemo) return (await import('../../docs/static/catalog.json')).default as unknown as CatalogData;
  const response = await fetch(isStatic?new URL('catalog.json', document.baseURI):'/api/release/catalog');
  if (!response.ok) throw new Error('The TMDB catalog has not been published yet');
  const data = await response.json() as CatalogData;
  if (data.source !== 'tmdb' || !data.movies?.length || !data.vectors || data.movies.some(m => m.source !== 'tmdb' || m.id <= 0 || !data.vectors?.[m.id])) throw new Error('Invalid TMDB catalog');
  return data;
}
const staticData = () => staticPromise ??= loadCatalog().catch(error => { staticPromise = undefined; throw error; });
const searchLocal = createWorkerSearch(() => new Worker(new URL('./semanticWorker.ts', import.meta.url), {type:'module'})) as unknown as (movies: Movie[], q: string, limit: number, progress: (s: string) => void, signal?:AbortSignal) => Promise<SemanticItem[]>;
const hybridSearch = createHybridSearch(searchLocal) as unknown as (movies: Movie[], q: string, options: {limit: number; mode: SearchMode; onProgress: (s:string)=>void; signal?:AbortSignal; allowed?:Set<number>})=>Promise<SearchResult>;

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
const discoveryCache = new Map<Source,{expires:number; value:{movies:Movie[]; truncated:boolean}}>();
async function discoveryCatalog(source: Source,signal?:AbortSignal) {
  if(isStatic) return {movies:source===staticSource?(await staticData()).movies:[],truncated:false};
  if(hostedSnapshot&&source==='tmdb')return {movies:(await staticData()).movies,truncated:false};
  const cached=discoveryCache.get(source);
  if(cached&&Date.now()<cached.expires)return cached.value;
  const movies:Movie[]=[];
  let cursor:string|null=null;
  for(let page=0;page<20;page++){
    const part:{items:Movie[];next_cursor:string|null;revision:number}=await request(`/api/catalog/feed?${query({source,limit:'100',cursor:cursor??''})}`,signal);
    movies.push(...part.items);cursor=part.next_cursor;if(!cursor)break;
  }
  const result={movies,truncated:cursor!==null};
  discoveryCache.set(source,{expires:Date.now()+60_000,value:result});return result;
}

async function modelPreferences():Promise<Preferences>{
  if(isDemo)return readPreferences(localStorage,staticSource) as Preferences;
  if(isCatalog)return Object.fromEntries((await supabaseAccounts.preferences()).map(({movie_id,...pref})=>[movie_id,pref]));
  const {items}=await privateRequest<{items:LibraryItem[]}>('/api/me/preferences');
  return Object.fromEntries(items.map(({movie,rating,watchlisted,seen})=>[movie.id,{rating,watchlisted,seen}]));
}

function localAvatarKey(name:string){return 'cinemind-avatar-'+(isDemo?'demo-':'api-')+name;}
function withLocalAvatar(profile:Profile) {
  try{return {...profile,avatar:localStorage.getItem(localAvatarKey(profile.username))??''};}
  catch{return profile;}
}

export const client = {
  async groupCatalog():Promise<Movie[]> {return isStatic||hostedSnapshot?(await staticData()).movies:[];},
  async group(seeds:number[]):Promise<GroupItem[]> {return rankGroup(await staticData(),seeds,8) as GroupItem[];},
  async status(signal?: AbortSignal): Promise<CatalogStatus> {
    if (isStatic) {
      const data = await staticData();
      return { counts: { tmdb: isCatalog ? data.movies.length : 0, demo: isDemo ? data.movies.length : 0 }, active_source: staticSource, updated_at: data.updated_at, matrix_available: isCatalog && Boolean(matrixAvailable(data)), hybrid_available: isCatalog && hybridAvailable(data), learned_available: isCatalog && learnedAvailable(data) };
    }
    const info=await request<CatalogStatus>('/api/catalog',signal);
    hostedSnapshot=Boolean(info.snapshot_available);
    if(hostedSnapshot){
      try{
        const data=await staticData();
        return {...info,updated_at:data.updated_at,matrix_available:Boolean(matrixAvailable(data)),hybrid_available:hybridAvailable(data),learned_available:learnedAvailable(data)};
      }catch{hostedSnapshot=false;return {...info,snapshot_available:false};}
    }
    return info;
  },
  async genres(source: Source, signal?: AbortSignal): Promise<string[]> {
    return (await request<{items: string[]}>(`/api/genres?source=${source}`, signal)).items;
  },
  async movies(source: Source, filters: Filters, page: number, signal?: AbortSignal): Promise<CatalogPage> {
    if (isStatic && source !== staticSource) return { items: [], total: 0, page, total_pages: 0 };
    return request(`/api/movies?${query({ ...filters, source, page: String(page), page_size: '24' })}`, signal);
  },
  async movie(id: number, signal?: AbortSignal): Promise<Movie> {
    if(hostedSnapshot){const found=(await staticData()).movies.find(m=>m.id===id);if(signal?.aborted)throw new DOMException('Aborted','AbortError');if(found)return found;}
    return request(`/api/movies/${id}`, signal);
  },
  async similar(id: number, signal?: AbortSignal): Promise<SimilarItem[]> {
    return (await request<{items: SimilarItem[]}>(`/api/movies/${id}/recommendations?limit=8`, signal)).items;
  },
  async audience(id: number, signal?: AbortSignal): Promise<AudienceItem[]> {
    if (!isCatalog&&!hostedSnapshot) return [];
    const data = await staticData();
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
    return audienceMatches(data, id) as unknown as AudienceItem[];
  },
  async semantic(source: Source, q: string, mode: SearchMode, onProgress: (s: string) => void, signal?: AbortSignal): Promise<SearchResult> {
    const catalog=await discoveryCatalog(source,signal);
    const result=await hybridSearch(catalog.movies,q,{limit:12,mode,onProgress,signal});
    return {...result,truncated:catalog.truncated};
  },
  async graph(movie:Movie,signal?:AbortSignal):Promise<GraphItem[]> {
    const data=await discoveryCatalog(movie.source,signal);
    if(signal?.aborted)throw new DOMException('Aborted','AbortError');
    return graphFor(data.movies).related(movie.id,6) as GraphItem[];
  },
  async discover(source:Source,message:string,state:DiscoveryState|null,mode:SearchMode,onProgress:(s:string)=>void,signal?:AbortSignal):Promise<DiscoveryReply> {
    const data=await discoveryCatalog(source,signal);
    const reply=await discoveryTurn(data.movies,message,state,{search:hybridSearch,mode,onProgress,signal}) as unknown as DiscoveryReply;
    return {...reply,truncated:data.truncated,suggestion:spellerFor(data.movies).suggest(message)};
  },
  async suggest(source:Source,q:string,signal?:AbortSignal):Promise<string|null> {
    const data=await discoveryCatalog(source,signal);
    return spellerFor(data.movies).suggest(q);
  },
  async profile(): Promise<Profile | null> {
    if (isDemo) return withLocalAvatar({ username: 'Local viewer' });
    if (isCatalog) return supabaseAccounts.profile();
    try { return withLocalAvatar(await privateRequest<Profile>('/api/me')); } catch { return null; }
  },
  async accountsConfigured():Promise<boolean> {return !isCatalog || supabaseAccounts.configured();},
  subscribeAccount(onChange:(identity:string|null)=>void):()=>void {return isCatalog?supabaseAccounts.subscribe(onChange):()=>{};},
  async auth(mode: 'login' | 'register', username: string, password: string, email = '',avatar=''): Promise<Profile|null> {
    if(isCatalog)return supabaseAccounts.auth(mode,username,password,email,avatar);
    const profile=await privateRequest<Profile>(`/api/auth/${mode}`, 'POST', { username, password });
    if(mode==='register'&&avatar)try{localStorage.setItem(localAvatarKey(profile.username),avatar);}catch{/* account is still registered */}
    return withLocalAvatar(profile);
  },
  async saveAvatar(profile:Profile,avatar:string){
    if(isCatalog)return supabaseAccounts.saveAvatar(avatar);
    localStorage.setItem(localAvatarKey(profile.username),avatar);
  },
  async signOut(): Promise<void> {
    if(isCatalog)return supabaseAccounts.signOut();
    await privateRequest('/api/auth/logout', 'POST');
  },
  async communityRatings(id:number, signal?:AbortSignal):Promise<CommunityRatings|null> {
    if(isDemo)return null;
    if(isCatalog)return await supabaseAccounts.configured()?supabaseAccounts.community(id,signal):null;
    const response=await fetch('/api/movies/'+id+'/community-ratings',{signal,cache:'no-store'});
    if(!response.ok)throw new Error('Could not load community ratings');
    return response.json();
  },
  async social():Promise<SocialData> {
    if(!isCatalog)return privateRequest('/api/me/social');
    const [rows,data]=await Promise.all([supabaseAccounts.social(),staticData()]);
    const movies=new Map(data.movies.map(movie=>[movie.id,movie]));
    const activity=rows.activity.flatMap(({movie_id,...row})=>{const movie=movies.get(movie_id);return movie?[{...row,movie}]:[];});
    const suggestions=rows.suggestions.flatMap(({movie_id,...row})=>{const movie=movies.get(movie_id);return movie?[{...row,movie}]:[];});
    return {friends:rows.friends,activity,suggestions};
  },
  async friendRatings(id:number,signal?:AbortSignal):Promise<FriendRating[]> {
    if(isDemo)return [];
    if(isCatalog)return supabaseAccounts.friendRatings(id,signal);
    return (await this.social()).activity.filter(row=>row.movie.id===id&&row.rating!==null).map(row=>({username:row.username,rating:row.rating!}));
  },
  async claimRatings(ratings:GuestRatings):Promise<{imported:number;preserved:number}> {
    if(isCatalog){const ids=new Set((await staticData()).movies.map(m=>m.id));return supabaseAccounts.claimRatings(Object.fromEntries(Object.entries(ratings).filter(([id])=>ids.has(Number(id)))));}
    const existing=new Map((await this.library()).map(item=>[item.movie.id,item]));let imported=0,preserved=0;
    for(const [id,rating] of Object.entries(ratings)){const pref=existing.get(Number(id));if(pref?.rating!=null){preserved++;continue;}await this.save(Number(id),{rating,watchlisted:pref?.watchlisted??false,seen:pref?.seen??false});imported++;}return {imported,preserved};
  },
  async friend(username:string,action:FriendAction):Promise<void> {
    if(isCatalog)return supabaseAccounts.friend(username,action);
    await privateRequest('/api/me/friends','POST',{username,action});
  },
  async suggestFilm(username:string,movie_id:number):Promise<void> {
    if(isCatalog)return supabaseAccounts.suggestFilm(username,movie_id);
    await privateRequest('/api/me/suggestions','POST',{username,movie_id});
  },
  async library(): Promise<LibraryItem[]> {
    if (isStatic) {
      const prefs = await modelPreferences();
      const data = await staticData();
      return data.movies.filter(m => prefs[m.id]).map(movie => ({movie, ...prefs[movie.id]}));
    }
    return (await privateRequest<{items: LibraryItem[]}>('/api/me/preferences')).items;
  },
  async save(id: number, pref: Preference): Promise<void> {
    if (isDemo) { savePreference(localStorage, id, pref, staticSource); return; }
    if (isCatalog) {
      if (!(await staticData()).movies.some(movie => movie.id===id)) throw new Error('Film not in the current catalog');
      return supabaseAccounts.save(id,pref);
    }
    await privateRequest(`/api/me/preferences/${id}`, 'PUT', pref);
  },
  async personalized(source: Source): Promise<PersonalResult> {
    if (isStatic) return rankPreview(await staticData(), await modelPreferences(), 24) as unknown as PersonalResult;
    return privateRequest(`/api/me/recommendations?source=${source}&limit=24`);
  },
  async matrix(): Promise<MatrixResult> {
    if (!isCatalog&&!hostedSnapshot) return {matchedRatings:0,ready:false,items:[]};
    return rankMatrix(await staticData(), await modelPreferences(), 24) as unknown as MatrixResult;
  },
  async discoverPicks(prefs: Preferences): Promise<HybridResult> {
    return rankHybrid(await staticData(), prefs, 8) as unknown as HybridResult;
  },
  async hybrid(): Promise<HybridResult> {
    return rankHybrid(await staticData(), await modelPreferences(), 24) as unknown as HybridResult;
  },
  async learned(): Promise<HybridResult> {
    return rankLearned(await staticData(), await modelPreferences(), 24) as unknown as HybridResult;
  },
};
