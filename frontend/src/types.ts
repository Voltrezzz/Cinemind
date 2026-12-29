export type Source = 'tmdb' | 'demo';
export type Sort = 'popular' | 'rating' | 'newest' | 'title';
export type View = 'discover' | 'personal' | 'library' | 'watched' | 'friends' | 'profile';

export interface Movie {
  id: number;
  title: string;
  overview: string;
  release_year: number | null;
  rating: number;
  vote_count: number;
  poster_url: string | null;
  backdrop_url?: string | null;
  genres: string[];
  source: Source;
  details?: { runtime:number|null; original_language:string|null; cast:CatalogEntity[]; directors:CatalogEntity[]; keywords:CatalogEntity[]; fetched_at:number; reviews?: TMDBReview[]; trailer?:string|null; providers?:Record<string,Partial<Record<OfferKind,Provider[]>>>|null };
}
export interface TMDBReview { id:string; author:string; excerpt:string; rating:number|null; date:string|null }
export interface CatalogEntity { id:number; name:string }
export interface CatalogStatus { counts: Record<Source, number>; active_source: Source | null; updated_at?: string; snapshot_available?:boolean; matrix_available?: boolean; hybrid_available?: boolean; learned_available?: boolean }
export interface Filters { q: string; genre: string; year: string; min_rating: string; sort: Sort }
export interface CatalogPage { items: Movie[]; total: number; page: number; total_pages: number }
export interface Preference { rating: number | null; watchlisted: boolean; seen?:boolean; rated_at?:number|null; updated_at?:number }
export type Preferences = Record<number, Preference>;
export interface Profile { username: string; id?: string }
export interface CommunityRatings { count:number; mean:number|null; distribution:{rating:number;count:number}[] }
export type FriendAction = 'request'|'accept'|'remove';
export interface Friend { username:string; status:'accepted'|'incoming'|'outgoing' }
export interface FriendRating { username:string; rating:number }
export interface FriendActivity { username:string; movie:Movie; rating:number|null; seen:boolean; updated_at:number }
export interface FilmSuggestion { username:string; movie:Movie; updated_at:number }
export interface SocialData { friends:Friend[]; activity:FriendActivity[]; suggestions:FilmSuggestion[] }
export interface LibraryItem extends Preference { movie: Movie }
export interface Excerpt { movie_id: number; title: string; source: Source; overview_excerpt: string }
export interface Evidence {
  method: string; shared_genres: string[]; shared_terms: string[];
  genre_contribution: number; plot_contribution: number; sources: Excerpt[];
}
export interface SimilarItem { movie: Movie; similarity: number; shared_genres: string[]; shared_terms: string[]; explanation: Evidence }
export interface AudienceItem { movie: Movie; score: number; co_likes: number }
export interface SemanticItem { movie: Movie; similarity: number }
export type SearchMode = 'hybrid' | 'lexical';
export interface SearchItem { movie: Movie; score: number; reason: string; lexicalRank: number | null; denseRank: number | null }
export interface SearchResult { method: string; mode: SearchMode | 'lexical-fallback'; items: SearchItem[]; truncated?: boolean }
export interface GraphItem { movie: Movie; score: number; paths: {kind: 'genre'|'plot-term'|'cast'|'director'|'keyword'; label: string; entityId?:number}[] }
export interface DiscoveryConstraints { minYear: number|null; maxYear:number|null; minRating:number|null; includeGenres:string[]; excludeGenres:string[] }
export interface DiscoveryState { query: string; anchor: number|null; shown: number[]; last: {id:number; reason:string}[]; constraints?:DiscoveryConstraints }
export interface DiscoveryReply { mode: SearchResult['mode']|'graph'|'evidence'|'clarification'; answer: string; items: CardResult[]; state: DiscoveryState|null; truncated?:boolean; suggestion?:string|null }
export interface PreferenceEvidence extends Preference { direction: 'positive' | 'negative'; pair: Evidence }
export interface PersonalItem { movie: Movie; score: number; affinity: number; prior: number; because: string[]; evidence: PreferenceEvidence[] }
export interface PersonalResult { personalized: boolean; items: PersonalItem[] }
export interface MatrixResult { matchedRatings: number; ready: boolean; items: { movie: Movie; score: number }[] }
export interface HybridResult { method: string; items: { movie: Movie; score: number; reason: string }[]; active: string[]; signalCount: number; matchedRatings: number }
export interface CardResult { movie: Movie; similarity?: number; reason?: string; preference?: Preference }
export interface GroupItem { movie:Movie; score:number; average:number; least:number; affinities:number[] }

export type OfferKind='flatrate'|'ads'|'free'|'rent'|'buy';
export interface Provider { id:number; name:string; logo:string|null }
