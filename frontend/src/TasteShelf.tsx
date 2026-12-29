import { useEffect, useMemo, useState } from 'react';
import { client } from './client';
import { Poster } from './components';
import type { GuestRatings } from './guestRatings';
import type { HybridResult, Preferences } from './types';

export function TasteShelf({preferences,drafts,member,onOpen}:{
  preferences:Preferences; drafts:GuestRatings; member:boolean; onOpen:(id:number)=>void;
}){
  const prefs=useMemo<Preferences>(()=>member?preferences:Object.fromEntries(
    Object.entries(drafts).map(([id,rating])=>[id,{rating,watchlisted:false}])
  ),[member,preferences,drafts]);
  const count=Object.values(prefs).filter(p=>p.rating!=null).length;
  const [ranked,setRanked]=useState<{input:Preferences;result:HybridResult}>();
  useEffect(()=>{
    if(!count)return;
    let active=true;
    client.discoverPicks(prefs).then(result=>{
      if(active)setRanked({input:prefs,result});
    }).catch(()=>{if(active)setRanked(undefined);});
    return ()=>{active=false;};
  },[prefs,count]);
  if(!count||ranked?.input!==prefs||!ranked.result.items.length)return null;
  const personal=ranked.result.active.some(x=>x!=='popularity');
  return <section className="taste" aria-labelledby="taste-title">
    <h2 id="taste-title">{personal?'Picked for you':'Popular films to try'}</h2>
    <p>{personal?'Based on '+count+(member?' saved':' draft')+(count===1?' rating':' ratings'):'Rate more films to fine-tune your picks.'}</p>
    <div className="taste-row">
      {ranked.result.items.map(({movie,reason})=><button type="button" key={movie.id} className="taste-pick" onClick={()=>onOpen(movie.id)} aria-label={'Open recommendation '+movie.title}>
        <Poster movie={movie}/><strong>{movie.title}</strong>
        <small>{reason.startsWith('Matched: ')?reason.slice(9):'Popular pick'}</small>
      </button>)}
    </div>
  </section>;
}
