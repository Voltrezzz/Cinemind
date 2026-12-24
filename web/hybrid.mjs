// The public hybrid uses the same fusion as the historical benchmark, with
// TMDB TF-IDF/genre cosine and vote counts instead of MovieLens-only metadata.
import {similarity} from './vector_catalog.mjs';
import {matrixScores} from './matrix.mjs';

export const CHANNELS=['content','collaborative','matrix','popularity'];
export const EDGE_LIMIT=64;
export function hybridAvailable(data) {
  const h=data.hybrid;
  if(data.source!=='tmdb'||h?.method!=='validation-weighted-hybrid-v1'||h.edge_limit!==EDGE_LIMIT||data.collaborative?.hybrid_edge_limit!==EDGE_LIMIT)return false;
  const weights=CHANNELS.map(c=>h.weights?.[c]);
  return weights.every(w=>Number.isFinite(w)&&w>0)&&Math.abs(weights.reduce((a,b)=>a+b,0)-1)<1e-9;
}

export function signedNormalize(scores) {
  let max=0; for(const value of scores.values())max=Math.max(max,Math.abs(value));
  return max ? new Map([...scores].map(([id,value])=>[id,.5+.5*value/max])) : new Map();
}

export function percentiles(scores) {
  const order=[...scores.keys()].sort((a,b)=>scores.get(a)-scores.get(b)||a-b);
  if(order.length<2||scores.get(order[0])===scores.get(order.at(-1)))return new Map();
  const out=new Map();
  for(let start=0;start<order.length;){
    let end=start+1;while(end<order.length&&scores.get(order[end])===scores.get(order[start]))end++;
    const rank=(start+end-1)/2/(order.length-1);
    for(let i=start;i<end;i++)out.set(order[i],rank);
    start=end;
  }
  return out;
}

export function fuseFeatures(features, weights, ids) {
  const w=CHANNELS.map(c=>weights[c]);
  if(w.some(x=>!Number.isFinite(x)||x<0)||Math.abs(w.reduce((a,b)=>a+b,0)-1)>1e-9)throw new Error('Invalid normalized hybrid weights');
  const active=CHANNELS.filter(c=>features[c]?.size&&weights[c]>0);
  const total=active.reduce((sum,c)=>sum+weights[c],0);
  return {active,scores:new Map(ids.map(id=>[id,total?active.reduce((sum,c)=>sum+weights[c]*(features[c].get(id)??.5),0)/total:(features.popularity?.get(id)??0)]))};
}

export function hybridFeatures(data,preferences) {
  const ids=new Set(data.movies.map(movie=>movie.id));
  const unseen=data.movies.filter(movie=>!preferences[movie.id]);
  const unseenIds=new Set(unseen.map(movie=>movie.id));
  const signals=Object.entries(preferences).map(([id,p])=>[Number(id),p.rating===null?(p.watchlisted ? .35 : 0):(p.rating-3)/2]).filter(([id,w])=>ids.has(id)&&Number.isFinite(w)&&w!==0);
  const content=new Map(), co=new Map();
  if(signals.length)for(const movie of unseen)content.set(movie.id,signals.reduce((score,[seed,w])=>score+w*similarity(data,seed,movie.id),0));
  for(const [seed,w] of signals){
    const rows=data.collaborative?.hybrid_neighbors?.[seed];
    if(!Array.isArray(rows))continue;
    const used=new Set();
    for(const row of rows.slice(0,EDGE_LIMIT)){
      if(!row||!unseenIds.has(row.movie_id)||used.has(row.movie_id)||!Number.isFinite(row.score)||row.score<=0||row.score>1||!Number.isInteger(row.co_likes)||row.co_likes<5)continue;
      used.add(row.movie_id);co.set(row.movie_id,(co.get(row.movie_id)??0)+w*row.score);
    }
  }
  const matrix=matrixScores(data,preferences);
  const maxVotes=data.movies.reduce((max,movie)=>Math.max(max,movie.vote_count),0);
  const popularity=new Map(unseen.map(movie=>[movie.id,maxVotes?Math.log1p(movie.vote_count)/Math.log1p(maxVotes):0]));
  return {unseen,signalCount:signals.length,matchedRatings:matrix.matchedRatings,features:{
    content:signedNormalize(content),collaborative:signedNormalize(co),matrix:percentiles(new Map(matrix.items.map(item=>[item.movie.id,item.score]))),popularity
  }};
}

export function rankHybrid(data,preferences,limit=24){
  if(!Number.isInteger(limit)||limit<1||limit>50)throw new Error('Invalid hybrid limit');
  if(!hybridAvailable(data))throw new Error('Hybrid model unavailable');
  const {unseen,signalCount,matchedRatings,features}=hybridFeatures(data,preferences);
  const {active,scores}=fuseFeatures(features,data.hybrid.weights,unseen.map(movie=>movie.id));
  const labels={content:'Movie content',collaborative:'Audience overlap',matrix:'Learned taste',popularity:'Popularity'};
  const items=unseen.map(movie=>{
    // Reasons describe present positive signals, not fabricated probabilities.
    const reasons=active.filter(c=>c!=='popularity'&&features[c].has(movie.id)&&features[c].get(movie.id)>.5)
      .sort((a,b)=>data.hybrid.weights[b]*(features[b].get(movie.id)-.5)-data.hybrid.weights[a]*(features[a].get(movie.id)-.5)).map(c=>labels[c]);
    return {movie,score:scores.get(movie.id),reason:reasons.length?`Matched: ${reasons.join(' · ')}`:'Ranked by available signals and popularity.'};
  }).sort((a,b)=>b.score-a.score||b.movie.vote_count-a.movie.vote_count||a.movie.id-b.movie.id).slice(0,limit);
  return {method:data.hybrid.method,items,active,signalCount,matchedRatings};
}
