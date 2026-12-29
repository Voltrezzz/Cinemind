import { TasteShelf } from './TasteShelf';
import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { client, isDemo, isCatalog, isStatic } from './client';
import { emptyPreference, MovieCard, MovieDialog } from './components';
import { featuredMovies, HeroCarousel } from './HeroCarousel';
import { GroupNight } from './GroupNight';
import { SocialPanel } from './SocialPanel';
import { AccountPanel } from './AccountPanel';
import { Avatar, ProfilePage } from './ProfilePage';
import { readGuestRatings, storeGuestRatings } from './guestRatings';
import type { CardResult, CatalogStatus, DiscoveryState, Filters, Movie, PersonalItem, Preference, Preferences, Profile, SearchMode, Source, View } from './types';

const initialFilters: Filters = { q:'', genre:'', year:'', min_rating:'0', sort:'popular' };
const errorMessage = (e:unknown) => e instanceof Error ? e.message : 'Something went wrong';
const viewTitles: Record<View,string> = { discover:'Discover movies', personal:'Recommended for you', library:'My library', watched:'Watched films', friends:'Friends', profile:'Your profile' };

function personalReason(item: PersonalItem, personalized: boolean) {
  if (!personalized) return 'Suggested using catalog rating and popularity.';
  if (!item.evidence.length) return 'No overlapping preference signals; ranked by rating and popularity.';
  return item.evidence.map(({pair,direction,rating})=>`${direction==='positive'?'Boosted':'Lowered'} by ${pair.sources[0].title} (${rating===null?'watchlist':`${rating}/5`}): ${[...pair.shared_genres,...pair.shared_terms].slice(0,3).join(', ')}`).join('. ');
}

