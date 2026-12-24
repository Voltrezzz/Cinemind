import test from 'node:test';
import assert from 'node:assert/strict';
import {audienceMatches} from '../web/collaborative.mjs';

const data = {source:'tmdb', movies:[{id:11,title:'One'},{id:22,title:'Two'},{id:33,title:'Three'}],
  collaborative:{method:'item-colike-cosine-v1', minimum_pair_support:5, neighbors:{11:[
    {movie_id:22,score:.5,co_likes:10},{movie_id:33,score:.2,co_likes:5},
    {movie_id:11,score:1,co_likes:100},{movie_id:99,score:.8,co_likes:10},
    {movie_id:22,score:.5,co_likes:10},{movie_id:33,score:.2,co_likes:1}
  ]}}};

test('read only mapped supported unique audience associations in fitted order',()=>{
  assert.deepEqual(audienceMatches(data,11).map(x=>[x.movie.id,x.co_likes]),[[22,10],[33,5]]);
  assert.equal(audienceMatches(data,11,1).length,1);
  assert.deepEqual(audienceMatches(data,99),[]);
  assert.deepEqual(audienceMatches(data,22),[]);
  assert.deepEqual(audienceMatches({...data, source:'demo'},11),[]);
  assert.deepEqual(audienceMatches({...data, collaborative:undefined},11),[]);
  assert.throws(()=>audienceMatches(data,11,0));
});
