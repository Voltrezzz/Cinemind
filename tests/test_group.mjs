import test from 'node:test';
import assert from 'node:assert/strict';
import {rankGroup} from '../web/group.mjs';
import {CatalogGraph} from '../web/knowledge_graph.mjs';
import {BM25Index} from '../web/search_engine.mjs';

test('group ranks favor balance, bound input and exclude all seeds',()=>{
  const movies=[1,2,3,4,5].map(id=>({id,vote_count:100-id}));
  const similarities={1:{3:.99,4:.6,5:0},2:{3:0,4:.6,5:.99}};
  const data={movies, similarities};
  const ranked=rankGroup(data,[1,2]);assert.equal(ranked[0].movie.id,4);assert.ok(ranked.every(row=>![1,2].includes(row.movie.id)));
  assert.deepEqual(rankGroup(data,[2,1]).map(x=>x.movie.id),ranked.map(x=>x.movie.id));
  assert.throws(()=>rankGroup(data,[1]));assert.throws(()=>rankGroup(data,[1,100]));
});
test('metadata graph uses provider IDs (not same names) and lexical search indexes credits',()=>{
  const actor={id:1,name:'Shared Actor'},make=(id,cast)=>({id,title:`Film ${id}`,overview:'',genres:[],vote_count:0,details:{cast:[cast],directors:[],keywords:[]}});
  const movies=[make(1,actor),make(2,actor),make(3,{id:2,name:actor.name})];
  const result=new CatalogGraph(movies).related(1);assert.deepEqual(result.map(x=>x.movie.id),[2]);assert.equal(result[0].paths[0].entityId,1);
  assert.equal(new BM25Index(movies).search('Shared Actor').length,3);
});
