import { createBrowserSearch } from '../../web/semantic.mjs';
import type { Movie } from './types';

// Model loading and inference never execute on the UI thread.
const search = createBrowserSearch() as unknown as (movies:Movie[],query:string,limit:number,progress:(message:string)=>void)=>Promise<{movie:Movie;similarity:number}[]>;
const scope = self as unknown as { onmessage: ((event: MessageEvent) => void) | null; postMessage: (message: object) => void };
scope.onmessage = async (event: MessageEvent<{id:number; movies:Movie[]; query:string; limit:number}>) => {
  const {id,movies,query,limit}=event.data;
  try {
    const items=await search(movies,query,limit,(progress:string)=>scope.postMessage({id,progress}));
    scope.postMessage({id,items});
  } catch { scope.postMessage({id,error:'Semantic model unavailable'}); }
};
