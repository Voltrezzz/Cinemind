import {useEffect, useRef, useState} from 'react';
import {client} from './client';
import type {Movie, SearchMode, Source} from './types';

const ideas = ['Time loops', 'Tamil thrillers', 'Space adventure after 2010', 'Mystery, no horror'];
type Match = {title:string; subtitle:string; poster?:string|null};

function Magnifier() {
  return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
    <circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5" strokeLinecap="round"/>
  </svg>;
}

export function AdvancedSearch({query,setQuery,mode,setMode,ready,source,onSearch,onFocus}:{
  query:string;setQuery:(q:string)=>void;mode:SearchMode;setMode:(s:SearchMode)=>void;
  ready:boolean;source:Source;onSearch:(q:string)=>void;onFocus:()=>void;
}){
  const [open,setOpen]=useState(false);
  const [active,setActive]=useState(-1);
  const [recent,setRecent]=useState<string[]>([]);
  const [catalog,setCatalog]=useState<Movie[]|null>(null);
  const input=useRef<HTMLInputElement>(null);
  const form=useRef<HTMLFormElement>(null);
  const needle=query.trim().toLowerCase();
  useEffect(()=>{
    if(!open||!ready||catalog)return;
    let cancelled=false;
    client.groupCatalog().then(movies=>{
      if(!cancelled)setCatalog(movies.filter(m=>m.source===source).sort((a,b)=>b.vote_count-a.vote_count));
    }).catch(()=>{if(!cancelled)setCatalog([]);});
    return ()=>{cancelled=true;};
  },[open,ready,source,catalog]);
  function close(){setOpen(false);setActive(-1);}
  useEffect(()=>{
    function outside(e:PointerEvent){if(!form.current?.contains(e.target as Node))close();}
    function shortcut(e:KeyboardEvent){
      if(e.key!=='/'||e.metaKey||e.ctrlKey||e.altKey||document.querySelector('dialog[open], [role="dialog"]'))return;
      if((e.target as HTMLElement).closest('input,textarea,select,[contenteditable]'))return;
      e.preventDefault();input.current?.focus();setOpen(true);
    }
    document.addEventListener('pointerdown',outside);
    document.addEventListener('keydown',shortcut);
    return ()=>{document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',shortcut);};
  },[]);
  const matches:Match[]=[];
  if(needle){
    const titles=catalog?.filter(m=>m.title.toLowerCase().includes(needle))??[];
    titles.sort((a,b)=>a.title.toLowerCase().indexOf(needle)-b.title.toLowerCase().indexOf(needle));
    for(const movie of titles.slice(0,5))matches.push({title:movie.title,poster:movie.poster_url,
      subtitle:[movie.release_year,...movie.genres.slice(0,2)].filter(Boolean).join(' · ')});
  }
  for(const term of [...recent,...ideas]){
    if(matches.length>=6)break;
    if(!term.toLowerCase().includes(needle)||matches.some(m=>m.title===term))continue;
    matches.push({title:term,subtitle:recent.includes(term)?'Recent search':'Try this search'});
  }
  if(needle&&!matches.length)matches.push({title:query.trim(),subtitle:mode==='hybrid'?'Search by meaning and keywords':'Search by keywords'});
  function submit(text:string){
    const q=text.trim();
    if(!ready||!q){input.current?.focus();setOpen(true);return;}
    setRecent(history=>[q,...history.filter(r=>r!==q)].slice(0,3));
    close();input.current?.blur();onSearch(q);
  }
  useEffect(()=>{
    if(open&&active>=0)document.getElementById('movie-option-'+active)?.scrollIntoView({block:'nearest'});
  },[active,open]);
  return <form className="meaning-form quick-search" ref={form} role="search" aria-label="Advanced AI search"
    onSubmit={e=>{e.preventDefault();submit(open&&matches[active]?matches[active].title:query);}}
    onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))close();}}
    onKeyDown={e=>{if(e.key==='Escape'){close();input.current?.blur();}}}>
    <div className="quick-bar">
      <svg viewBox="0 0 24 24" width="21" height="21" fill="currentColor" aria-hidden="true"><path d="M10 2C9 9 8 11 1 12c7 1 8 3 9 10 1-7 2-9 9-10-7-1-8-3-9-10ZM20 0c-.5 3-1 4-4 4.5 3 .5 3.5 1.5 4 4.5.5-3 1-4 4-4.5C21 4 20.5 3 20 0Z"/></svg>
      <input id="meaning-query" type="text" aria-label="Advanced AI search" placeholder="Advanced AI search" maxLength={500}
        autoComplete="off" role="combobox" aria-autocomplete="list" aria-expanded={open} aria-controls={open?'movie-suggestions':undefined}
        aria-activedescendant={open&&matches[active]?'movie-option-'+active:undefined} value={query}
        onFocus={()=>{onFocus();setOpen(true);}} onClick={()=>setOpen(true)}
        onChange={e=>{setQuery(e.target.value);setActive(-1);setOpen(true);}}
        onKeyDown={e=>{
          if(e.key==='ArrowDown'||e.key==='ArrowUp'){
            e.preventDefault();setOpen(true);
            setActive(i=>e.key==='ArrowDown'?(i+1)%matches.length:(i<=0?matches.length-1:i-1));
          }
        }}/>
      {query&&<button type="button" className="clear-query" aria-label="Clear search" onClick={()=>{setQuery('');setActive(-1);input.current?.focus();}}>×</button>}
      <select id="search-mode" aria-label="Retrieval method" value={mode} onChange={e=>{setMode(e.target.value as SearchMode);input.current?.focus();}}>
        <option value="hybrid">Hybrid AI</option><option value="lexical">Keywords</option>
      </select>
      <button className="run-query" type="submit" aria-label="Search movies" disabled={!ready}><Magnifier/></button>
    </div>
    {open&&<div className="search-popover">
      <div className="suggestion-title"><span>{mode==='hybrid'?'Describe a story, mood or scene':'Search titles and descriptions'}</span>
        {!!recent.length&&<button type="button" onClick={()=>{setRecent([]);setActive(-1);input.current?.focus();}}>Clear recent</button>}</div>
      <div role="listbox" id="movie-suggestions" aria-label="Search suggestions">
        {matches.map((m,i)=><div role="option" id={'movie-option-'+i} key={i} aria-selected={active===i}
          onMouseDown={e=>e.preventDefault()} onClick={()=>submit(m.title)}>
          {m.poster?<img alt="" src={m.poster}/>:<Magnifier/>}
          <div><strong>{m.title}</strong><small>{m.subtitle}</small></div><span aria-hidden="true">↗</span>
        </div>)}
      </div>
    </div>}
  </form>;
}
