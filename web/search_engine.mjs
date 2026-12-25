// Sparse BM25 inverted index + dense reciprocal rank fusion.
// The scores are ranking signals, never probabilities of relevance.
export const SEARCH_METHOD='bm25-minilm-rrf-v1';
export const RRF_K=60, RETRIEVAL_DEPTH=50;
const STOP=new Set('a an the and or of to in on at for with is are was were be been about that this it by from as i me my find show movie movies film films please'.split(' '));
export const normalizeText=text=>String(text??'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase();
export const tokens=text=>normalizeText(text).match(/[\p{L}\p{N}]+/gu)??[];
export const terms=text=>tokens(text).filter(t=>!STOP.has(t));
export const titleKey=text=>tokens(text).join(' ');
const popularity=(a,b)=>(b.vote_count??0)-(a.vote_count??0)||a.id-b.id;

export class BM25Index {
  constructor(movies){
    this.movies=new Map(movies.map(m=>[m.id,m]));
    if(this.movies.size!==movies.length)throw new Error('Duplicate catalog movie ID');
    this.postings=new Map();this.lengths=new Map();this.titles=new Map();let total=0;
    for(const movie of movies){
      const title=titleKey(movie.title);if(!this.titles.has(title))this.titles.set(title,[]);this.titles.get(title).push(movie.id);
      // Title and genre terms are repeated once to give metadata modest weight.
      const metadata=['cast','directors','keywords'].flatMap(field=>(movie.details?.[field]??[]).map(entity=>entity.name)).join(' ');
      const words=terms(`${movie.title} ${movie.title} ${movie.genres.join(' ')} ${movie.genres.join(' ')} ${movie.overview??''} ${metadata}`);
      this.lengths.set(movie.id,words.length);total+=words.length;
      const counts=new Map();for(const t of words)counts.set(t,(counts.get(t)??0)+1);
      for(const [t,tf] of counts){if(!this.postings.has(t))this.postings.set(t,new Map());this.postings.get(t).set(movie.id,tf);}
    }
    this.average=total/Math.max(1,movies.length)||1;
  }
  search(query,allowed=null,limit=RETRIEVAL_DEPTH){
    const qs=[...new Set(terms(query))], scores=new Map(), exact=new Set(this.titles.get(titleKey(query))??[]);
    for(const term of qs){
      const posting=this.postings.get(term);if(!posting)continue;
      const idf=Math.log1p((this.movies.size-posting.size+.5)/(posting.size+.5));
      for(const [id,tf] of posting){if(allowed&&!allowed.has(id))continue;
        const length=this.lengths.get(id), k1=1.2, b=.75;
        scores.set(id,(scores.get(id)??0)+idf*(tf*(k1+1))/(tf+k1*(1-b+b*length/this.average)));
      }
    }
    for(const id of exact)if(!allowed||allowed.has(id))scores.set(id,scores.get(id)??0);
    return [...scores].map(([id,score])=>({movie:this.movies.get(id),score,exact:exact.has(id),matched:qs.filter(t=>this.postings.get(t)?.has(id))}))
      .sort((a,b)=>Number(b.exact)-Number(a.exact)||b.score-a.score||popularity(a.movie,b.movie)).slice(0,limit);
  }
}

export function fuseRanks(lexical,dense,limit=12){
  const rows=new Map();
  for(const [channel,items] of [['lexical',lexical],['dense',dense]]){
    const seen=new Set();items.slice(0,RETRIEVAL_DEPTH).forEach((item,i)=>{
      const id=item.movie.id;if(seen.has(id))return;seen.add(id);
      const row=rows.get(id)??{movie:item.movie,score:0,exact:false,matched:[],lexicalRank:null,denseRank:null};
      row.score+=1/(RRF_K+i+1);row[`${channel}Rank`]=i+1;
      if(channel==='lexical'){row.exact=item.exact;row.matched=item.matched;}
      rows.set(id,row);
    });
  }
  return [...rows.values()].sort((a,b)=>Number(b.exact)-Number(a.exact)||b.score-a.score||popularity(a.movie,b.movie)).slice(0,limit)
    .map(row=>({...row,reason:row.exact?'Exact title match.':[
      row.lexicalRank!==null?`Keyword match${row.matched.length?`: ${row.matched.slice(0,5).join(', ')}`:''}`:null,
      row.denseRank!==null?'Semantic retrieval':null].filter(Boolean).join(' · ')}));
}

export function createHybridSearch(denseSearch){
  let lastMovies, index;
  return async(movies,query,options={})=>{
    const {limit=12,mode='hybrid',allowed=null,onProgress=()=>{},signal}=options;
    if(!query.trim()||query.length>500||!Number.isInteger(limit)||limit<1||limit>50)throw new Error('Use a description of 1–500 characters and a limit of 1–50');
    if(lastMovies!==movies){index=new BM25Index(movies);lastMovies=movies;}
    const lexical=index.search(query,allowed);
    if(!movies.length||allowed?.size===0)return {method:SEARCH_METHOD,mode:'lexical',items:[]};
    if(mode==='lexical')return {method:SEARCH_METHOD,mode:'lexical',items:fuseRanks(lexical,[],limit)};
    try{
      // Rank the whole snapshot once so hard metadata filters can be applied
      // before the two top-50 channel lists are fused, without re-embedding.
      const dense=(await denseSearch(movies,query,movies.length,onProgress,signal)).filter(row=>!allowed||allowed.has(row.movie.id));
      if(signal?.aborted)throw new DOMException('Aborted','AbortError');
      return {method:SEARCH_METHOD,mode:'hybrid',items:fuseRanks(lexical,dense,limit)};
    }catch(error){
      if(signal?.aborted||error?.name==='AbortError')throw error;
      return {method:SEARCH_METHOD,mode:'lexical-fallback',items:fuseRanks(lexical,[],limit)};
    }
  };
}
