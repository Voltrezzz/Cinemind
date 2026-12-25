import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { client, isDemo, isCatalog, isStatic } from './client';
import { AudienceRating, emptyPreference, MovieCard, MovieDialog, Poster } from './components';
import { GroupNight } from './GroupNight';
import { SocialPanel } from './SocialPanel';
import type { CardResult, CatalogStatus, DiscoveryState, Filters, Movie, PersonalItem, Preference, Preferences, Profile, SearchMode, Source, View } from './types';

const initialFilters: Filters = { q:'', genre:'', year:'', min_rating:'0', sort:'popular' };
const errorMessage = (e:unknown) => e instanceof Error ? e.message : 'Something went wrong';
const viewTitles: Record<View,string> = { discover:'Discover movies', semantic:'Search results', personal:'Recommended for you', library:'My library', watched:'Watched films', friends:'Friends' };

function personalReason(item: PersonalItem, personalized: boolean) {
  if (!personalized) return 'Suggested using catalog rating and popularity.';
  if (!item.evidence.length) return 'No overlapping preference signals; ranked by rating and popularity.';
  return item.evidence.map(({pair,direction,rating})=>`${direction==='positive'?'Boosted':'Lowered'} by ${pair.sources[0].title} (${rating===null?'watchlist':`${rating}/5`}): ${[...pair.shared_genres,...pair.shared_terms].slice(0,3).join(', ')}`).join('. ');
}

function Hero({ movie, source, onOpen }: {movie:Movie | null; source:Source; onOpen:(id:number)=>void}) {
  if (!movie) return <section className="hero hero-empty"><div className="hero-content"><h1>Find your next film<span>.</span></h1><p>Explore movies by genre, title or the kind of story you love.</p></div></section>;
  return <section className={`hero ${movie.backdrop_url ? 'with-backdrop' : ''}`} style={movie.backdrop_url ? {backgroundImage:`linear-gradient(90deg,#101116f7 0%,#101116b0 45%,#10111612 100%),linear-gradient(0deg,#101116 0%,transparent 40%),url("${movie.backdrop_url}")`} : undefined}>
    <div className="hero-content"><div className="hero-label">{source==='demo'?'Featured demo':'From your movie catalog'}</div><h1>{movie.title}</h1><div className="hero-meta">{movie.release_year ?? ''} {movie.genres.length>0 && <> · {movie.genres.join(' · ')}</>}</div><AudienceRating movie={movie}/><p className="hero-overview">{movie.overview || 'Explore the movie and discover related films.'}</p><button className="primary" onClick={()=>onOpen(movie.id)}>Explore film <span aria-hidden="true">↗</span></button></div>
    {!movie.backdrop_url && <div className="hero-art"><Poster movie={movie}/></div>}
  </section>;
}

