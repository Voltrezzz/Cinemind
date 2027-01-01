import {useMemo,useState} from 'react';
import {MovieCard} from './components';
import type {CardResult,Profile} from './types';

import {Avatar, AvatarPicker} from './AvatarPicker';

export function ProfilePage({profile,onAvatar,items,busy,onOpen,onSignOut,onFriends}:{profile:Profile;onAvatar:(value:string)=>Promise<void>;items:CardResult[];busy:boolean;onOpen:(id:number)=>void;onSignOut:()=>void;onFriends:()=>void}){
  const [editing,setEditing]=useState(false);
  const [tab,setTab]=useState<'all'|'rated'|'watched'|'watchlist'>('all');
  const [sort,setSort]=useState<'recent'|'rating'|'title'>('recent');
  const stats=useMemo(()=>{
    const rated=items.filter(i=>i.preference?.rating!=null),watched=items.filter(i=>i.preference?.seen),watchlist=items.filter(i=>i.preference?.watchlisted);
    const genre=new Map<string,number>();for(const i of watched)for(const g of i.movie.genres)genre.set(g,(genre.get(g)??0)+1);
    const distribution=Array.from({length:10},(_,i)=>rated.filter(r=>r.preference?.rating===(i+1)/2).length);
    return {rated,watched,watchlist,mean:rated.length?rated.reduce((a,r)=>a+r.preference!.rating!,0)/rated.length:null,distribution,genre:[...genre].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]))[0]?.[0]};
  },[items]);
  const filtered=(tab==='rated'?stats.rated:tab==='watched'?stats.watched:tab==='watchlist'?stats.watchlist:items).slice().sort((a,b)=>sort==='rating'?(b.preference?.rating??0)-(a.preference?.rating??0):sort==='title'?a.movie.title.localeCompare(b.movie.title):((tab==='rated'?b.preference?.rated_at:b.preference?.updated_at)??0)-((tab==='rated'?a.preference?.rated_at:a.preference?.updated_at)??0));
  const tabs=[{id:'all' as const,label:'Entire library',count:items.length},{id:'rated' as const,label:'Rated',count:stats.rated.length},{id:'watched' as const,label:'Watched',count:stats.watched.length},{id:'watchlist' as const,label:'Watchlist',count:stats.watchlist.length}];
  return <section className="profile-page" aria-label="Your profile">
    <div className="profile-cover"><div className="profile-user"><button className="edit-avatar" aria-label="Edit avatar" onClick={()=>setEditing(true)}><Avatar name={profile.username} value={profile.avatar} large/><span>Edit</span></button>
      {editing&&<AvatarPicker name={profile.username} value={profile.avatar} onSave={onAvatar} onClose={()=>setEditing(false)}/>}<div><div className="profile-eyebrow">Your film diary</div><h1>{profile.username}</h1><p>@{profile.username} · Cinemind member</p></div></div><div className="profile-actions"><button className="secondary" onClick={onFriends}>Friends</button><button className="secondary" onClick={onSignOut}>Sign out</button></div></div>
    <div className="profile-stats"><div><span>Films watched</span><strong>{stats.watched.length}</strong></div><div><span>Ratings written</span><strong>{stats.rated.length}</strong></div><div><span>Watchlist</span><strong>{stats.watchlist.length}</strong></div><div><span>Average rating</span><strong>{stats.mean===null?'—':stats.mean.toFixed(1)}<small>{stats.mean!==null?' / 5':''}</small></strong></div><div><span>Top watched genre</span><strong className="genre-stat">{stats.genre??'—'}</strong></div></div>
    <div className="profile-histogram"><div><h2>Your rating pattern</h2><p className="muted">{stats.rated.length?`${stats.rated.length} films rated in your diary`:'Rate a film to see your taste take shape.'}</p></div><div className="mini-histogram" role="img" aria-label={stats.distribution.map((n,i)=>`${(i+1)/2} stars: ${n} films`).join(', ')}>{stats.distribution.map((count,i)=><div key={i}><span>{count||''}</span><div className="mini-bar-area"><i style={{height:`${Math.max(count?6:0,count/Math.max(1,...stats.distribution)*100)}%`}}/></div><small>{(i+1)/2}</small></div>)}</div></div>
    <div className="profile-library"><div className="section-heading"><h2>Film diary &amp; library</h2><label className="profile-sort" aria-label="Sort diary">Sort <select value={sort} onChange={e=>setSort(e.target.value as typeof sort)}><option value="recent">Recently updated</option><option value="rating">Highest rated</option><option value="title">Title A–Z</option></select></label></div><div className="profile-tabs" aria-label="Library filters">{tabs.map(t=><button key={t.id} aria-pressed={tab===t.id} className={tab===t.id?'active':''} onClick={()=>setTab(t.id)}>{t.label} <span>{t.count}</span></button>)}</div>
      {busy?<p role="status" className="muted">Loading your film diary…</p>:!filtered.length?<div className="profile-empty">No {tab==='all'?'films':tab==='rated'?'rated films':tab==='watched'?'watched films':'watchlisted films'} yet. Your saved movies will appear here.</div>:<div className="movie-grid diary-grid">{filtered.map(item=><div className="diary-entry" key={item.movie.id}><MovieCard item={item} onOpen={onOpen}/>{item.preference?.rated_at&&<small>Rated {new Date(item.preference.rated_at*1000).toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'})}</small>}</div>)}</div>}</div>
  </section>;
}
