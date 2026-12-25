import {normalizeText,tokens} from './search_engine.mjs';

// Optimal string alignment distance with adjacent transpositions.
export function editDistance(a,b,max=2){
  const x=[...a],y=[...b];if(Math.abs(x.length-y.length)>max)return max+1;
  let prevPrev=null,prev=Array.from({length:y.length+1},(_,i)=>i);
  for(let i=1;i<=x.length;i++){
    const row=[i];
    for(let j=1;j<=y.length;j++){
      let v=Math.min(prev[j]+1,row[j-1]+1,prev[j-1]+Number(x[i-1]!==y[j-1]));
      if(i>1&&j>1&&x[i-1]===y[j-2]&&x[i-2]===y[j-1])v=Math.min(v,prevPrev[j-2]+1);
      row.push(v);
    }
    prevPrev=prev;prev=row;
  }
  return Math.min(prev[y.length],max+1);
}
const protectedWords=new Set('after before between since released year rating rated least genre exclude without only more show results another batch first why start over like movies films something please search netflix prime video disney hulu runtime duration director starring minutes hours'.split(' '));
export class CatalogSpeller{
  constructor(movies){
    this.known=new Set(protectedWords);this.buckets=new Map();const dictionary=new Set();
    for(const m of movies){
      for(const t of tokens(`${m.title} ${m.genres.join(' ')}`))if(t.length>=4&&t.length<=32&&/^[\p{L}]+$/u.test(t))dictionary.add(t);
      // Protect known synopsis words even though they aren't replacement candidates.
      for(const t of tokens(m.overview??''))this.known.add(t);
    }
    for(const t of dictionary){this.known.add(t);const len=[...t].length;if(!this.buckets.has(len))this.buckets.set(len,[]);this.buckets.get(len).push(t);}
  }
  correction(word){
    const key=normalizeText(word),length=[...key].length;
    if(length<4||length>32||this.known.has(key)||!/^\p{L}+$/u.test(key))return null;
    const max=length>=8?2:1;let best=max+1,winners=[];
    for(let n=length-max;n<=length+max;n++)for(const candidate of this.buckets.get(n)??[]){
      const d=editDistance(key,candidate,max);if(d>max)continue;
      if(d<best){best=d;winners=[candidate];}else if(d===best)winners.push(candidate);
    }
    if(winners.length!==1)return null;
    const suggestion=winners[0];
    return word===word.toUpperCase()?suggestion.toUpperCase():word[0]===word[0].toUpperCase()?suggestion[0].toUpperCase()+suggestion.slice(1):suggestion;
  }
  suggest(query){
    if(typeof query!=='string'||query.length>500)return null;
    let edits=0,checked=0;
    const revised=query.replace(/\p{L}[\p{L}\p{M}]*/gu,word=>{
      if(edits>=2||checked>=12)return word;
      if(word.length<4||this.known.has(normalizeText(word)))return word;
      checked++;const correction=this.correction(word);if(!correction)return word;edits++;return correction;
    });
    return edits?revised:null;
  }
}
const cache=new WeakMap();
export function spellerFor(movies){if(!cache.has(movies))cache.set(movies,new CatalogSpeller(movies));return cache.get(movies);}
