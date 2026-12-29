import { useTrailer, WatchOptions } from './FilmMedia';
import { useEffect, useRef, useState } from 'react';
import { client, isDemo } from './client';
import { entityLabel } from '../../web/knowledge_graph.mjs';
import type { AudienceItem, CardResult, Evidence, GraphItem, Movie, Preference, Profile, SimilarItem, CommunityRatings, Friend, FriendRating } from './types';

export const emptyPreference: Preference = { rating: null, watchlisted: false, seen:false };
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
      {item.preference && <span className="card-preference">{[item.preference.seen && 'Watched', item.preference.watchlisted && 'Watchlist', item.preference.rating && `★ ${item.preference.rating}/5`].filter(Boolean).join(' · ')}</span>}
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

function RatingStars({value,disabled,onChange}:{value:number|null;disabled:boolean;onChange:(value:number)=>void}){
  const [hover,setHover]=useState<number|null>(null);
  return <div className="half-star-input" role="group" aria-label="Rate this movie out of 5 stars" onMouseLeave={()=>setHover(null)}>
    {Array.from({length:5},(_,i)=>{
      const full=i+1,half=i+.5,fill=Math.max(0,Math.min(1,(hover??value??0)-i))*100;
      return <div className="split-star" key={full}><span className="star-base" aria-hidden="true">★<span className="star-fill" style={{width:`${fill}%`}}>★</span></span>
        <button className="star-target star-half" type="button" aria-label={`${half} stars`} aria-pressed={value===half} disabled={disabled} onMouseEnter={()=>setHover(half)} onClick={()=>onChange(half)}/>
        <button className="star-target star-full" type="button" aria-label={`${full} ${full===1?'star':'stars'}: ${['Disliked','Below average','Neutral','Liked','Loved it'][i]}`} aria-pressed={value===full} disabled={disabled} onMouseEnter={()=>setHover(full)} onClick={()=>onChange(full)}/>
      </div>;
    })}
  </div>;
}

function CommunityRatingChart({data,failed,loading}:{data:CommunityRatings|null;failed:boolean;loading:boolean}){
  if(isDemo||(!loading&&!failed&&!data))return <section className="community-chart"><h3>Cinemind community ratings</h3><p className="muted">Shared ratings require the online account service. The TMDB audience rating above is separate.</p></section>;
  if(failed)return <section className="community-chart"><h3>Cinemind community ratings</h3><p className="muted">Community ratings could not be loaded.</p></section>;
  if(!data)return <section className="community-chart"><h3>Cinemind community ratings</h3><p className="muted">Loading ratings.</p></section>;
  const maximum=Math.max(1,...data.distribution.map(row=>row.count));
  return <section className="community-chart" aria-label="Cinemind community rating distribution">
    <div className="section-heading"><h3>Cinemind community ratings</h3>{data.mean!==null&&<strong className="community-mean">{data.mean.toFixed(2)} / 5</strong>}</div>
    <p className="muted">{data.count?`${data.count} ${data.count===1?'rating':'ratings'} · Mean of member ratings`:'No Cinemind ratings yet. Be the first to rate this film.'}</p>
    {data.count>0&&<div className="rating-distribution" role="img" aria-label={data.distribution.map(row=>`${row.rating} stars: ${row.count} ratings`).join(', ')}>
      {data.distribution.map(row=><div className="rating-column" key={row.rating}><span className="bar-count">{row.count}</span><div className="bar-area"><div className={`rating-bar ${row.count===maximum?'peak':''}`} style={{height:`${row.count/maximum*100}%`}}/></div><span>{row.rating}</span></div>)}
    </div>}
  </section>;
}

