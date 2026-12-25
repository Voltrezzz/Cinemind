import test from 'node:test';
import assert from 'node:assert/strict';
import {createWorkerSearch} from '../web/semantic_worker_client.mjs';
import {createHybridSearch} from '../web/search_engine.mjs';

const movie={id:1,title:'Space film',genres:['Science Fiction'],overview:'Astronaut in space',vote_count:10};
const movies=[movie];
function fixture(){const workers=[];const make=()=>{const w={terminated:false,postMessage(message){this.message=message;},terminate(){this.terminated=true;}};workers.push(w);return w;};return {workers,make};}
test('slow semantic initialization returns keyword fallback and later reuses worker',async()=>{
  const {workers,make}=fixture();const search=createWorkerSearch(make,{softMs:10,hardMs:500});
  const hybrid=createHybridSearch(search);
  assert.equal((await hybrid(movies,'space')).mode,'lexical-fallback');
  assert.equal(workers.length,1);assert.equal(workers[0].terminated,false);
  const w=workers[0];w.onmessage({data:{id:w.message.id,items:[{movie,similarity:1}]}});
  const next=hybrid(movies,'space');w.onmessage({data:{id:w.message.id,items:[{movie,similarity:1}]}});
  assert.equal((await next).mode,'hybrid');assert.equal(workers.length,1);
});
test('hard timeout terminates hung worker and permits retry',async()=>{
  const {workers,make}=fixture();const search=createWorkerSearch(make,{softMs:5,hardMs:20});
  await assert.rejects(search(movies,'space',1));await new Promise(r=>setTimeout(r,30));
  assert.equal(workers[0].terminated,true);
  const retry=search(movies,'space',1);const w=workers[1];w.onmessage({data:{id:w.message.id,items:[]}});
  assert.deepEqual(await retry,[]);
});
test('aborted search does not deliver stale results',async()=>{
  const {workers,make}=fixture();const search=createWorkerSearch(make,{softMs:100,hardMs:500});
  const controller=new AbortController();const p=search(movies,'space',1,()=>{},controller.signal);controller.abort();
  await assert.rejects(p,{name:'AbortError'});const w=workers[0];w.onmessage({data:{id:w.message.id,items:[]}});
});
