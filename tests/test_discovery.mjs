import test from 'node:test';
import assert from 'node:assert/strict';
import {discoveryTurn} from '../web/discovery.mjs';
import {createHybridSearch} from '../web/search_engine.mjs';
const movies=Array.from({length:15},(_,i)=>({id:i+1,title:`Space ${i+1}`,overview:'A desert planet and a voyage.',genres:['Science Fiction'],release_year:2000+i,vote_count:15-i}));
const search=createHybridSearch(async()=>{throw Error('offline');});
const options={search,mode:'lexical'};
test('multi-turn retrieval, pagination context, grounded why, reset',async()=>{
  const first=await discoveryTurn(movies,'desert',null,options);
  assert.equal(first.items.length,12);assert.equal(first.state.query,'desert');
  const why=await discoveryTurn(movies,'why first',first.state,options);
  assert.equal(why.items[0].movie.id,first.items[0].movie.id);assert.match(why.answer,/Catalog synopsis: “A desert planet and a voyage./);
  assert.equal(why.state,first.state);
  const more=await discoveryTurn(movies,'more',first.state,options);
  assert.equal(more.items.length,3);assert.ok(more.items.every(r=>!first.state.shown.includes(r.movie.id)));
  assert.equal((await discoveryTurn(movies,'start over',more.state,options)).state,null);
});
test('graph title lookup, unknown title clarification, no fabricated movie',async()=>{
  const related=await discoveryTurn(movies,'more like Space 1',null,options);
  assert.equal(related.mode,'graph');assert.equal(related.state.anchor,1);assert.ok(related.items.every(x=>x.movie.id!==1));
  const missing=await discoveryTurn(movies,'more like Made up title',related.state,options);
  assert.equal(missing.mode,'clarification');assert.equal(missing.items.length,0);assert.equal(missing.state,related.state);
  assert.equal((await discoveryTurn(movies,'more',null,options)).mode,'clarification');
});
