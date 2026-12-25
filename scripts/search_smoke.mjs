// Diagnostic over a real catalog snapshot (no human relevance labels).
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {BM25Index,titleKey,tokens} from '../web/search_engine.mjs';
import {CatalogSpeller} from '../web/spelling.mjs';
import {CatalogGraph} from '../web/knowledge_graph.mjs';
const data=JSON.parse(readFileSync(process.argv[2],'utf8'));
assert.equal(data.source,'tmdb');
const movies=data.movies,index=new BM25Index(movies),speller=new CatalogSpeller(movies),graph=new CatalogGraph(movies);
const titles=[...new Map(movies.filter(m=>titleKey(m.title)).map(m=>[titleKey(m.title),m.title])).values()];
let exactHits=0;for(const title of titles){const row=index.search(title,null,1)[0];if(row&&titleKey(row.movie.title)===titleKey(title))exactHits++;}
assert.equal(exactHits,titles.length);
// Deterministic generated adjacent swaps, not actual user typo logs.
const words=[...new Set(movies.flatMap(m=>tokens(m.title)).filter(w=>/^[a-z]{4,20}$/.test(w)))].sort();
let cases=0,correct=0,abstained=0,wrong=0;
for(const word of words){
  if(cases>=120)break;
  let i=1;while(i<word.length&&word[i]===word[i-1])i++;
  if(i===word.length)continue;
  const typo=word.slice(0,i-1)+word[i]+word[i-1]+word.slice(i+1);
  if(speller.known.has(typo))continue;
  cases++;const suggestion=speller.suggest(typo);if(suggestion===word)correct++;else if(!suggestion)abstained++;else wrong++;
}
let graphPaths=0;
for(const seed of movies){for(const row of graph.related(seed.id,3)){assert.notEqual(row.movie.id,seed.id);for(const path of row.paths){
  if(path.kind==='genre')assert.ok(seed.genres.includes(path.label)&&row.movie.genres.includes(path.label));
  else if(path.kind==='plot-term')assert.ok(tokens(seed.overview).includes(path.label)&&tokens(row.movie.overview).includes(path.label));
  else {const field={cast:'cast',director:'directors',keyword:'keywords'}[path.kind];assert.ok(field&&seed.details?.[field].some(e=>e.id===path.entityId)&&row.movie.details?.[field].some(e=>e.id===path.entityId));}graphPaths++;
}}}
console.log('Search diagnostics '+JSON.stringify({catalog_movies:movies.length,distinct_normalized_titles:titles.length,exact_title_top1:exactHits,generated_typo_cases:cases,correct_suggestions:correct,abstentions:abstained,incorrect_suggestions:wrong,verified_graph_paths:graphPaths}));
