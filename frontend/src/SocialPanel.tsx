import { useEffect, useState } from 'react';
import { client, isStatic } from './client';
import { Poster } from './components';
import type { FriendAction, SocialData } from './types';

export function SocialPanel({onOpen}:{onOpen:(id:number)=>void}) {
  const [data,setData]=useState<SocialData|null>(null);
  const [username,setUsername]=useState('');
  const [busy,setBusy]=useState(false);
  const [feedback,setFeedback]=useState('');
  async function refresh(){setData(await client.social());}
  useEffect(()=>{if(!isStatic)refresh().catch(e=>setFeedback(String(e.message??e)));},[]);
  async function action(name:string,kind:FriendAction){
    setBusy(true);setFeedback('');
    try{await client.friend(name,kind);await refresh();setFeedback(kind==='request'?'Friend request sent.':kind==='accept'?'Friend request accepted.':'Connection removed.');if(kind==='request')setUsername('');}
    catch(e){setFeedback(e instanceof Error?e.message:'Could not update friends.');}finally{setBusy(false);}
  }
  if(isStatic)return <section className="results social-panel"><h2>Friends</h2><p className="notice">Friend connections and shared viewing history require Cinemind's hosted account server. This GitHub Pages edition saves your ratings and watched films privately in this browser.</p></section>;
  return <section className="results social-panel" aria-label="Friends">
    <div className="section-heading"><h2>Friends</h2><button className="secondary" onClick={()=>refresh().catch(e=>setFeedback(String(e.message??e)))} disabled={busy}>Refresh</button></div>
    <p className="muted">Accepted friends can see your watched films and ratings. Your watchlist stays private. Remove a connection to stop sharing.</p>
    <form className="friend-form" onSubmit={e=>{e.preventDefault();void action(username,'request');}}><label>Friend's username<input value={username} onChange={e=>setUsername(e.target.value)} required minLength={3} maxLength={32} placeholder="Exact username" /></label><button className="primary" disabled={busy}>Send request</button></form>
    {feedback&&<p role="status">{feedback}</p>}
    {data&&<><h3>Connections</h3>{!data.friends.length&&<p className="muted">No connections yet.</p>}
      <div className="friend-list">{data.friends.map(f=><article key={f.username} className="friend-row"><div><strong>@{f.username}</strong><small>{f.status==='accepted'?'Friends':f.status==='incoming'?'Incoming request':'Pending acceptance'}</small></div><div className="button-row">{f.status==='incoming'&&<button className="primary" disabled={busy} onClick={()=>action(f.username,'accept')}>Accept</button>}<button className="secondary" disabled={busy} onClick={()=>action(f.username,'remove')}>{f.status==='accepted'?'Remove':f.status==='incoming'?'Decline':'Cancel'}</button></div></article>)}</div>
      <h3>Suggestions from friends</h3>{!data.suggestions.length&&<p className="muted">No recommendations sent to you yet.</p>}
      <div className="friend-feed">{data.suggestions.map(item=><button className="friend-movie" key={item.username+':'+item.movie.id} onClick={()=>onOpen(item.movie.id)}><Poster movie={item.movie}/><div><small>@{item.username} suggested</small><strong>{item.movie.title}</strong></div></button>)}</div>
      <h3>Friend activity</h3>{!data.activity.length&&<p className="muted">Watched films and recent ratings will appear here when you connect with friends.</p>}
      <div className="friend-feed">{data.activity.map(item=><button className="friend-movie" key={item.username+':'+item.movie.id} onClick={()=>onOpen(item.movie.id)}><Poster movie={item.movie}/><div><small>@{item.username} {item.seen?'watched':'rated'}</small><strong>{item.movie.title}</strong>{item.rating!==null&&<span>★ {item.rating}/5 {item.rating>=4?' · Highly rated by friend':''}</span>}</div></button>)}</div>
    </>}
  </section>;
}
