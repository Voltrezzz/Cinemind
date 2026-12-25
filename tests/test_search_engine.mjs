import test from 'node:test';
import assert from 'node:assert/strict';
import {BM25Index,createHybridSearch,fuseRanks} from '../web/search_engine.mjs';
const films=[{id:1,title:'Dune',overview:'A desert planet and a prophetic vision',genres:['Science Fiction'],vote_count:100},{id:2,title:'The Ocean',overview:'A sailor crossing a stormy sea',genres:['Drama'],vote_count:10},{id:3,title:'A Desert Story',overview:'Survival in a desert',genres:['Adventure'],vote_count:20}];
test('BM25 uses postings, exact title, repeated query invariance, and filters',()=>{
  const ix=new BM25Index(films);
  assert.equal(ix.search('DÚNE')[0].movie.id,1);
  assert.deepEqual(ix.search('desert desert'),ix.search('desert'));
  assert.deepEqual(ix.search('desert',new Set([3])).map(x=>x.movie.id),[3]);
  assert.equal(ix.search('xyzzy').length,0);
});
test('RRF gives rank agreement credit, deduplicates and preserves exact titles',()=>{
  const lex=new BM25Index(films).search('desert');
  const rows=fuseRanks(lex,[{movie:films[0]},{movie:films[1]},{movie:films[0]}]);
  assert.equal(rows[0].movie.id,1);assert.equal(new Set(rows.map(r=>r.movie.id)).size,rows.length);
  assert.equal(fuseRanks(new BM25Index(films).search('Dune'),[{movie:films[1]}])[0].movie.id,1);
});
test('hybrid runs real adapter contract, filter before fusion, honest fallback and lexical-only',async()=>{
  let calls=0;const search=createHybridSearch(async()=>{calls++;return films.map(movie=>({movie,similarity:.5}));});
  const combined=await search(films,'desert',{allowed:new Set([3])});
  assert.equal(combined.mode,'hybrid');assert.deepEqual(combined.items.map(x=>x.movie.id),[3]);
  assert.match(combined.items[0].reason,/Semantic retrieval/);
  await search(films,'desert',{mode:'lexical'});assert.equal(calls,1);
  const fallback=await createHybridSearch(async()=>{throw Error('offline');})(films,'Dune');
  assert.equal(fallback.mode,'lexical-fallback');assert.equal(fallback.items[0].movie.id,1);
});
