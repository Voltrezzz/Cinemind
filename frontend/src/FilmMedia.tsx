import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import type { Movie, OfferKind } from './types';

const regions = {IN:'India', US:'United States', GB:'United Kingdom', CA:'Canada', AU:'Australia', SG:'Singapore', AE:'United Arab Emirates'};
const offerTypes: [OfferKind,string][] = [['flatrate','Subscription'],['free','Free'],['ads','With ads'],['rent','Rent'],['buy','Buy']];
function read(key:string){try{return localStorage.getItem(key);}catch{return null;}}
function remember(key:string,value:string){try{localStorage.setItem(key,value);}catch{/* Storage is optional. */}}

export function WatchOptions({movie}:{movie:Movie}){
  const [region,setRegion]=useState(()=>{const saved=read('cinemind-watch-region');return saved&&Object.hasOwn(regions,saved)?saved:'IN';});
  if(movie.source!=='tmdb')return null;
  const listings=movie.details?.providers;
  const offers=listings?.[region];
  const link='https://www.themoviedb.org/movie/'+movie.id+'/watch?locale='+region;
  return <section className="watch-options" aria-label="Where to watch">
    <header><h3>Where to watch</h3><select aria-label="Streaming country" value={region} onChange={e=>{setRegion(e.target.value);remember('cinemind-watch-region',e.target.value);}}>
      {Object.entries(regions).map(([code,label])=><option key={code} value={code}>{label}</option>)}</select></header>
    {offers?offerTypes.map(([type,label])=>offers[type]?.length?<div className="offer-group" key={type}><strong>{label}</strong><div>
      {offers[type]?.map(p=><a key={p.id} href={link} target="_blank" rel="noreferrer" title={'Check '+p.name+' on TMDB'}>
        {p.logo&&<img src={'https://image.tmdb.org/t/p/w92'+p.logo} alt="" width="26" height="26" loading="lazy" onError={e=>e.currentTarget.hidden=true}/>}{p.name}
      </a>)}</div></div>:null):<p className="muted">{listings==null?'Streaming data unavailable.':'No providers listed in this region.'}</p>}
    <div className="watch-credit"><span>Availability by JustWatch{movie.details?.fetched_at&&listings!=null?' · '+new Date(movie.details.fetched_at*1000).toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'}):''}</span>
      <a href={link} target="_blank" rel="noreferrer">Check TMDB ↗</a></div>
  </section>;
}

type NetInfo=EventTarget & {effectiveType?:string;downlink?:number;saveData?:boolean;rtt?:number};
const network=(navigator as Navigator & {connection?:NetInfo}).connection;
const motion=window.matchMedia('(prefers-reduced-motion: reduce)');
function fastConnection(){
  return !!network && !network.saveData && !motion.matches && network.effectiveType==='4g'
    && (network.downlink??0)>=5 && (network.rtt??0)<=200;
}
function monitor(fn:()=>void){
  network?.addEventListener('change',fn);motion.addEventListener('change',fn);
  return ()=>{network?.removeEventListener('change',fn);motion.removeEventListener('change',fn);};
}
type Player={mute:()=>void;playVideo:()=>void;destroy:()=>void};
type PlayerAPI={Player:new (node:HTMLElement,options:Record<string,unknown>)=>Player};
type YouTubeWindow=Window & {YT?:PlayerAPI;onYouTubeIframeAPIReady?:()=>void};
let loading:Promise<PlayerAPI>|undefined;
function api(){
  const win=window as YouTubeWindow;
  if(win.YT?.Player)return Promise.resolve(win.YT);
  if(!loading)loading=new Promise<PlayerAPI>((resolve,reject)=>{
    const script=document.createElement('script');
    const fail=()=>{script.remove();loading=undefined;reject(new Error('Player unavailable'));};
    const timer=window.setTimeout(fail,10000);
    win.onYouTubeIframeAPIReady=()=>{clearTimeout(timer);if(win.YT?.Player)resolve(win.YT);else fail();};
    script.onerror=()=>{clearTimeout(timer);fail();};
    script.src='https://www.youtube.com/iframe_api';
    document.head.appendChild(script);
  });
  return loading;
}

function PlayerFrame({video,title,onFail}:{video:string;title:string;onFail:()=>void}){
  const box=useRef<HTMLDivElement>(null);
  const [visible,setVisible]=useState(false);
  useEffect(()=>{
    const el=box.current!;
    let inView=false;
    const update=()=>setVisible(inView&&!document.hidden);
    const observer=new IntersectionObserver(([entry])=>{inView=entry.intersectionRatio>.5;update();},{threshold:[0,.51]});
    observer.observe(el);
    document.addEventListener('visibilitychange',update);
    return ()=>{observer.disconnect();document.removeEventListener('visibilitychange',update);};
  },[]);
  useEffect(()=>{
    if(!visible)return;
    const host=box.current!;
    let closed=false,player:Player|undefined;
    const fail=()=>{if(!closed)onFail();};
    const timer=window.setTimeout(fail,14000);
    api().then(yt=>{
      if(closed)return;
      const mount=document.createElement('div');host.replaceChildren(mount);
      player=new yt.Player(mount,{videoId:video,host:'https://www.youtube-nocookie.com',width:'100%',height:'100%',
        playerVars:{autoplay:0,playsinline:1,controls:1,origin:location.origin,rel:0},
        events:{
          onReady:({target}:{target:Player})=>{if(!closed){target.mute();target.playVideo();}},
          onStateChange:({data}:{data:number})=>{if(data===1||data===2)clearTimeout(timer);if(data===0)fail();},
          onAutoplayBlocked:()=>clearTimeout(timer),onError:fail,
        }});
    }).catch(fail);
    return ()=>{closed=true;clearTimeout(timer);player?.destroy();host.replaceChildren();};
  },[visible,video,onFail]);
  return <div ref={box} className="trailer-player" aria-label={title+' trailer'}/>;
}

const preferenceKey='cinemind-trailer-mode';
let still=read(preferenceKey)==='still';
const events=new EventTarget();
function subscribe(fn:()=>void){events.addEventListener('change',fn);return ()=>events.removeEventListener('change',fn);}
function setStill(value:boolean){still=value;remember(preferenceKey,value?'still':'auto');events.dispatchEvent(new Event('change'));}

export function useTrailer(movie?:Movie,blocked=false,featured=false,autoInView=true){
  const imageOnly=useSyncExternalStore(subscribe,()=>still);
  const fast=useSyncExternalStore(monitor,fastConnection);
  const [requested,setRequested]=useState<number>();
  const [autoReady,setAutoReady]=useState<number>();
  const [finished,setFinished]=useState<number>();
  const [failed,setFailed]=useState<number>();
  const id=movie?.id;
  const video=movie?.details?.trailer;
  const valid=video&&/^[a-zA-Z0-9_-]{11}$/.test(video);
  const manual=id!==undefined&&requested===id;
  const autoEligible=!!valid&&!blocked&&!imageOnly&&fast&&autoInView;
  const show=!!valid&&!blocked&&!imageOnly&&failed!==id&&
    (manual||(autoEligible&&(!featured||(autoReady===id&&finished!==id))));
  useEffect(()=>{setRequested(undefined);setFailed(undefined);setAutoReady(undefined);setFinished(undefined);},[id]);
  // Keep the film's title, rating and artwork visible before a featured
  // preview takes over. A preview is short; an explicitly requested trailer
  // is allowed to play in full. No change to the movie-detail player.
  useEffect(()=>{
    if(!featured||!autoEligible||manual||finished===id)return;
    const timer=window.setTimeout(()=>setAutoReady(id),4200);
    return ()=>clearTimeout(timer);
  },[featured,autoEligible,manual,id,finished]);
  useEffect(()=>{
    if(!featured||!show||manual)return;
    const timer=window.setTimeout(()=>setFinished(id),20000);
    return ()=>clearTimeout(timer);
  },[featured,show,manual,id]);
  useEffect(()=>{if(blocked||!autoEligible)setAutoReady(undefined);},[blocked,autoEligible]);
  const fail=useCallback(()=>setFailed(id),[id]);
  const controls=valid&&<div className="trailer-actions">
    <button type="button" onClick={()=>{if(show){setStill(true);setRequested(undefined);}else{setFailed(undefined);setFinished(undefined);setRequested(id);setStill(false);}}}>
      <i className={show?'mode-photo':'mode-play'} aria-hidden="true"/>{show?'Static image':'Play trailer'}
    </button>
    <a href={'https://www.youtube.com/watch?v='+video} target="_blank" rel="noreferrer">View on YouTube ↗</a>
  </div>;
  return {show,manual:show&&manual,controls,player:show&&video&&movie?<PlayerFrame key={'trailer-'+id} video={video} title={movie.title} onFail={fail}/>:null};
}
