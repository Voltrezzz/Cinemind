import {useState} from 'react';
import {client} from './client';
import {MovieCard} from './components';
import type {GroupItem,Movie} from './types';

export function GroupNight({onOpen}:{onOpen:(id:number)=>void}){
  const [movies,setMovies]=useState<Movie[]>([]),[seeds,setSeeds]=useState<string[]>(['','']);
  const [rows,setRows]=useState<GroupItem[]|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  async function load(){if(movies.length)return;try{setMovies([...(await client.groupCatalog())].sort((a,b)=>a.title.localeCompare(b.title)||a.id-b.id));}catch{setError('Movie catalog unavailable. Close and reopen to retry.');}}
  function change(next:string[]){setSeeds(next);setRows(null);setError('');}
  async function rank(){setBusy(true);setError('');try{setRows(await client.group(seeds.map(Number)));}catch(e){setError(e instanceof Error?e.message:String(e));}finally{setBusy(false);}}
  return <details className="group-night" onToggle={e=>{if(e.currentTarget.open)void load();}}>
    <summary><strong>Movie night</strong> — find a film for your group</summary>
    <p>Choose one favorite for each person. Results balance the group's average rank with the least satisfied viewer, rather than letting one taste dominate.</p>
    <form onSubmit={e=>{e.preventDefault();void rank();}} className="group-form">
      {seeds.map((seed,i)=><label key={i}>Viewer {i+1}<select required value={seed} disabled={busy||!movies.length} onChange={e=>change(seeds.map((old,j)=>j===i?e.target.value:old))}><option value="">Choose a favorite film</option>{movies.map(m=><option key={m.id} value={m.id}>{m.title} {m.release_year?`(${m.release_year})`:''}</option>)}</select></label>)}
      <div className="button-row"><button type="button" className="secondary" disabled={busy||seeds.length>=5} onClick={()=>change([...seeds,''])}>Add viewer</button><button type="button" className="secondary" disabled={busy||seeds.length<=2} onClick={()=>change(seeds.slice(0,-1))}>Remove viewer</button><button type="submit" className="primary" disabled={busy||seeds.some(s=>!s)}>Find group picks</button></div>
    </form><small>Choices stay in this tab. The inputs are favorites, not personal accounts.</small>
    {error&&<p role="alert" className="error">{error}</p>}{rows&&<><p role="status">{rows.length?`${rows.length} group picks. Percentages are content similarities to each favorite, not predictions.`:'No related unseen titles found.'}</p><div className="movie-grid">{rows.map(row=><MovieCard key={row.movie.id} item={{movie:row.movie,reason:row.affinities.map((v,i)=>`Viewer ${i+1}: ${Math.round(v*100)}%`).join(' · ')}} onOpen={onOpen}/>)}</div></>}
  </details>;
}
