import { useEffect, useRef, useState } from 'react';
import { client } from './client';
import { entityLabel } from '../../web/knowledge_graph.mjs';
import type { AudienceItem, CardResult, Evidence, GraphItem, Movie, Preference, Profile, SimilarItem } from './types';

export const emptyPreference: Preference = { rating: null, watchlisted: false };
export const similarityLabel = (score: number) => `${Math.round(score * 100)}% similarity`;
const message = (error: unknown) => error instanceof Error ? error.message : 'Something went wrong';

export function Poster({ movie }: { movie: Movie }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [movie.poster_url]);
  return movie.poster_url && !failed ? <img className="poster" src={movie.poster_url} alt={`${movie.title} poster`} loading="lazy" onError={() => setFailed(true)} />
    : <div className="poster poster-fallback"><span>{movie.title}</span><small>{movie.source === 'demo' ? 'Demo film' : 'Poster unavailable'}</small></div>;
}

export function AudienceRating({ movie }: { movie: Movie }) {
  if (!movie.vote_count) return <span className="muted">Not yet rated</span>;
  return <div className="audience-rating"><span className="rating-stars-display" aria-hidden="true">★★★★★<span style={{width:`${Math.max(0, Math.min(100, movie.rating * 10))}%`}}>★★★★★</span></span><strong>{movie.rating.toFixed(1)}<small>/10</small></strong><span className="muted">{movie.vote_count.toLocaleString()} {movie.source === 'tmdb' ? 'TMDB' : 'demo'} votes</span></div>;
}

export function MovieCard({ item, onOpen }: { item: CardResult; onOpen: (id:number) => void }) {
  const {movie} = item;
  return <button className="movie-card" onClick={() => onOpen(movie.id)} aria-label={`View ${movie.title}`}>
    <div className="card-art"><Poster movie={movie}/>{movie.vote_count > 0 && <span className="card-rating">★ {movie.rating.toFixed(1)}</span>}</div>
    <div className="card-content"><h3>{movie.title}</h3><div className="card-meta">{movie.release_year ?? 'Year unknown'} <span>·</span> {movie.genres.slice(0,2).join(' · ') || 'Unclassified'}</div>
      {item.similarity !== undefined && <span className="match-label">{similarityLabel(item.similarity)}</span>}
      {item.preference && <span className="card-preference">{[item.preference.watchlisted && 'Watchlist', item.preference.rating && `★ ${item.preference.rating}/5`].filter(Boolean).join(' · ')}</span>}
      {item.reason && <p className="card-reason">{item.reason}</p>}
    </div>
  </button>;
}

export function EvidencePanel({ evidence }: { evidence: Evidence }) {
  const total = evidence.genre_contribution + evidence.plot_contribution;
  const genres = total ? Math.round(100 * evidence.genre_contribution / total) : 0;
  return <details className="evidence"><summary>Why this recommendation?</summary>
    {total > 0 && <><div className="evidence-meter" aria-hidden="true"><div style={{width:`${genres}%`}}/></div><p className="muted">Share of this similarity score: {genres}% genre features, {100-genres}% plot words.</p></>}
    {evidence.shared_genres.length > 0 && <p>Shared genres: {evidence.shared_genres.join(', ')}</p>}
    {evidence.shared_terms.length > 0 && <p>Shared plot words: {evidence.shared_terms.join(', ')}</p>}
    {evidence.sources.filter(s => s.overview_excerpt).map(s => <blockquote key={s.movie_id}><cite>{s.title} — {s.source === 'tmdb' ? 'TMDB' : 'Demo catalog'} synopsis excerpt</cite><p>{s.overview_excerpt}</p></blockquote>)}
  </details>;
}

