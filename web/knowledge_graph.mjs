import {terms,normalizeText} from './search_engine.mjs';
// Explicit typed edges: movie -> observed genre / shared synopsis term.
// No inferred cast, director, franchise or ungrounded semantic relationships.
export class CatalogGraph {
  constructor(movies){
    this.movies=new Map(movies.map(m=>[m.id,m]));this.adj=new Map();this.entities=new Map();
    const vocabulary=new Map(), movieTerms=new Map();
    for(const movie of movies){
      const words=new Set(terms(movie.overview??'').filter(w=>w.length>=4&&!/^\d+$/.test(w)));
      movieTerms.set(movie.id,words);for(const word of words)vocabulary.set(word,(vocabulary.get(word)??0)+1);
    }
    for(const movie of movies){
      this.adj.set(movie.id,new Set());
      for(const name of movie.genres)this.link(movie.id,'genre',normalizeText(name),name);
      // Shared terms only; cap each film's graph degree and omit ubiquitous words.
      const words=[...movieTerms.get(movie.id)].filter(w=>vocabulary.get(w)>=2&&vocabulary.get(w)<=Math.max(2,Math.floor(movies.length*.15)))
        .sort((a,b)=>vocabulary.get(a)-vocabulary.get(b)||a.localeCompare(b)).slice(0,16);
      for(const word of words)this.link(movie.id,'plot-term',word,word);
    }
  }
  link(id,kind,key,label){
    const node=`${kind}:${key}`;
    if(!this.entities.has(node))this.entities.set(node,{kind,label,movies:new Set()});
    this.entities.get(node).movies.add(id);this.adj.get(id).add(node);
  }
  related(seed,limit=6,allowed=null){
    if(!Number.isInteger(limit)||limit<1||limit>50)throw new Error('Invalid graph limit');
    const scores=new Map();
    for(const key of this.adj.get(seed)??[]){
      const entity=this.entities.get(key);if(entity.movies.size<2)continue;
      const weight=(entity.kind==='genre'?2:.7)*(1+Math.log((this.movies.size+1)/(entity.movies.size+1)));
      // Two-hop graph traversal, from film through typed catalog entity to film.
      for(const target of entity.movies){
        if(target===seed||(allowed&&!allowed.has(target)))continue;
        if(!scores.has(target))scores.set(target,{movie:this.movies.get(target),score:0,paths:[]});
        const row=scores.get(target);row.score+=weight;row.paths.push({kind:entity.kind,label:entity.label,weight});
      }
    }
    return [...scores.values()].sort((a,b)=>b.score-a.score||(b.movie.vote_count??0)-(a.movie.vote_count??0)||a.movie.id-b.movie.id).slice(0,limit)
      .map(row=>({...row,paths:row.paths.sort((a,b)=>b.weight-a.weight||a.label.localeCompare(b.label)).slice(0,3).map(({kind,label})=>({kind,label}))}));
  }
}
const cachedGraphs=new WeakMap();
export function graphFor(movies){if(!cachedGraphs.has(movies))cachedGraphs.set(movies,new CatalogGraph(movies));return cachedGraphs.get(movies);}