export default function App() {
  const [catalog, setCatalog] = useState<CatalogStatus | null>(null);
  const [catalogError, setCatalogError] = useState('');
  const [source, setSource] = useState<Source>('tmdb');
  const [genres, setGenres] = useState<string[]>([]);
  const [heroMovies, setHeroMovies] = useState<Movie[]>([]);
  const [view, setView] = useState<View>('discover');
  const [discoverMode, setDiscoverMode] = useState<'catalog'|'semantic'>('catalog');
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
  const [guestRatings,setGuestRatings]=useState(readGuestRatings);
  const [claimNotice,setClaimNotice]=useState('');
  const [revision, setRevision] = useState(0);
  const [authOpen, setAuthOpen] = useState(false);
  const [authError, setAuthError] = useState('');
  const [authBusy, setAuthBusy] = useState(false);
  const [authNotice,setAuthNotice]=useState('');
  const [accountsConfigured,setAccountsConfigured]=useState<boolean|null>(null);
  const [accountEpoch,setAccountEpoch]=useState(0);
  const pendingMovie=useRef<number|null>(null);
  const pendingView=useRef<View|null>(null);
  const accountIdentity=useRef<string|null>(null);
  const authAction=useRef(false);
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
    client.accountsConfigured().then(value=>{if(!stopped)setAccountsConfigured(value);}).catch(e=>{if(!stopped){setAccountsConfigured(false);setAuthError(errorMessage(e));}});
    client.profile().then(async p=>{
      if (stopped) return;
      if (p) {
        const items = await client.library();
        if(stopped) return;
        setPreferences(Object.fromEntries(items.map(({movie,...pref})=>[movie.id,pref])));
      }
      accountIdentity.current=p?.id??null;
      setProfile(p);
    }).catch(e=>{if(!stopped)setAuthError(errorMessage(e));}).finally(()=>{if(!stopped)setProfileReady(true);});
    return ()=>{stopped=true;};
  },[accountEpoch]);

  useEffect(()=>client.subscribeAccount(identity=>{
    if(authAction.current||accountIdentity.current===identity)return;
    accountIdentity.current=identity;
    setProfile(null);setPreferences({});setProfileReady(false);
    setSelected(null);setView('discover');setDiscoverMode('catalog');
    setAccountEpoch(n=>n+1);
  }),[]);

  useEffect(()=>{
    if (!catalog) return;
    const controller = new AbortController();
    setGenres([]);setHeroMovies([]);
    client.genres(source,controller.signal).then(items=>{if(!controller.signal.aborted)setGenres(items);}).catch(()=>{});
    client.movies(source,initialFilters,1,controller.signal).then(data=>{if(!controller.signal.aborted)setHeroMovies(featuredMovies(data.items));}).catch(()=>{});
    return ()=>controller.abort();
  },[catalog,source]);

  const profileRevision = (view==='library'||view==='personal'||view==='watched'||view==='profile') ? revision : 0;
  useEffect(()=>{
    if (!catalog) return;
    const controller=new AbortController();
    const active=()=>!controller.signal.aborted;
    setBusy(true);setStatus('Loading…');setResults([]);setTotalPages(0);setTotal(0);setSuggestion(null);
    async function load(){
      if(view==='discover' && discoverMode==='catalog') {
        const data=await client.movies(source,filters,page,controller.signal);
        if(!active()) return;
        setResults(data.items.map(movie=>({movie})));setTotal(data.total);setTotalPages(data.total_pages);
        setStatus(data.items.length?'':!catalog?.counts[source] && source==='tmdb'?'No real movies imported yet. Configure your TMDB token and import movies, then refresh the catalog.':'No movies match your filters.');
        if(!data.items.length&&filters.q){const q=await client.suggest(source,filters.q,controller.signal);if(active()&&q)setSuggestion({q,target:'title'});}
      } else if(view==='discover' && discoverMode==='semantic') {
        const data=await client.discover(source,semanticQuery.q,discoveryState.current,semanticQuery.mode,s=>{if(active())setStatus(s);},controller.signal);
        if(!active())return;
        discoveryState.current=data.state;
        if(data.suggestion)setSuggestion({q:data.suggestion,target:'discovery'});
        setDiscoveryLog(log=>[...log,{request:semanticQuery.q,answer:data.answer}].slice(-4));
        setResults(data.items);setTotal(data.items.length);setStatus(data.mode==='lexical-fallback'?'Showing keyword results. The AI model may still be warming; try Hybrid again later.':data.truncated?'Local search limited to 2,000 popular titles.':'');
      } else if(view==='friends') {
        setStatus('');return;
      } else if(view==='library'||view==='watched'||view==='profile') {
        const items=(await client.library()).filter(item=>item.movie.source===source&&(view!=='watched'||item.seen));
        if(!active())return;
        setResults(items.map(({movie,...preference})=>({movie,preference})));setTotal(items.length);setStatus(items.length?'':view==='watched'?'Mark a movie as seen to start tracking your films.':'Rate, watch or save a movie to start your library.');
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
    load().catch(e=>{if(active())setStatus(view==='discover'&&discoverMode==='semantic'?`Semantic search unavailable: ${errorMessage(e)}. Regular search still works.`:errorMessage(e));}).finally(()=>{if(active())setBusy(false);});
    return ()=>controller.abort();
  },[catalog,source,view,discoverMode,filters,page,semanticQuery,profileRevision,personalMode]);

  function navigate(next:View) {
    if(next!=='discover'&&!profile){pendingView.current=next;pendingMovie.current=null;setAuthOpen(true);return;}
    setAuthOpen(false);
    if(next==='discover') setDiscoverMode('catalog');
    setPage(1);setView(next);
  }
  function changeSource(next:Source) {
    discoveryState.current=null;setDiscoveryLog([]);setSource(next);setDraft(initialFilters);setFilters(initialFilters);setPage(1);setDiscoverMode('catalog');setView('discover');
  }
  function search(e:FormEvent<HTMLFormElement>){e.preventDefault();setFilters({...draft});setPage(1);setDiscoverMode('catalog');setView('discover');}
  function semanticSearch(e:FormEvent<HTMLFormElement>){e.preventDefault();if(!semanticDraft.trim())return;setSemanticQuery(({run})=>({q:semanticDraft.trim(),run:run+1,mode:searchMode}));setSemanticDraft('');setDiscoverMode('semantic');setView('discover');}
  function resetDiscovery(){discoveryState.current=null;setDiscoveryLog([]);setSemanticDraft('');setSuggestion(null);setPage(1);setDiscoverMode('catalog');setView('discover');}
  function useSuggestion(){if(!suggestion)return;const {q,target}=suggestion;setSuggestion(null);if(target==='title'){setDraft(d=>({...d,q}));setFilters(f=>({...f,q}));setPage(1);setDiscoverMode('catalog');setView('discover');}else{setSemanticDraft('');setSemanticQuery(({run})=>({q,run:run+1,mode:searchMode}));setDiscoverMode('semantic');setView('discover');}}
  async function save(id:number,pref:Preference){
    if(!profile){
      if(id<=0||pref.watchlisted||pref.seen)throw new Error('Sign in to save your library.');
      const next={...guestRatings};if(pref.rating===null)delete next[id];else{if(!next[id]&&Object.keys(next).length>=100)throw new Error('Save your 100 drafts to an account first.');next[id]=pref.rating;}
      storeGuestRatings(next);setGuestRatings(next);return;
    }
    await client.save(id,pref);
    setPreferences(current=>{
      const next={...current};
      if(pref.rating===null&&!pref.watchlisted&&!pref.seen)delete next[id];else next[id]={...pref,rated_at:pref.rating===null?null:current[id]?.rating===pref.rating?current[id]?.rated_at:Math.floor(Date.now()/1000),updated_at:Math.floor(Date.now()/1000)};
      return next;
    });setRevision(x=>x+1);
  }
  async function auth(mode:'login'|'register',data:FormData,form:HTMLFormElement){
    authAction.current=true;setAuthBusy(true);setAuthError('');setAuthNotice('');
    try {
      const p=await client.auth(mode,String(data.get('username')??''),String(data.get('password')??''),String(data.get('email')??''));
      if(!p){form.reset();setAuthNotice('Check your email to confirm your account, then return to Cinemind and sign in.');return;}
      if(Object.keys(guestRatings).length){try{const result=await client.claimRatings(guestRatings);setGuestRatings({});storeGuestRatings({});setClaimNotice(`${result.imported} draft ratings saved. ${result.preserved?`${result.preserved} existing account ratings kept.`:''}`);}catch{setClaimNotice('Your rating drafts could not be saved. Open your profile to retry.');}}
      const items=await client.library();setPreferences(Object.fromEntries(items.map(({movie,...pref})=>[movie.id,pref])));
      accountIdentity.current=p.id??null;setProfile(p);setRevision(x=>x+1);form.reset();setAuthOpen(false);
      if(pendingView.current){setPage(1);setView(pendingView.current);pendingView.current=null;}
      if(pendingMovie.current!==null){setSelected(pendingMovie.current);pendingMovie.current=null;}
    }catch(e){setAuthError(errorMessage(e));}finally{authAction.current=false;setAuthBusy(false);}
  }
  async function claimDrafts(){if(!profile||!Object.keys(guestRatings).length)return;setAuthBusy(true);try{const result=await client.claimRatings(guestRatings);setGuestRatings({});storeGuestRatings({});const items=await client.library();setPreferences(Object.fromEntries(items.map(({movie,...pref})=>[movie.id,pref])));setRevision(x=>x+1);setClaimNotice(`${result.imported} rating drafts saved. ${result.preserved} existing ratings kept.`);}catch(e){setClaimNotice(errorMessage(e));}finally{setAuthBusy(false);}}
  async function signOut(){
    authAction.current=true;setAuthBusy(true);
    try{await client.signOut();accountIdentity.current=null;setProfile(null);setPreferences({});setClaimNotice('');setDiscoverMode('catalog');setView('discover');setPage(1);setSelected(null);setAuthOpen(false);setAuthNotice('');}
    catch(e){setAuthError(errorMessage(e));}finally{authAction.current=false;setAuthBusy(false);}
  }
  function requireMovieAuth(id:number){pendingMovie.current=id;pendingView.current=null;setSelected(null);setAuthOpen(true);window.scrollTo({top:0,behavior:'auto'});}
  function closeAccount(){setAuthOpen(false);pendingMovie.current=null;pendingView.current=null;setAuthNotice('');setAuthError('');}
  const catalogLabel=source==='tmdb'?'TMDB catalog':'Fictional demo';

  return <>
    <header className="topbar"><button className="wordmark" onClick={()=>navigate('discover')} aria-label="Cinemind home">cine<span>mind</span><b>.</b></button>
      <nav aria-label="Main navigation"><button className={view==='discover'?'active':''} onClick={()=>navigate('discover')}>Discover</button><button className={view==='personal'?'active':''} onClick={()=>navigate('personal')}>For you</button><button className={view==='library'?'active':''} onClick={()=>navigate('library')}>My library</button><button className={view==='watched'?'active':''} onClick={()=>navigate('watched')}>Watched</button><button className={view==='friends'?'active':''} onClick={()=>navigate('friends')}>Friends</button></nav>
      <div className="header-actions">{catalog&&!isStatic&&<label className="source-select"><span className="sr-only">Catalog source</span><select value={source} onChange={e=>changeSource(e.target.value as Source)}><option value="tmdb">Movies</option><option value="demo">Demo</option></select></label>}<button className="account-button profile-trigger" onClick={()=>profile?navigate('profile'):authOpen?closeAccount():setAuthOpen(true)} aria-label={profile?profile.username:'Sign in'} aria-expanded={profile?undefined:authOpen} disabled={!profileReady}><Avatar name={profile?.username}/><span>{profile?profile.username:'Sign in'}</span></button></div></header>
    {authOpen&&<AccountPanel profile={profile} configured={accountsConfigured} busy={authBusy} error={authError} notice={authNotice} guestCount={Object.keys(guestRatings).length} onAuth={auth} onClose={closeAccount} onSignOut={signOut}/> }
    <main>
      {catalogError&&<div className="notice" role="alert">Catalog connection failed: {catalogError}. <button className="text-button" onClick={()=>setCatalogAttempt(n=>n+1)}>Retry</button></div>}
      {!catalog&&!catalogError&&<p className="notice" role="status">Connecting to the catalog…</p>}
      {catalog&&source==='demo'&&<div className="notice">Fictional demo catalog. No real TMDB movies are displayed. {!isDemo&&<button className="text-button" onClick={()=>changeSource('tmdb')}>Switch to real movies</button>}</div>}
      {catalog&&source==='tmdb'&&catalog.counts.tmdb===0&&<div className="notice">No TMDB movies imported. Add your API Read Access Token to the private server configuration, import movies, then <button className="text-button" onClick={()=>setCatalogAttempt(n=>n+1)}>refresh catalog</button>. No fake titles are substituted here.</div>}

      {view==='discover'&&<HeroCarousel key={source+':'+heroMovies.map(movie=>movie.id).join(',')} movies={heroMovies} source={source} modalOpen={selected!==null||authOpen} onOpen={setSelected}/>} 
      {(isStatic||(source==='tmdb'&&catalog?.snapshot_available))&&catalog&&view==='discover'&&discoverMode==='catalog'&&<GroupNight onOpen={setSelected}/>}
      {view==='discover'&&<section className="discover-tools" aria-label="Search Cinemind"><form className="meaning-form" onSubmit={semanticSearch}> 
          <div className="meaning-head">
            <label htmlFor="meaning-query"><svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor" aria-hidden="true"><path d="M10 2C9 9 8 11 1 12c7 1 8 3 9 10 1-7 2-9 9-10-7-1-8-3-9-10ZM20 0c-.5 3-1 4-4 4.5 3 .5 3.5 1.5 4 4.5.5-3 1-4 4-4.5C21 4 20.5 3 20 0Z"/></svg>Search by keyword or meaning</label>
            <select id="search-mode" aria-label="Retrieval method" value={searchMode} onChange={e=>setSearchMode(e.target.value as SearchMode)}>
              <option value="hybrid">Hybrid AI search</option><option value="lexical">Keywords only (offline)</option>
            </select>
          </div>
          <div className="meaning-row">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="M15 15l6 6"/></svg>
            <input id="meaning-query" maxLength={500} required placeholder="Describe a story, a mood or a scene..." value={semanticDraft} onChange={e=>setSemanticDraft(e.target.value)}/>
            <button className="primary" type="submit" disabled={!catalog}>AI search <span aria-hidden="true">&rarr;</span></button>
          </div>
          <div className="prompt-ideas"><span>Try</span>{['Time loops','Tamil thrillers','Space adventure after 2010','Mystery, no horror'].map(prompt=>
            <button type="button" key={prompt} onClick={()=>{setSemanticDraft(prompt);document.getElementById('meaning-query')?.focus();}}>{prompt}</button>)}</div>
          {discoveryLog.length>0&&<div className="discovery-history" aria-label="Discovery conversation" aria-live="polite">{discoveryLog.map((turn,i)=><div className="discovery-turn" key={i}><strong>{turn.request}</strong><p>{turn.answer}</p></div>)}<div className="discovery-actions"><small>Follow up with “more”, “why first”, “more like [title]”, or “after 2015”.</small><button className="text-button" type="button" onClick={resetDiscovery}>Start over</button></div></div>}</form>
        <form className="filters filter-deck" onSubmit={search}><div className="filter-heading"><div><h2>Filter movies</h2></div><button type="button" className="text-button" onClick={()=>{setDraft(initialFilters);setFilters(initialFilters);setPage(1);setDiscoverMode('catalog');}}>Reset filters</button></div><div className="filter-fields"><label className="title-search filter-field"><span>Title or keyword</span><div className="search-field"><span className="search-symbol" aria-hidden="true"/><input type="search" maxLength={200} placeholder="Search movies" value={draft.q} onChange={e=>setDraft({...draft,q:e.target.value})}/></div></label><label className="filter-field"><span>Genre</span><select value={draft.genre} onChange={e=>setDraft({...draft,genre:e.target.value})}><option value="">All genres</option>{genres.map(g=><option key={g}>{g}</option>)}</select></label><label className="filter-field"><span>Year</span><input type="number" min={1870} max={2200} placeholder="Any year" value={draft.year} onChange={e=>setDraft({...draft,year:e.target.value})}/></label><label className="filter-field"><span>Minimum rating</span><select value={draft.min_rating} onChange={e=>setDraft({...draft,min_rating:e.target.value})}>{['0','6','7','8','9'].map(r=><option value={r} key={r}>{r==='0'?'Any rating':`★ ${r}+ /10`}</option>)}</select></label><label className="filter-field"><span>Sort by</span><select value={draft.sort} onChange={e=>setDraft({...draft,sort:e.target.value as Filters['sort']})}><option value="popular">Most popular</option><option value="rating">Highest rated</option><option value="newest">Newest releases</option><option value="title">Title A–Z</option></select></label><button className="primary explore-button" type="submit">Explore films <span aria-hidden="true">→</span></button></div>{(filters.q||filters.genre||filters.year||filters.min_rating!=='0'||filters.sort!=='popular')&&<div className="active-filters" aria-label="Applied filters">{[filters.q,filters.genre,filters.year,filters.min_rating!=='0'?`★ ${filters.min_rating}+`:'',filters.sort!=='popular'?filters.sort:''].filter(Boolean).map((value,i)=><span key={i}>{value}</span>)}</div>}</form></section>}
      {view==='discover'&&source==='tmdb'&&discoverMode==='catalog'&&catalog?.hybrid_available&&page===1&&
        !filters.q&&!filters.year&&!filters.genre&&filters.min_rating==='0'&&
        <TasteShelf preferences={preferences} drafts={guestRatings} member={!!profile} onOpen={setSelected}/>}
      {claimNotice&&profile&&<p className="notice" role="status">{claimNotice}</p>}{profile&&Object.keys(guestRatings).length>0&&<div className="notice">{Object.keys(guestRatings).length} unsaved rating drafts <button className="secondary" disabled={authBusy} onClick={claimDrafts}>Save drafts to account</button></div>}
      {view==='profile'&&profile?<ProfilePage profile={profile} items={results.filter(item=>item.preference)} busy={busy} onOpen={setSelected} onFriends={()=>navigate('friends')} onSignOut={signOut}/>:view==='friends'?<SocialPanel onOpen={setSelected}/>:<section className="results" aria-labelledby="results-title"><div className="section-heading"><div>{!isCatalog&&<p className="catalog-caption">{catalogLabel}</p>}<h2 id="results-title">{view==='discover'&&discoverMode==='semantic'?'Search results':viewTitles[view]}</h2></div><span className="muted">{total} {total===1?'movie':'movies'}</span></div>{view==="personal"&&(catalog?.matrix_available||catalog?.hybrid_available)&&<div className="personal-model"><label>Recommendation method <select value={!catalog?.hybrid_available&&personalMode==="hybrid"?"content":personalMode} onChange={e=>setPersonalMode(e.target.value as typeof personalMode)}>{catalog?.hybrid_available&&<option value="hybrid">Hybrid recommendations</option>}{catalog?.learned_available&&<option value="learned">Learning to rank (experimental)</option>}<option value="content">Content taste</option>{catalog?.matrix_available&&<option value="matrix">Learned audience taste</option>}</select></label>{(personalMode==="matrix"||(personalMode==="learned"&&catalog?.learned_available)||(personalMode==="hybrid"&&catalog?.hybrid_available))&&<a href="./movielens-license.txt" target="_blank" rel="noreferrer">MovieLens dataset license and attribution</a>}</div>}<p className="status" role="status">{status}</p>{suggestion&&<p className="spelling-suggestion">Did you mean? <button className="text-button" onClick={useSuggestion}>{suggestion.q}</button></p>}<div className="movie-grid" aria-busy={busy}>{results.map(item=><MovieCard key={item.movie.id} item={item} onOpen={setSelected}/>)}</div>{view==='discover'&&discoverMode==='catalog'&&totalPages>1&&<nav className="pagination" aria-label="Movie pages"><button className="secondary" onClick={()=>setPage(p=>p-1)} disabled={page<=1}>Previous</button><span>{page} / {totalPages}</span><button className="secondary" onClick={()=>setPage(p=>p+1)} disabled={page>=totalPages}>Next</button></nav>}</section>}
    </main>
    <footer><strong>cinemind.</strong><span>{isDemo?'Offline fictional preview.':'This product uses the TMDB API but is not endorsed or certified by TMDB.'}</span><a href="https://www.themoviedb.org/" target="_blank" rel="noreferrer">{!isDemo&&<img width="82" height="26" style={{objectFit:"contain",verticalAlign:"middle",marginRight:8}} src="https://www.themoviedb.org/assets/2/v4/logos/v2/blue_short-8e7b30f73a4020692ccca9c88bafe5dcb6f8a62a4c6bc55cd9ba82bb2cd95f6c.svg" alt="TMDB"/>}The Movie Database ↗</a></footer>
    {selected!==null&&<MovieDialog key={selected} id={selected} profile={profile} preference={profile?preferences[selected]??emptyPreference:{...emptyPreference,rating:guestRatings[selected]??null}} onSave={save} onOpen={setSelected} onClose={()=>setSelected(null)} onRequireAuth={requireMovieAuth}/>}
  </>;
}