export default function App() {
  const [catalog, setCatalog] = useState<CatalogStatus | null>(null);
  const [catalogError, setCatalogError] = useState('');
  const [source, setSource] = useState<Source>('tmdb');
  const [genres, setGenres] = useState<string[]>([]);
  const [hero, setHero] = useState<Movie|null>(null);
  const [view, setView] = useState<View>('discover');
  const [personalMode, setPersonalMode] = useState<'hybrid'|'content'|'matrix'|'learned'>('hybrid');
  const [draft, setDraft] = useState<Filters>(initialFilters);
  const [filters, setFilters] = useState<Filters>(initialFilters);
  const [semanticDraft, setSemanticDraft] = useState('');
  const [searchMode,setSearchMode]=useState<SearchMode>('hybrid');
  const [semanticQuery, setSemanticQuery] = useState({q:'', run:0,mode:'hybrid' as SearchMode});
  const discoveryState=useRef<DiscoveryState|null>(null);
  const [discoveryLog,setDiscoveryLog]=useState<{request:string;answer:string}[]>([]);
  const [suggestion,setSuggestion]=useState<{q:string;target:'discovery'|'title'}|null>(null);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);
  const [total, setTotal] = useState(0);
  const [results, setResults] = useState<CardResult[]>([]);
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const [profile, setProfile] = useState<Profile|null>(null);
  const [profileReady, setProfileReady] = useState(false);
  const [preferences, setPreferences] = useState<Preferences>({});
  const [revision, setRevision] = useState(0);
  const [authOpen, setAuthOpen] = useState(false);
  const [authError, setAuthError] = useState('');
  const [authBusy, setAuthBusy] = useState(false);
  const [selected, setSelected] = useState<number|null>(null);
  const [catalogAttempt, setCatalogAttempt] = useState(0);

  // The real catalog is always preferred when available. Fictional records are
  // visible only in an explicitly labeled, selected demo catalog.
  useEffect(()=>{
    const controller = new AbortController();
    setCatalogError('');
    client.status(controller.signal).then(info=>{
      if (controller.signal.aborted) return;
      setCatalog(info); setSource(info.active_source ?? 'tmdb');
    }).catch(e=>{if (!controller.signal.aborted) setCatalogError(errorMessage(e));});
    return ()=>controller.abort();
  },[catalogAttempt]);

  useEffect(()=>{
    let stopped=false;
    client.profile().then(async p=>{
      if (stopped) return;
      if (p) {
        const items = await client.library();
        if(stopped) return;
        setPreferences(Object.fromEntries(items.map(({movie,rating,watchlisted,seen})=>[movie.id,{rating,watchlisted,seen:seen??false}])));
      }
      setProfile(p);
    }).catch(e=>{if(!stopped)setAuthError(errorMessage(e));}).finally(()=>{if(!stopped)setProfileReady(true);});
    return ()=>{stopped=true;};
  },[]);

  useEffect(()=>{
    if (!catalog) return;
    const controller = new AbortController();
    setGenres([]);setHero(null);
    client.genres(source,controller.signal).then(items=>{if(!controller.signal.aborted)setGenres(items);}).catch(()=>{});
    client.movies(source,initialFilters,1,controller.signal).then(data=>{if(!controller.signal.aborted)setHero(data.items[0]??null);}).catch(()=>{});
    return ()=>controller.abort();
  },[catalog,source]);

  const profileRevision = (view==='library'||view==='personal'||view==='watched') ? revision : 0;
  useEffect(()=>{
    if (!catalog) return;
    const controller=new AbortController();
    const active=()=>!controller.signal.aborted;
    setBusy(true);setStatus('Loading…');setResults([]);setTotalPages(0);setTotal(0);setSuggestion(null);
    async function load(){
      if(view==='discover') {
        const data=await client.movies(source,filters,page,controller.signal);
        if(!active()) return;
        setResults(data.items.map(movie=>({movie})));setTotal(data.total);setTotalPages(data.total_pages);
        setStatus(data.items.length?'':!catalog?.counts[source] && source==='tmdb'?'No real movies imported yet. Configure your TMDB token and import movies, then refresh the catalog.':'No movies match your filters.');
        if(!data.items.length&&filters.q){const q=await client.suggest(source,filters.q,controller.signal);if(active()&&q)setSuggestion({q,target:'title'});}
      } else if(view==='semantic') {
        const data=await client.discover(source,semanticQuery.q,discoveryState.current,semanticQuery.mode,s=>{if(active())setStatus(s);},controller.signal);
        if(!active())return;
        discoveryState.current=data.state;
        if(data.suggestion)setSuggestion({q:data.suggestion,target:'discovery'});
        setDiscoveryLog(log=>[...log,{request:semanticQuery.q,answer:data.answer}].slice(-4));
        setResults(data.items);setTotal(data.items.length);setStatus(data.mode==='lexical-fallback'?'Showing keyword results. The AI model may still be warming; try Hybrid again later.':data.truncated?'Local search limited to 2,000 popular titles.':'');
      } else if(view==='friends') {
        setStatus('');return;
      } else if(view==='library'||view==='watched') {
        const items=(await client.library()).filter(item=>item.movie.source===source&&(view!=='watched'||item.seen));
        if(!active())return;
        setResults(items.map(({movie,rating,watchlisted,seen})=>({movie,preference:{rating,watchlisted,seen}})));setTotal(items.length);setStatus(items.length?'':view==='watched'?'Mark a movie as seen to start tracking your films.':'Rate, watch or save a movie to start your library.');
      } else if(personalMode==='learned' && source==='tmdb' && catalog?.learned_available) {
        const data=await client.learned();
        if(!active())return;
        setResults(data.items.map(({movie,reason})=>({movie,reason})));setTotal(data.items.length);
        setStatus(!data.items.length?'No unseen movies left in this catalog.':data.active.length>1?'Learning to rank orders films using a model trained on historical preferences. Your ranking is computed in this browser.':'Popular films to start. Rate or save movies to activate the learned ranker.');
      } else if(personalMode==='hybrid' && source==='tmdb' && catalog?.hybrid_available) {
        const data=await client.hybrid();
        if(!active())return;
        setResults(data.items.map(({movie,reason})=>({movie,reason})));setTotal(data.items.length);
        setStatus(!data.items.length?'No unseen movies left in this catalog.':data.active.length>1?`Hybrid recommendations use ${data.active.length} available signals. Missing audience or learned factors do not exclude movies. Your ranking is computed in this browser.`:'Popular films to start. Rate or save movies to personalize your hybrid recommendations.');
      } else if(personalMode==='matrix' && source==='tmdb' && catalog?.matrix_available) {
        const data=await client.matrix();
        if(!active())return;
        setResults(data.items.map(item=>({movie:item.movie,reason:'Learned audience taste match from your ratings.'})));setTotal(data.items.length);
        setStatus(!data.ready?`Rate at least two MovieLens-mapped films to unlock learned taste (${data.matchedRatings} matched). Content recommendations are still available.`:data.items.length?`Learned taste from ${data.matchedRatings} matched ratings. Your preference vector stays in this browser.`:'No unseen films with learned factors.');
      } else {
        const data=await client.personalized(source);
        if(!active())return;
        setResults(data.items.map(item=>({movie:item.movie,reason:personalReason(item,data.personalized)})));setTotal(data.items.length);
        setStatus(!data.items.length?'No unseen films in this catalog.':data.personalized?'Ranked using your ratings, watchlist and movie metadata.':'Popular, highly rated films to get you started.');
      }
    }
    load().catch(e=>{if(active())setStatus(view==='semantic'?`Semantic search unavailable: ${errorMessage(e)}. Regular search still works.`:errorMessage(e));}).finally(()=>{if(active())setBusy(false);});
    return ()=>controller.abort();
  },[catalog,source,view,filters,page,semanticQuery,profileRevision,personalMode]);

  function navigate(next:View) {
    if((next==='library'||next==='personal'||next==='watched'||next==='friends')&&!profile){setAuthOpen(true);return;}
    if(next==='semantic') { document.getElementById('meaning-query')?.focus(); return; }
    setPage(1);setView(next);
  }
  function changeSource(next:Source) {
    discoveryState.current=null;setDiscoveryLog([]);setSource(next);setDraft(initialFilters);setFilters(initialFilters);setPage(1);setView('discover');
  }
  function search(e:FormEvent<HTMLFormElement>){e.preventDefault();setFilters({...draft});setPage(1);setView('discover');}
  function semanticSearch(e:FormEvent<HTMLFormElement>){e.preventDefault();if(!semanticDraft.trim())return;setSemanticQuery(({run})=>({q:semanticDraft.trim(),run:run+1,mode:searchMode}));setSemanticDraft('');setView('semantic');}
  function resetDiscovery(){discoveryState.current=null;setDiscoveryLog([]);setSemanticDraft('');setSuggestion(null);setView('discover');}
  function useSuggestion(){if(!suggestion)return;const {q,target}=suggestion;setSuggestion(null);if(target==='title'){setDraft(d=>({...d,q}));setFilters(f=>({...f,q}));setPage(1);setView('discover');}else{setSemanticDraft('');setSemanticQuery(({run})=>({q,run:run+1,mode:searchMode}));setView('semantic');}}
  async function save(id:number,pref:Preference){
    await client.save(id,pref);
    setPreferences(current=>{
      const next={...current};
      if(pref.rating===null&&!pref.watchlisted&&!pref.seen)delete next[id];else next[id]=pref;
      return next;
    });setRevision(x=>x+1);
  }
  async function auth(e:FormEvent<HTMLFormElement>){
    e.preventDefault();setAuthBusy(true);setAuthError('');
    const form=e.currentTarget; const data=new FormData(form);
    const submitter=(e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement|null;
    try {
      const p=await client.auth(submitter?.value==='register'?'register':'login',String(data.get('username')),String(data.get('password')));
      const items=await client.library();setPreferences(Object.fromEntries(items.map(({movie,rating,watchlisted,seen})=>[movie.id,{rating,watchlisted,seen:seen??false}])));
      setProfile(p);setRevision(x=>x+1);form.reset();setAuthOpen(false);
    }catch(e){setAuthError(errorMessage(e));}finally{setAuthBusy(false);}
  }
  async function signOut(){
    try{await client.signOut();setProfile(null);setPreferences({});setView('discover');setPage(1);setAuthOpen(false);}
    catch(e){setAuthError(errorMessage(e));}
  }
  const catalogLabel=source==='tmdb'?'TMDB catalog':'Fictional demo';

  return <>
    <header className="topbar"><button className="wordmark" onClick={()=>navigate('discover')} aria-label="Cinemind home">cine<span>mind</span><b>.</b></button>
      <nav aria-label="Main navigation"><button className={view==='discover'?'active':''} onClick={()=>navigate('discover')}>Discover</button><button className={view==='semantic'?'active':''} onClick={()=>navigate('semantic')}>AI search</button><button className={view==='personal'?'active':''} onClick={()=>navigate('personal')}>For you</button><button className={view==='library'?'active':''} onClick={()=>navigate('library')}>My library</button><button className={view==='watched'?'active':''} onClick={()=>navigate('watched')}>Watched</button><button className={view==='friends'?'active':''} onClick={()=>navigate('friends')}>Friends</button></nav>
      <div className="header-actions">{catalog&&<label className="source-select"><span className="sr-only">Catalog source</span><select value={source} onChange={e=>changeSource(e.target.value as Source)} disabled={isStatic}><option value="tmdb" disabled={isDemo}>TMDB · {catalog.counts.tmdb}</option>{!isCatalog&&<option value="demo">Demo · {catalog.counts.demo}</option>}</select></label>}<button className="account-button" onClick={()=>setAuthOpen(a=>!a)} aria-expanded={authOpen} disabled={!profileReady}>{profile?profile.username:'Sign in'}</button></div></header>
    {authOpen&&<section className="account-panel" aria-label="Account"><h2>{profile?`Your profile`:'Sign in to Cinemind'}</h2>{profile?<><p>{isStatic?'Your preferences stay in this browser. No account is created.':`Signed in as ${profile.username}`}</p>{!isStatic&&<button className="secondary" onClick={signOut}>Sign out</button>}</>:<form onSubmit={auth}><label>Username<input name="username" autoComplete="username" minLength={3} maxLength={32} required/></label><label>Password<input name="password" type="password" autoComplete="current-password" maxLength={128} required/></label><small>New passwords must be at least 12 characters.</small><div className="button-row"><button className="primary" type="submit" value="login" disabled={authBusy}>Sign in</button><button className="secondary" type="submit" value="register" disabled={authBusy}>Create account</button></div></form>}{authError&&<p className="error" role="alert">{authError}</p>}</section>}
    <main>
      {catalogError&&<div className="notice" role="alert">Catalog connection failed: {catalogError}. <button className="text-button" onClick={()=>setCatalogAttempt(n=>n+1)}>Retry</button></div>}
      {!catalog&&!catalogError&&<p className="notice" role="status">Connecting to the catalog…</p>}
      {catalog&&source==='demo'&&<div className="notice">Fictional demo catalog. No real TMDB movies are displayed. {!isDemo&&<button className="text-button" onClick={()=>changeSource('tmdb')}>Switch to real movies</button>}</div>}
      {catalog&&source==='tmdb'&&catalog.counts.tmdb===0&&<div className="notice">No TMDB movies imported. Add your API Read Access Token to the private server configuration, import movies, then <button className="text-button" onClick={()=>setCatalogAttempt(n=>n+1)}>refresh catalog</button>. No fake titles are substituted here.</div>}
      {isCatalog&&catalog?.updated_at&&<div className="notice">Real TMDB movies · Catalog refreshed {new Date(catalog.updated_at).toLocaleDateString(undefined,{year:"numeric",month:"short",day:"numeric"})}. Your ratings and watchlist stay in this browser.</div>}
      <Hero movie={hero} source={source} onOpen={setSelected}/>
      {(isStatic||(source==='tmdb'&&catalog?.snapshot_available))&&catalog&&view==='discover'&&<GroupNight onOpen={setSelected}/>}
      <section className="discover-tools" aria-label="Search Cinemind"><form className="meaning-form" onSubmit={semanticSearch}><label htmlFor="meaning-query"><span className="sparkle" aria-hidden="true">✦</span> Search by keyword or meaning</label><div className="meaning-row"><input id="meaning-query" maxLength={500} required placeholder="A mind-bending film about a message from the future" value={semanticDraft} onChange={e=>setSemanticDraft(e.target.value)}/><button className="primary" type="submit" disabled={!catalog}>AI search</button></div><div className="search-options"><label htmlFor="search-mode">Retrieval method <select id="search-mode" value={searchMode} onChange={e=>setSearchMode(e.target.value as SearchMode)}><option value="hybrid">Hybrid AI search</option><option value="lexical">Keywords only (offline)</option></select></label><small>Try “space adventure after 2010, rating &gt;= 7, no horror”. Hybrid prepares a local model in the background; keyword results appear if it is not ready.</small></div>{discoveryLog.length>0&&<div className="discovery-history" aria-label="Discovery conversation" aria-live="polite">{discoveryLog.map((turn,i)=><div className="discovery-turn" key={i}><strong>{turn.request}</strong><p>{turn.answer}</p></div>)}<div className="discovery-actions"><small>Follow up with “more”, “why first”, “more like [title]”, or “after 2015”.</small><button className="text-button" type="button" onClick={resetDiscovery}>Start over</button></div></div>}</form>
        <form className="filters" onSubmit={search}><label className="title-search">Title or keyword<input type="search" maxLength={200} placeholder="Search movies" value={draft.q} onChange={e=>setDraft({...draft,q:e.target.value})}/></label><label>Genre<select value={draft.genre} onChange={e=>setDraft({...draft,genre:e.target.value})}><option value="">All genres</option>{genres.map(g=><option key={g}>{g}</option>)}</select></label><label>Year<input type="number" min={1870} max={2200} placeholder="Any" value={draft.year} onChange={e=>setDraft({...draft,year:e.target.value})}/></label><label>Min. rating<select value={draft.min_rating} onChange={e=>setDraft({...draft,min_rating:e.target.value})}>{['0','6','7','8','9'].map(r=><option value={r} key={r}>{r==='0'?'Any':`${r}+`}</option>)}</select></label><label>Sort<select value={draft.sort} onChange={e=>setDraft({...draft,sort:e.target.value as Filters['sort']})}><option value="popular">Most voted</option><option value="rating">Rating</option><option value="newest">Newest</option><option value="title">Title</option></select></label><button className="secondary" type="submit">Explore</button></form></section>
      {view==='friends'?<SocialPanel onOpen={setSelected}/>:<section className="results" aria-labelledby="results-title"><div className="section-heading"><div><p className="catalog-caption">{catalogLabel}</p><h2 id="results-title">{viewTitles[view]}</h2></div><span className="muted">{total} {total===1?'movie':'movies'}</span></div>{view==="personal"&&(catalog?.matrix_available||catalog?.hybrid_available)&&<div className="personal-model"><label>Recommendation method <select value={!catalog?.hybrid_available&&personalMode==="hybrid"?"content":personalMode} onChange={e=>setPersonalMode(e.target.value as typeof personalMode)}>{catalog?.hybrid_available&&<option value="hybrid">Hybrid recommendations</option>}{catalog?.learned_available&&<option value="learned">Learning to rank (experimental)</option>}<option value="content">Content taste</option>{catalog?.matrix_available&&<option value="matrix">Learned audience taste</option>}</select></label>{(personalMode==="matrix"||(personalMode==="learned"&&catalog?.learned_available)||(personalMode==="hybrid"&&catalog?.hybrid_available))&&<a href="./movielens-license.txt" target="_blank" rel="noreferrer">MovieLens dataset license and attribution</a>}</div>}<p className="status" role="status">{status}</p>{suggestion&&<p className="spelling-suggestion">Did you mean? <button className="text-button" onClick={useSuggestion}>{suggestion.q}</button></p>}<div className="movie-grid" aria-busy={busy}>{results.map(item=><MovieCard key={item.movie.id} item={item} onOpen={setSelected}/>)}</div>{view==='discover'&&totalPages>1&&<nav className="pagination" aria-label="Movie pages"><button className="secondary" onClick={()=>setPage(p=>p-1)} disabled={page<=1}>Previous</button><span>{page} / {totalPages}</span><button className="secondary" onClick={()=>setPage(p=>p+1)} disabled={page>=totalPages}>Next</button></nav>}</section>}
    </main>
    <footer><strong>cinemind.</strong><span>{isDemo?'Offline fictional preview.':'This product uses the TMDB API but is not endorsed or certified by TMDB.'}</span><a href="https://www.themoviedb.org/" target="_blank" rel="noreferrer">{!isDemo&&<img width="82" height="26" style={{objectFit:"contain",verticalAlign:"middle",marginRight:8}} src="https://www.themoviedb.org/assets/2/v4/logos/v2/blue_short-8e7b30f73a4020692ccca9c88bafe5dcb6f8a62a4c6bc55cd9ba82bb2cd95f6c.svg" alt="TMDB"/>}The Movie Database ↗</a></footer>
    {selected!==null&&<MovieDialog key={selected} id={selected} profile={profile} preference={preferences[selected]??emptyPreference} onSave={save} onOpen={setSelected} onClose={()=>setSelected(null)}/>}
  </>;
}
