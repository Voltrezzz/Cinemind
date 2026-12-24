import test from 'node:test';
import assert from 'node:assert/strict';
import {FEATURES, METHOD, learnedAvailable, rankLearned, featureVector, learnedScore} from '../web/learning_to_rank.mjs';

const data={source:'tmdb',movies:[1,2,3,4,5].map(id=>({id,vote_count:10*id})),vectors:{1:{a:1},2:{b:1},3:{a:1},4:{b:1},5:{c:1}},
  hybrid:{method:'validation-weighted-hybrid-v1',edge_limit:64,weights:{content:.25,collaborative:.5,matrix:.1,popularity:.15}},
  collaborative:{hybrid_edge_limit:64,hybrid_neighbors:{1:[{movie_id:3,score:.5,co_likes:10}],2:[{movie_id:4,score:.5,co_likes:10}]}},
  learning_to_rank:{method:METHOD,features:FEATURES,coefficients:[1,2,.5,.1,.1,.1],training_pairs:50}};

test('learned ranker responds to feedback, retains unknown factors, excludes seen, and uses pure popularity cold start',()=>{
  assert.ok(learnedAvailable(data));
  const pref={1:{rating:5},2:{rating:1}};
  const result=rankLearned(data,pref,5);
  assert.deepEqual(result.items.map(x=>x.movie.id),[3,5,4]);
  assert.match(result.items[0].reason,/Audience overlap/);
  assert.equal(rankLearned(data,{1:{rating:1},2:{rating:5}},5).items[0].movie.id,4);
  assert.deepEqual(rankLearned(data,{},5).items.map(x=>x.movie.id),[5,4,3,2,1]);
  assert.equal(rankLearned(data,{...pref,5:{rating:null,watchlisted:true}},5).items.length,2);
});

test('learned schema and neutral-score vs availability parity',()=>{
  assert.equal(learnedAvailable({...data,learning_to_rank:{...data.learning_to_rank,features:[...FEATURES].reverse()}}),false);
  assert.equal(learnedAvailable({...data,learning_to_rank:{...data.learning_to_rank,coefficients:[NaN,1,2,3,4,5]}}),false);
  assert.throws(()=>rankLearned(data,{},0));
  const features={collaborative:new Map([[1,.5]]),popularity:new Map([[1,.8],[2,.2]])};
  assert.deepEqual(featureVector(features,1),[0,0,0,.30000000000000004,1,0]);
  assert.equal(featureVector(features,2)[4],0);
  assert.equal(learnedScore({popularity:features.popularity},1,[0,0,0,-1,0,0]),.8);
});