export function MovieDialog({ id, profile, preference, onSave, onOpen, onClose, onRequireAuth }: {
  id:number; profile:Profile | null; preference:Preference; onSave:(id:number, pref:Preference)=>Promise<void>; onOpen:(id:number)=>void; onClose:()=>void; onRequireAuth:(id:number)=>void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [movie, setMovie] = useState<Movie>();
  const trailer = useTrailer(movie);
  const [items, setItems] = useState<SimilarItem[]>([]);
  const [audience, setAudience] = useState<AudienceItem[]>([]);
  const [connections,setConnections]=useState<GraphItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [similarLoading, setSimilarLoading] = useState(true);
  const [error, setError] = useState('');
  const [similarError, setSimilarError] = useState('');
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState('');
  const [community,setCommunity]=useState<CommunityRatings|null>(null);
  const [communityLoading,setCommunityLoading]=useState(true);
  const [communityError,setCommunityError]=useState(false);
  const [friends,setFriends]=useState<Friend[]>([]);
  const [friendRatings,setFriendRatings]=useState<FriendRating[]>([]);
  const [recipient,setRecipient]=useState('');
  const [suggesting,setSuggesting]=useState(false);
  function updateCommunity(signal?:AbortSignal){client.communityRatings(id,signal).then(result=>{if(!signal?.aborted){setCommunity(result);setCommunityError(false);}}).catch(()=>{if(!signal?.aborted)setCommunityError(true);}).finally(()=>{if(!signal?.aborted)setCommunityLoading(false);});}
  useEffect(() => {
    dialog.current?.showModal();
    const controller = new AbortController();
    client.movie(id, controller.signal).then(m => { if (!controller.signal.aborted) setMovie(m); }).catch(e => { if (!controller.signal.aborted) setError(message(e)); }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    client.similar(id, controller.signal).then(r => { if (!controller.signal.aborted) setItems(r); }).catch(e => { if (!controller.signal.aborted) setSimilarError(message(e)); }).finally(() => { if (!controller.signal.aborted) setSimilarLoading(false); });
    updateCommunity(controller.signal);
    client.audience(id, controller.signal).then(r => { if (!controller.signal.aborted) setAudience(r); }).catch(() => {});
    return () => controller.abort();
  }, [id]);
  useEffect(()=>{
    if(!movie)return;
    const controller=new AbortController();
    client.graph(movie,controller.signal).then(rows=>{if(!controller.signal.aborted)setConnections(rows);}).catch(()=>{});
    return()=>controller.abort();
  },[movie]);
  useEffect(()=>{let active=true;setFriends([]);setRecipient('');if(!isDemo&&profile)client.social().then(data=>{if(active)setFriends(data.friends.filter(f=>f.status==='accepted'));}).catch(()=>{});return()=>{active=false;};},[profile]);
  useEffect(()=>{const controller=new AbortController();setFriendRatings([]);if(profile&&!isDemo)client.friendRatings(id,controller.signal).then(rows=>{if(!controller.signal.aborted)setFriendRatings(rows);}).catch(()=>{});return()=>controller.abort();},[id,profile]);
  async function sendSuggestion(){setSuggesting(true);try{await client.suggestFilm(recipient,id);setFeedback('Film suggestion sent.');}catch(e){setFeedback(message(e));}finally{setSuggesting(false);}}
  async function persist(next: Preference) {
    setSaving(true); setFeedback('');
    try { await onSave(id, next); if(profile){updateCommunity();setFeedback('Saved. Your recommendations are updated.');}else setFeedback(next.rating===null?'Rating draft cleared.':'Rating drafted on this tab. Sign in to save it to your account.'); }
    catch (e) { setFeedback(`Could not save: ${message(e)}`); }
    finally { setSaving(false); }
  }

  return <dialog className="movie-dialog" ref={dialog} aria-labelledby="movie-title" onCancel={e=>{e.preventDefault();onClose();}}>
    <button className="dialog-close" aria-label="Close movie details" onClick={onClose}>×</button>
    {loading && <p className="dialog-loading" role="status">Loading movie details…</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {movie && <>
      {trailer.show&&<div className="detail-player">{trailer.player}{trailer.controls}</div>}
      <div className="detail-heading" style={movie.backdrop_url ? {backgroundImage:`linear-gradient(90deg, #12141cea, #12141c80), linear-gradient(0deg,#12141c,transparent),url("${movie.backdrop_url}")`} : undefined}>
        <Poster movie={movie}/><div className="detail-copy"><div className="meta-row"><span>{movie.release_year ?? 'Year unknown'}</span><span>{movie.source === 'tmdb' ? 'TMDB' : 'Demo film'}</span></div><h2 id="movie-title">{movie.title}</h2><div className="genre-row">{movie.genres.map(g=><span key={g}>{g}</span>)}</div><AudienceRating movie={movie}/>{!trailer.show&&trailer.controls}<p>{movie.overview || 'No synopsis available.'}</p>{movie.details&&<div className="detail-metadata">{movie.details.runtime&&<p><strong>Runtime:</strong> {movie.details.runtime} min</p>}{movie.details.directors.length>0&&<p><strong>Directed by:</strong> {movie.details.directors.map(e=>e.name).join(', ')}</p>}{movie.details.cast.length>0&&<p><strong>Cast:</strong> {movie.details.cast.slice(0,6).map(e=>e.name).join(', ')}</p>}{movie.details.keywords.length>0&&<p><strong>Keywords:</strong> {movie.details.keywords.slice(0,8).map(e=>e.name).join(', ')}</p>}</div>}</div>
      </div>
      <div className="detail-body">
        <WatchOptions movie={movie}/>
        <section className="preference-panel" aria-label="Your preferences"><div><h3>Your rating</h3><RatingStars value={preference.rating} disabled={saving} onChange={rating=>persist({...preference,rating})}/><div className="rating-caption">{preference.rating!==null ? `${preference.rating}/5` : 'Not rated'} {preference.rating!==null && <button className="text-button" disabled={saving} onClick={()=>persist({...preference,rating:null})}>Clear</button>}</div>{!profile&&<div className="guest-rating"><p className="muted">Choose your stars now. This draft stays private until you sign in.</p><button className="secondary" onClick={()=>onRequireAuth(id)}>Save to account</button></div>}</div>
          {profile && <button className={`secondary ${preference.watchlisted?'selected':''}`} aria-pressed={preference.watchlisted} disabled={saving} onClick={()=>persist({...preference,watchlisted:!preference.watchlisted})}>{preference.watchlisted ? '✓ In your watchlist' : '+ Watchlist'}</button>}
          {profile && <button className={`secondary ${preference.seen?'selected':''}`} aria-pressed={!!preference.seen} disabled={saving} onClick={()=>persist({...preference,seen:!preference.seen})}>{preference.seen?'✓ Seen this film':'Seen this film'}</button>}
          {friends.length>0&&<div className="suggest-film"><label>Suggest to a friend<select value={recipient} onChange={e=>setRecipient(e.target.value)}><option value="">Choose friend</option>{friends.map(f=><option key={f.username}>{f.username}</option>)}</select></label><button className="secondary" disabled={!recipient||suggesting} onClick={sendSuggestion}>Send suggestion</button></div>}
          {feedback && <p className="preference-feedback" role="status">{feedback}</p>}</section>
        <CommunityRatingChart data={community} failed={communityError} loading={communityLoading}/>
        {friendRatings.length>0&&profile&&<section className="film-friends" aria-label="Friends who rated this film"><div className="section-heading"><h3>Friends' ratings</h3><span className="muted">{friendRatings.length} {friendRatings.length===1?'friend':'friends'}</span></div><div className="film-friend-list">{friendRatings.map(friend=><article key={friend.username} className="film-friend"><span className="avatar" aria-hidden="true">{friend.username.slice(0,2).toUpperCase()}</span><div><strong>@{friend.username}</strong><small><span className="friend-stars" aria-hidden="true">★</span> {friend.rating.toFixed(1)} / 5</small></div></article>)}</div></section>}
        {movie.source==='tmdb'&&<section className="tmdb-reviews" aria-label="TMDB reviews"><div className="section-heading"><h3>TMDB community reviews</h3><a href={`https://www.themoviedb.org/movie/${movie.id}/reviews`} target="_blank" rel="noreferrer">View on TMDB ↗</a></div>{movie.details?.reviews?.length?<div className="review-list">{movie.details.reviews.map((r,i)=><article className="review-card" key={r.id+':'+i}><div className="review-heading"><span className="avatar" aria-hidden="true">{r.author.slice(0,2).toUpperCase()}</span><div><strong>{r.author}</strong>{r.date&&<small>{r.date}</small>}</div>{r.rating!==null&&<span className="review-score">★ {r.rating}/10</span>}</div><p>{r.excerpt}</p></article>)}</div>:<p className="muted">{movie.details?.reviews?'No review previews available for this film.':'Review previews have not been refreshed for this film.'}</p>}</section>}
        {audience.length > 0 && <section className="similar-section" aria-labelledby="audience-title"><h3 id="audience-title">Often liked together</h3><p className="muted">Films rated 4 stars or higher by the same historical MovieLens viewers, ranked by normalized audience overlap.</p><div className="similar-grid">{audience.map(item=><article className="similar-card" key={item.movie.id}><button className="similar-link" onClick={()=>onOpen(item.movie.id)} aria-label={`Audience match: ${item.movie.title}`}><Poster movie={item.movie}/><div><strong>{item.movie.title}</strong><small>{item.co_likes.toLocaleString()} shared positive ratings</small></div></button></article>)}</div><p className="muted" style={{marginTop:12,fontSize:12}}>MovieLens data: GroupLens Research, University of Minnesota (Harper &amp; Konstan, 2015). <a href="./movielens-license.txt" target="_blank" rel="noreferrer">Dataset license</a>. Historical overlap is not a prediction of enjoyment.</p></section>}
        {connections.length>0&&<section className="similar-section" aria-labelledby="graph-title"><h3 id="graph-title">Catalog connections</h3><p className="muted">Explore two-hop relationships through shared catalog genres, synopsis terms and available TMDB cast, directors and keywords.</p><div className="similar-grid">{connections.map(item=><article className="similar-card" key={item.movie.id}><button className="similar-link" onClick={()=>onOpen(item.movie.id)} aria-label={`Catalog connection: ${item.movie.title}`}><Poster movie={item.movie}/><div><strong>{item.movie.title}</strong><small>{item.paths.map(path=>`${entityLabel(path.kind)}: ${path.label}`).join(' · ')}</small></div></button></article>)}</div></section>}
        <section className="similar-section"><h3>Similar films</h3><p className="muted">Similarity measures catalog feature overlap, not the chance you will like the movie.</p>
          {similarLoading ? <p role="status">Finding related films…</p> : similarError ? <p role="alert" className="error">{similarError}</p> : !items.length ? <p className="muted">No similar films found in this catalog yet.</p> : <div className="similar-grid">{items.map(item=><article className="similar-card" key={item.movie.id}><button className="similar-link" onClick={()=>onOpen(item.movie.id)}><Poster movie={item.movie}/><div><strong>{item.movie.title}</strong><span className="match-label">{similarityLabel(item.similarity)}</span><small>{item.shared_genres.join(' · ') || item.shared_terms.join(' · ')}</small></div></button><EvidencePanel evidence={item.explanation}/></article>)}</div>}
        </section>
      </div>
    </>}
  </dialog>;
}
