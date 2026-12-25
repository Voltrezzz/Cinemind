import test from 'node:test';
import assert from 'node:assert/strict';
import {CatalogGraph,graphFor} from '../web/knowledge_graph.mjs';
const movies=[{id:1,title:'A',overview:'Desert prophecy and survival',genres:['Science Fiction']},{id:2,title:'B',overview:'Desert prophecy on a planet',genres:['Science Fiction']},{id:3,title:'C',overview:'A romance after a storm',genres:['Romance']},{id:4,title:'D',overview:'A desert journey',genres:['Adventure']}];
test('typed graph two-hop paths are grounded in both movies, no self edges',()=>{
  const graph=new CatalogGraph(movies);const out=graph.related(1);
  assert.equal(out[0].movie.id,2);assert.ok(out[0].paths.some(p=>p.kind==='genre'&&p.label==='Science Fiction'));
  assert.ok(out[0].paths.some(p=>p.kind==='plot-term'&&p.label==='prophecy'));
  assert.ok(out.every(x=>x.movie.id!==1));assert.deepEqual(graph.related(999),[]);
  assert.deepEqual(graph.related(1,6,new Set([3])),[]);
  for(const row of out)for(const path of row.paths){
    if(path.kind==='genre')assert.ok(row.movie.genres.includes(path.label));else assert.ok(row.movie.overview.toLowerCase().includes(path.label));
  }
  assert.equal(graphFor(movies),graphFor(movies));assert.notEqual(graphFor([...movies]),graphFor(movies));
});
