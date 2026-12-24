import test from 'node:test';
import assert from 'node:assert/strict';
import {rankHybrid, signedNormalize, percentiles, fuseFeatures, hybridFeatures} from '../web/hybrid.mjs';

const data={source:'tmdb',movies:[1,2,3,4,5].map(id=>({id,vote_count:10*id})),vectors:{1:{a:1},2:{b:1},3:{a:1},4:{b:1},5:{c:1}},
  hybrid:{method:'validation-weighted-hybrid-v1',edge_limit:64,weights:{content:.25,collaborative:.5,matrix:.1,popularity:.15}},
  collaborative:{hybrid_edge_limit:64,hybrid_neighbors:{1:[{movie_id:3,score:.5,co_likes:10}],2:[{movie_id:4,score:.5,co_likes:10}]}},
  matrix:{method:'biased-mf-sgd-v1',config:{factors:1},mean:3,minimum_profile_ratings:2,minimum_item_ratings:10,fold_in_regularization:1,items:{1:{bias:0,vector:[1],rating_count:10},2:{bias:0,vector:[-1],rating_count:10},3:{bias:0,vector:[1],rating_count:10},4:{bias:0,vector:[-1],rating_count:10}}}};

test('hybrid combines four signals, excludes seen titles and retains unsupported movies',()=>{
  const prefs={1:{rating:5},2:{rating:1}};
  const result=rankHybrid(data,prefs,5);
  assert.deepEqual(result.active,['content','collaborative','matrix','popularity']);
  assert.deepEqual(result.items.map(x=>x.movie.id),[3,5,4]);
  assert.match(result.items[0].reason,/Audience overlap/);
  const other=rankHybrid(data,{1:{rating:1},2:{rating:5}},5);
  assert.equal(other.items[0].movie.id,4);
  assert.deepEqual(rankHybrid(data,{},5).items.map(x=>x.movie.id),[5,4,3,2,1]);
  assert.deepEqual(rankHybrid(data,{},5).active,['popularity']);
  assert.equal(rankHybrid(data,{...prefs,5:{rating:null,watchlisted:true}},5).items.length,2);
  assert.deepEqual(hybridFeatures(data,prefs).features.collaborative.get(4),0);
});

test('normalization, global abstention and neutral missing candidate',()=>{
  assert.deepEqual([...signedNormalize(new Map([[1,-1],[2,0],[3,1]]))],[[1,0],[2,.5],[3,1]]);
  assert.deepEqual([...percentiles(new Map([[1,1],[2,2],[3,2],[4,3]]))],[[1,0],[2,.5],[3,.5],[4,1]]);
  const {active,scores}=fuseFeatures({collaborative:new Map([[1,1]]),popularity:new Map([[1,.2],[2,.8]])},data.hybrid.weights,[1,2]);
  assert.deepEqual(active,['collaborative','popularity']);
  assert.ok(Math.abs(scores.get(2)-(.5*.5+.15*.8)/.65)<1e-10);
});
