// Conservative, explicit grammar for metadata that the current catalog has.
// Unknown runtime/provider/person constraints are not silently treated as facts.
import {normalizeText,terms} from './search_engine.mjs';
const YEAR_MIN=1870,YEAR_MAX=2200;
const escapeRE=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
export const emptyConstraints=()=>({minYear:null,maxYear:null,minRating:null,includeGenres:[],excludeGenres:[]});
const maxDefined=(a,b)=>a===null?b:b===null?a:Math.max(a,b);
const minDefined=(a,b)=>a===null?b:b===null?a:Math.min(a,b);
export function mergeConstraints(a=emptyConstraints(),b=emptyConstraints()){
  return {minYear:maxDefined(a.minYear,b.minYear),maxYear:minDefined(a.maxYear,b.maxYear),minRating:maxDefined(a.minRating,b.minRating),includeGenres:[...new Set([...a.includeGenres,...b.includeGenres])],excludeGenres:[...new Set([...a.excludeGenres,...b.excludeGenres])]};
}
export function validateConstraints(c){
  if(c.minYear!==null&&c.maxYear!==null&&c.minYear>c.maxYear)return 'The requested release-year range is contradictory.';
  if(c.includeGenres.some(g=>c.excludeGenres.includes(g)))return 'A genre cannot be both required and excluded.';
  return null;
}
export function constraintLabels(c){
  const labels=[];
  if(c.minYear!==null&&c.minYear===c.maxYear)labels.push(`Released ${c.minYear}`);
  else{if(c.minYear!==null)labels.push(`Released ${c.minYear} or later`);if(c.maxYear!==null)labels.push(`Released ${c.maxYear} or earlier`);}
  if(c.minRating!==null)labels.push(`TMDB/catalog rating ≥ ${c.minRating}/10`);
  for(const genre of c.includeGenres)labels.push(`Genre: ${genre}`);
  for(const genre of c.excludeGenres)labels.push(`Exclude: ${genre}`);
  return labels;
}
export function extractConstraints(raw,movies){
  let text=String(raw), c=emptyConstraints(), errors=[], explicit=false;
  const edit=(pattern,apply)=>{text=text.replace(pattern,(...args)=>{explicit=true;apply(...args.slice(1,-2));return ' ';});};
  const year=(a,b)=>{
    if([a,b].some(n=>n!==null&&(!Number.isInteger(n)||n<YEAR_MIN||n>YEAR_MAX))){errors.push('Use release years between 1870 and 2200.');return;}
    c.minYear=maxDefined(c.minYear,a);c.maxYear=minDefined(c.maxYear,b);
  };
  edit(/\b(?:released\s+)?(?:between\s+|from\s+)(\d{4})\s+(?:and|to|through)\s+(\d{4})\b/gi,(a,b)=>year(+a,+b));
  edit(/\b(?:released\s+)?after\s+(\d{4})\b/gi,a=>year(+a+1,null));
  edit(/\b(?:released\s+)?before\s+(\d{4})\b/gi,a=>year(null,+a-1));
  edit(/\b(?:released\s+)?since\s+(\d{4})\b/gi,a=>year(+a,null));
  edit(/\b(?:released\s+in\s+|year\s*:\s*)(\d{4})\b/gi,a=>year(+a,+a));
  edit(/\b(?:rating\s*(?:>=|≥|:|at least)\s*|rated\s+at least\s+)(-?\d+(?:\.\d+)?)(?:\s*\/\s*10)?(?![\d.])/gi,a=>{const n=+a;if(n<0||n>10)errors.push('Use a catalog rating from 0 to 10.');else c.minRating=maxDefined(c.minRating,n);});
  edit(/\bat least\s+(-?\d+(?:\.\d+)?)\s*\/\s*10\b/gi,a=>{const n=+a;if(n<0||n>10)errors.push('Use a catalog rating from 0 to 10.');else c.minRating=maxDefined(c.minRating,n);});
  const genreMap=new Map([...new Set(movies.flatMap(m=>m.genres))].map(g=>[normalizeText(g),g]));
  if(genreMap.has('science fiction')){genreMap.set('sci-fi',genreMap.get('science fiction'));genreMap.set('sci fi',genreMap.get('science fiction'));}
  if(genreMap.size){
    const names=[...genreMap.keys()].sort((a,b)=>b.length-a.length).map(escapeRE).join('|');
    edit(new RegExp(`\\b(?:genre\\s*:\\s*|only\\s+)(${names})(?![\\p{L}\\p{N}])`,'giu'),name=>c.includeGenres.push(genreMap.get(normalizeText(name))));
    edit(new RegExp(`\\b(?:no|not|without|exclude)\\s+(${names})(?![\\p{L}\\p{N}])`,'giu'),name=>c.excludeGenres.push(genreMap.get(normalizeText(name))));
  }
  // Explicit but unsupported or malformed constraints must not produce
  // results presented as satisfying those constraints.
  if(/\bgenre\s*:/i.test(text))errors.push('That genre is not recognized in this catalog.');
  if(/\b(?:runtime|running time|duration|under\s+\d+\s*(?:minutes|hours)|over\s+\d+\s*(?:minutes|hours)|on\s+(?:netflix|prime video|disney\+|hulu)|directed by|starring)\b/i.test(text))errors.push('This catalog cannot verify runtime, streaming availability, cast or director constraints.');
  if(/\b(?:rating\s*(?:>=|≥|:|at least)|year\s*:)/i.test(text))errors.push('Use a numeric year or rating threshold.');
  c.includeGenres=[...new Set(c.includeGenres)];c.excludeGenres=[...new Set(c.excludeGenres)];
  const conflict=validateConstraints(c);if(conflict)errors.push(conflict);
  text=text.replace(/[\s,;]+/g,' ').trim().replace(/^[,.;]+|[,.;]+$/g,'').trim();
  if(explicit&&!terms(text).length)text='';
  return {text,constraints:c,explicit,errors};
}
export function eligible(movie,c){
  if(c.minYear!==null&&(movie.release_year===null||movie.release_year===undefined||movie.release_year<c.minYear))return false;
  if(c.maxYear!==null&&(movie.release_year===null||movie.release_year===undefined||movie.release_year>c.maxYear))return false;
  if(c.minRating!==null&&(!movie.vote_count||!Number.isFinite(movie.rating)||movie.rating<c.minRating))return false;
  return c.includeGenres.every(g=>movie.genres.includes(g))&&!c.excludeGenres.some(g=>movie.genres.includes(g));
}
