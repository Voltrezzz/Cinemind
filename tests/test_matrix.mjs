import test from 'node:test';
import assert from 'node:assert/strict';
import {fitMatrixProfile, rankMatrix} from '../web/matrix.mjs';

const data={source:'tmdb',movies:[1,2,3,4,5,6].map(id=>({id})),matrix:{method:'biased-mf-sgd-v1',config:{factors:1},mean:3,minimum_profile_ratings:2,minimum_item_ratings:10,fold_in_regularization:1,items:{
  1:{bias:0,vector:[1],rating_count:10},2:{bias:0,vector:[-1],rating_count:10},3:{bias:0,vector:[1],rating_count:10},4:{bias:0,vector:[-1],rating_count:10},5:{bias:0,vector:[1],rating_count:5}
}}};
test('ridge fold-in needs supported ratings and respects signed preferences',()=>{
  assert.equal(rankMatrix(data,{1:{rating:5}}).ready,false);
  assert.equal(rankMatrix(data,{1:{rating:5},5:{rating:1}}).matchedRatings,1);
  assert.equal(rankMatrix(data,{1:{rating:5},2:{rating:null,watchlisted:true}}).ready,false);
  const profile=fitMatrixProfile(data,{1:{rating:5},2:{rating:1}});
  assert.equal(profile.matchedRatings,2);
  assert.ok(Math.abs(profile.profile.vector[0]-4/3)<1e-10);
  assert.deepEqual(rankMatrix(data,{1:{rating:5},2:{rating:1}}).items.map(i=>i.movie.id),[3,4]);
  assert.deepEqual(rankMatrix(data,{1:{rating:1},2:{rating:5}}).items.map(i=>i.movie.id),[4,3]);
  assert.deepEqual(rankMatrix(data,{1:{rating:5},2:{rating:1},3:{watchlisted:true}}).items.map(i=>i.movie.id),[4]);
  assert.equal(rankMatrix({...data,source:'demo'},{1:{rating:5},2:{rating:1}}).ready,false);
});