export function MovieDialog({ id, profile, preference, onSave, onOpen, onClose }: {
  id:number; profile:Profile | null; preference:Preference; onSave:(id:number, pref:Preference)=>Promise<void>; onOpen:(id:number)=>void; onClose:()=>void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [movie, setMovie] = useState<Movie>();
  const [items, setItems] = useState<SimilarItem[]>([]);
  const [audience, setAudience] = useState<AudienceItem[]>([]);
  const [connections,setConnections]=useState<GraphItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [similarLoading, setSimilarLoading] = useState(true);
  const [error, setError] = useState('');
  const [similarError, setSimilarError] = useState('');
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState('');
  const [hover, setHover] = useState(0);
  useEffect(() => {
    dialog.current?.showModal();
    const controller = new AbortController();
    client.movie(id, controller.signal).then(m => { if (!controller.signal.aborted) setMovie(m); }).catch(e => { if (!controller.signal.aborted) setError(message(e)); }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    client.similar(id, controller.signal).then(r => { if (!controller.signal.aborted) setItems(r); }).catch(e => { if (!controller.signal.aborted) setSimilarError(message(e)); }).finally(() => { if (!controller.signal.aborted) setSimilarLoading(false); });
    client.audience(id, controller.signal).then(r => { if (!controller.signal.aborted) setAudience(r); }).catch(() => {});
    return () => controller.abort();
  }, [id]);
  useEffect(()=>{
    if(!movie)return;
    const controller=new AbortController();
    client.graph(movie,controller.signal).then(rows=>{if(!controller.signal.aborted)setConnections(rows);}).catch(()=>{});
    return()=>controller.abort();
  },[movie]);
  async function persist(next: Preference) {
    setSaving(true); setFeedback('');
    try { await onSave(id, next); setFeedback('Saved. Your recommendations are updated.'); }
    catch (e) { setFeedback(`Could not save: ${message(e)}`); }
    finally { setSaving(false); }
  }
  const labels = ['Not rated','Disliked','Below average','Neutral','Liked','Loved it'];
  return <dialog className="movie-dialog" ref={dialog} aria-labelledby="movie-title" onCancel={e=>{e.preventDefault();onClose();}}>
    <button className="dialog-close" aria-label="Close movie details" onClick={onClose}>×</button>
    {loading && <p className="dialog-loading" role="status">Loading movie details…</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {movie && <>
      <div className="detail-heading" style={movie.backdrop_url ? {backgroundImage:`linear-gradient(90deg, #12141cea, #12141c80), linear-gradient(0deg,#12141c,transparent),url("${movie.backdrop_url}")`} : undefined}>
        <Poster movie={movie}/><div className="detail-copy"><div className="meta-row"><span>{movie.release_year ?? 'Year unknown'}</span><span>{movie.source === 'tmdb' ? 'TMDB' : 'Demo film'}</span></div><h2 id="movie-title">{movie.title}</h2><div className="genre-row">{movie.genres.map(g=><span key={g}>{g}</span>)}</div><AudienceRating movie={movie}/><p>{movie.overview || 'No synopsis available.'}</p>{movie.details&&<div className="detail-metadata">{movie.details.runtime&&<p><strong>Runtime:</strong> {movie.details.runtime} min</p>}{movie.details.directors.length>0&&<p><strong>Directed by:</strong> {movie.details.directors.map(e=>e.name).join(', ')}</p>}{movie.details.cast.length>0&&<p><strong>Cast:</strong> {movie.details.cast.slice(0,6).map(e=>e.name).join(', ')}</p>}{movie.details.keywords.length>0&&<p><strong>Keywords:</strong> {movie.details.keywords.slice(0,8).map(e=>e.name).join(', ')}</p>}</div>}</div>
      </div>
      <div className="detail-body">
        <section className="preference-panel" aria-label="Your preferences"><div><h3>Your rating</h3>{profile ? <><div className="star-input" role="group" aria-label="Rate this movie out of 5 stars" onMouseLeave={()=>setHover(0)}>{[1,2,3,4,5].map(value=><button key={value} type="button" aria-label={`${value} ${value===1?'star':'stars'}: ${labels[value]}`} aria-pressed={preference.rating===value} disabled={saving} className={value<=(hover || preference.rating || 0) ? 'filled' : ''} onMouseEnter={()=>setHover(value)} onClick={()=>persist({...preference,rating:value})}>★</button>)}</div><div className="rating-caption">{preference.rating ? `${preference.rating}/5 · ${labels[preference.rating]}` : 'Not rated'} {preference.rating!==null && <button className="text-button" disabled={saving} onClick={()=>persist({...preference,rating:null})}>Clear</button>}</div></> : <p className="muted">Sign in to rate or save a movie.</p>}</div>
          {profile && <button className={`secondary ${preference.watchlisted?'selected':''}`} aria-pressed={preference.watchlisted} disabled={saving} onClick={()=>persist({...preference,watchlisted:!preference.watchlisted})}>{preference.watchlisted ? '✓ In your watchlist' : '+ Watchlist'}</button>}
          {feedback && <p className="preference-feedback" role="status">{feedback}</p>}</section>
        {audience.length > 0 && <section className="similar-section" aria-labelledby="audience-title"><h3 id="audience-title">Often liked together</h3><p className="muted">Films rated 4 stars or higher by the same historical MovieLens viewers, ranked by normalized audience overlap.</p><div className="similar-grid">{audience.map(item=><article className="similar-card" key={item.movie.id}><button className="similar-link" onClick={()=>onOpen(item.movie.id)} aria-label={`Audience match: ${item.movie.title}`}><Poster movie={item.movie}/><div><strong>{item.movie.title}</strong><small>{item.co_likes.toLocaleString()} shared positive ratings</small></div></button></article>)}</div><p className="muted" style={{marginTop:12,fontSize:12}}>MovieLens data: GroupLens Research, University of Minnesota (Harper &amp; Konstan, 2015). <a href="./movielens-license.txt" target="_blank" rel="noreferrer">Dataset license</a>. Historical overlap is not a prediction of enjoyment.</p></section>}
        {connections.length>0&&<section className="similar-section" aria-labelledby="graph-title"><h3 id="graph-title">Catalog connections</h3><p className="muted">Explore two-hop relationships through shared catalog genres, synopsis terms and available TMDB cast, directors and keywords.</p><div className="similar-grid">{connections.map(item=><article className="similar-card" key={item.movie.id}><button className="similar-link" onClick={()=>onOpen(item.movie.id)} aria-label={`Catalog connection: ${item.movie.title}`}><Poster movie={item.movie}/><div><strong>{item.movie.title}</strong><small>{item.paths.map(path=>`${entityLabel(path.kind)}: ${path.label}`).join(' · ')}</small></div></button></article>)}</div></section>}
        <section className="similar-section"><h3>Similar films</h3><p className="muted">Similarity measures catalog feature overlap, not the chance you will like the movie.</p>
          {similarLoading ? <p role="status">Finding related films…</p> : similarError ? <p role="alert" className="error">{similarError}</p> : !items.length ? <p className="muted">No similar films found in this catalog yet.</p> : <div className="similar-grid">{items.map(item=><article className="similar-card" key={item.movie.id}><button className="similar-link" onClick={()=>onOpen(item.movie.id)}><Poster movie={item.movie}/><div><strong>{item.movie.title}</strong><span className="match-label">{similarityLabel(item.similarity)}</span><small>{item.shared_genres.join(' · ') || item.shared_terms.join(' · ')}</small></div></button><EvidencePanel evidence={item.explanation}/></article>)}</div>}
        </section>
      </div>
    </>}
  </dialog>;
}
