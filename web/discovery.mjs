import {graphFor,entityLabel} from './knowledge_graph.mjs';
import {titleKey} from './search_engine.mjs';
import {constraintLabels,eligible,emptyConstraints,extractConstraints,mergeConstraints,validateConstraints} from './constraints.mjs';

const MAX_SHOWN=200;
const clean=text=>String(text??'').trim();
const resultItem=(movie,reason)=>({movie,reason});
function findTitle(movies,input){
  const match=input.match(/^(.*?)\s*\((\d{4})\)\s*$/);
  const name=titleKey(match?match[1]:input), year=match?Number(match[2]):null;
  return movies.filter(m=>titleKey(m.title)===name&&(year===null||m.release_year===year));
}
function clarification(answer,state){return {mode:'clarification',answer,items:[],state:state??null};}
function completed(mode,answer,items,previous,query,anchor,constraints){
  const shown=[...new Set([...(previous?.shown??[]),...items.map(x=>x.movie.id)])].slice(-MAX_SHOWN);
  const labels=constraintLabels(constraints);
  return {mode,answer:answer+(labels.length?` Applied filters: ${labels.join(' · ')}.`:''),items,state:{query,anchor,shown,constraints,last:items.map(x=>({id:x.movie.id,reason:x.reason}))}};
}

// A small deterministic dialogue controller over retrieval, not an LLM.
// State records only the current topic and recent catalog IDs; no invented facts.
export async function discoveryTurn(movies,message,previous,options){
  const raw=clean(message);
  if(!raw||raw.length>500)throw new Error('Enter a request of 1–500 characters');
  const {search,mode='hybrid',onProgress=()=>{},signal}=options;
  const byId=new Map(movies.map(m=>[m.id,m]));
  if(/^start over[.!]?$/i.test(raw))return clarification('Started a new conversation. Describe a movie to find.',null);
  const why=raw.match(/^why\s+(.+?)\??$/i);
  if(why){
    const last=previous?.last??[];
    const target=/^(first|one|1)$/i.test(why[1])?last.slice(0,1):last.filter(x=>titleKey(byId.get(x.id)?.title)===titleKey(why[1]));
    if(target.length!==1||!byId.has(target[0].id))return clarification('Ask “why first” or use an exact title from the previous results.',previous);
    const movie=byId.get(target[0].id);
    const excerpt=clean(movie.overview).slice(0,300);
    return {mode:'evidence',answer:`${movie.title}: ${target[0].reason} ${excerpt?`Catalog synopsis: “${excerpt}${movie.overview.length>300?'…':''}”`:'No synopsis is available in this catalog.'}`,items:[resultItem(movie,target[0].reason)],state:previous};
  }
  const extracted=extractConstraints(raw,movies);
  if(extracted.errors.length)return clarification(extracted.errors.join(' '),previous);
  const text=extracted.text;
  const moreLike=text.match(/^(?:more|movies|films|something)\s+like\s+(.+)$/i);
  const more=/^(?:more|show more|more results|another batch)[.!]?$/i.test(text);
  let query=text,anchor=null,context=null,constraints=extracted.constraints;
  if(moreLike){
    const matches=findTitle(movies,moreLike[1]);
    if(matches.length!==1)return clarification(matches.length>1?'Multiple movies have that title. Add the release year in parentheses.':'That exact title is not in this catalog. Try its full title.',previous);
    anchor=matches[0].id;query=matches[0].title;
  } else if(more){
    if(!previous)return clarification('Search for a movie first, then ask for more results.',previous);
    query=previous.query;anchor=previous.anchor;context=previous;constraints=mergeConstraints(previous.constraints??emptyConstraints(),constraints);
  } else if(extracted.explicit&&!text&&previous){
    // A filter-only turn refines the topic but starts a fresh result batch.
    query=previous.query;anchor=previous.anchor;constraints=mergeConstraints(previous.constraints??emptyConstraints(),constraints);
  }
  const conflict=validateConstraints(constraints);if(conflict)return clarification(conflict,previous);
  const seen=new Set(context?.shown??[]);
  const allowed=new Set(movies.filter(m=>eligible(m,constraints)&&!seen.has(m.id)).map(m=>m.id));
  if(!allowed.size)return completed('lexical','No movies satisfy these filters or remain unseen.',[],context,query,anchor,constraints);
  if(anchor!==null){
    if(!byId.has(anchor))return clarification('The reference movie is no longer in the catalog.',previous);
    const items=graphFor(movies).related(anchor,12,allowed).map(row=>resultItem(row.movie,'Connected through '+row.paths.map(p=>`${entityLabel(p.kind).toLowerCase()} "${p.label}"`).join(', ')+'.'));
    return completed('graph',items.length?`Catalog connections to ${byId.get(anchor).title}.`:'No further catalog connections found.',items,context,query,anchor,constraints);
  }
  if(!query){
    const items=movies.filter(m=>allowed.has(m.id)).sort((a,b)=>(b.vote_count??0)-(a.vote_count??0)||a.id-b.id).slice(0,12).map(m=>resultItem(m,'Matches metadata filters; sorted by vote count.'));
    return completed('lexical','Catalog movies satisfying the filters.',items,context,query,null,constraints);
  }
  const ranked=await search(movies,query,{mode,limit:12,allowed,onProgress,signal});
  if(signal?.aborted)throw new DOMException('Aborted','AbortError');
  const description=ranked.mode==='hybrid'?'Keyword and semantic matches.':ranked.mode==='lexical-fallback'?'AI model unavailable; keyword matches only.':'BM25 keyword matches.';
  return completed(ranked.mode,`${description} ${ranked.items.length?`${ranked.items.length} catalog movies.`:'No matching movies.'}`,ranked.items.map(x=>resultItem(x.movie,x.reason)),context,query,null,constraints);
}
