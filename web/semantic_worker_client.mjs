// Soft deadline returns lexical results; one worker can finish warming for
// the next search. Hard deadline releases a genuinely hung worker.
export function createWorkerSearch(makeWorker,{softMs=12000,hardMs=180000}={}) {
  let worker=null, job=null, sequence=0;
  function close() { if(worker)worker.terminate(); worker=null; }
  return (movies,query,limit,onProgress=()=>{},signal) => {
    if(signal?.aborted)return Promise.reject(new DOMException('Aborted','AbortError'));
    if(job)return Promise.reject(new Error('Semantic model is warming in the background'));
    return new Promise((resolve,reject)=>{
      const id=++sequence;
      let settled=false,soft,hard;
      const settle=(error,items)=>{
        if(settled)return;settled=true;clearTimeout(soft);
        signal?.removeEventListener('abort',abort);
        error?reject(error):resolve(items);
      };
      const finish=(error,items,terminate=false)=>{
        if(job!==id)return;clearTimeout(hard);job=null;
        if(worker){worker.onmessage=null;worker.onerror=null;worker.onmessageerror=null;}
        if(terminate)close();settle(error,items);
      };
      const abort=()=>settle(new DOMException('Aborted','AbortError'));
      try {
        if(!worker)worker=makeWorker();job=id;
        worker.onmessage=({data})=>{
          if(data?.id!==id||job!==id)return;
          if(typeof data.progress==='string'){if(!settled)onProgress(data.progress);return;}
          if(data.error||!Array.isArray(data.items))finish(new Error('Semantic model unavailable'),null,true);
          else finish(null,data.items);
        };
        worker.onerror=worker.onmessageerror=()=>finish(new Error('Semantic worker failed'),null,true);
        signal?.addEventListener('abort',abort,{once:true});
        soft=setTimeout(()=>settle(new Error('Semantic model is warming in the background')),softMs);
        hard=setTimeout(()=>finish(new Error('Semantic model did not finish'),null,true),hardMs);
        worker.postMessage({id,movies,query,limit});
        onProgress('Preparing semantic search in the background.');
      }catch(error){if(job===id)finish(error,null,true);else settle(error);}
    });
  };
}
