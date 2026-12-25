import {similarity} from './vector_catalog.mjs';

// Equal viewer influence. Tied items get their average positional utility;
// zero observed affinity is always zero rather than an arbitrary tie-break.
export function rankGroup(data,seeds,limit=8){
  if(!Array.isArray(seeds)||seeds.length<2||seeds.length>5||!Number.isInteger(limit)||limit<1||limit>50)throw new Error('Choose 2–5 favorite films and a valid limit');
  const ids=new Set(data.movies.map(m=>m.id));
  if(seeds.some(id=>!ids.has(id)))throw new Error('Choose films from this catalog');
  const excluded=new Set(seeds), candidates=data.movies.filter(m=>!excluded.has(m.id));
  if(!candidates.length)return [];
  const columns=seeds.map(seed=>{
    const rows=candidates.map(movie=>({id:movie.id,value:similarity(data,seed,movie.id)??0})).sort((a,b)=>b.value-a.value||a.id-b.id);
    const scores=new Map();
    for(let start=0;start<rows.length;){
      let end=start+1;while(end<rows.length&&Math.abs(rows[end].value-rows[start].value)<1e-12)end++;
      const utility=rows[start].value>0?1-(start+end-1)/(2*rows.length):0;
      for(let i=start;i<end;i++)scores.set(rows[i].id,{utility,similarity:rows[i].value});
      start=end;
    }
    return scores;
  });
  return candidates.map(movie=>{
    const profiles=columns.map(column=>column.get(movie.id));
    const average=profiles.reduce((sum,p)=>sum+p.utility,0)/profiles.length;
    const least=Math.min(...profiles.map(p=>p.utility));
    return {movie,score:.5*average+.5*least,average,least,affinities:profiles.map(p=>p.similarity)};
  }).filter(row=>row.score>0).sort((a,b)=>b.score-a.score||b.least-a.least||b.movie.vote_count-a.movie.vote_count||a.movie.id-b.movie.id).slice(0,limit);
}
