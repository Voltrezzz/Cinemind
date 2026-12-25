import test from 'node:test';
import assert from 'node:assert/strict';
import {extractConstraints,eligible,mergeConstraints,validateConstraints} from '../web/constraints.mjs';
import {discoveryTurn} from '../web/discovery.mjs';
import {createHybridSearch} from '../web/search_engine.mjs';
const movies=[{id:1,title:'Space',overview:'A desert voyage',genres:['Science Fiction'],release_year:2015,rating:8,vote_count:100}, {id:2,title:'Haunted',overview:'A desert voyage',genres:['Horror','Science Fiction'],release_year:2018,rating:9,vote_count:20},{id:3,title:'Old Space',overview:'A desert voyage',genres:['Science Fiction'],release_year:1999,rating:9,vote_count:20},{id:4,title:'Unknown',overview:'A desert voyage',genres:['Science Fiction'],release_year:null,rating:9,vote_count:0}];
test('extracts strict year bounds, catalog rating, inclusion and exclusion',()=>{
  const r=extractConstraints('desert after 2010 before 2020 rating >= 7 genre: sci-fi no horror',movies);
  assert.equal(r.text,'desert');assert.equal(r.errors.length,0);
  assert.deepEqual(r.constraints,{minYear:2011,maxYear:2019,minRating:7,includeGenres:['Science Fiction'],excludeGenres:['Horror']});
  assert.deepEqual(movies.filter(m=>eligible(m,r.constraints)).map(m=>m.id),[1]);
  assert.ok(extractConstraints('after 2020 before 2010',movies).errors.length);
  assert.ok(extractConstraints('rating >= 12',movies).errors.length);
  assert.ok(extractConstraints('genre: obscure',movies).errors.length);
  assert.ok(extractConstraints('on Netflix',movies).errors.length);
  assert.ok(extractConstraints('under 90 minutes',movies).errors.length);
  assert.ok(validateConstraints(mergeConstraints(r.constraints,extractConstraints('before 2000',movies).constraints)));
});
test('constraint-only refinements retain topic, filter without dense truncation, reject unsupported',async()=>{
  const search=createHybridSearch(async()=>movies.map(movie=>({movie,similarity:.9})));
  const opts={search,mode:'hybrid'};
  const first=await discoveryTurn(movies,'desert',null,opts);
  const constrained=await discoveryTurn(movies,'after 2010 no horror',first.state,opts);
  assert.equal(constrained.state.query,'desert');assert.deepEqual(constrained.items.map(x=>x.movie.id),[1]);
  assert.match(constrained.answer,/Released 2011 or later/);
  const empty=await discoveryTurn(movies,'before 2000',constrained.state,opts);assert.equal(empty.mode,'clarification');
  const filterOnly=await discoveryTurn(movies,'year: 2015',null,opts);assert.equal(filterOnly.items[0].movie.id,1);
  const unavailable=await discoveryTurn(movies,'desert on Netflix',null,opts);assert.equal(unavailable.mode,'clarification');
});
