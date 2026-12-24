import {CHANNELS, hybridAvailable, hybridFeatures} from './hybrid.mjs';

export const FEATURES=[...CHANNELS,'collaborative_supported','matrix_supported'];
export const METHOD='monotone-pairwise-ltr-v2';

export function learnedAvailable(data){
  const model=data.learning_to_rank;
  return hybridAvailable(data)&&model?.method===METHOD&&Array.isArray(model.features)&&
    model.features.length===FEATURES.length&&FEATURES.every((name,i)=>name===model.features[i])&&
    Array.isArray(model.coefficients)&&model.coefficients.length===FEATURES.length&&model.coefficients.every(Number.isFinite)&&model.coefficients.slice(0,4).every(w=>w>=0)&&
    Number.isInteger(model.training_pairs)&&model.training_pairs>0;
}

export function featureVector(features,id){
  return [...CHANNELS.map(c=>(features[c]?.get(id)??.5)-.5),
    Number(features.collaborative?.has(id)??false),Number(features.matrix?.has(id)??false)];
}

export function learnedScore(features,id,weights){
  if(weights.length!==FEATURES.length||!weights.every(Number.isFinite))throw new Error('Invalid learned coefficients');
  if(!CHANNELS.slice(0,-1).some(c=>features[c]?.size))return features.popularity?.get(id)??0;
  return featureVector(features,id).reduce((sum,x,i)=>sum+x*weights[i],0);
}

export function rankLearned(data,preferences,limit=24){
  if(!Number.isInteger(limit)||limit<1||limit>50)throw new Error('Invalid ranking limit');
  if(!learnedAvailable(data))throw new Error('Learned ranking model unavailable');
  const {features,unseen,signalCount,matchedRatings}=hybridFeatures(data,preferences);
  const active=CHANNELS.filter(c=>features[c]?.size);
  const personalized=CHANNELS.slice(0,-1).some(c=>features[c]?.size);
  const coefficients=data.learning_to_rank.coefficients;
  const labels=['Content signal','Audience overlap','Latent taste','Popularity','Audience evidence','Latent evidence'];
  const items=unseen.map(movie=>{
    const score=learnedScore(features,movie.id,coefficients);
    const contributions=featureVector(features,movie.id).map((x,i)=>({label:labels[i],value:x*coefficients[i]}))
      .filter(c=>c.value>0).sort((a,b)=>b.value-a.value).slice(0,2);
    const reason=personalized?(contributions.length?`Largest positive model terms: ${contributions.map(c=>c.label).join(' · ')}`:'Ordered by the learned ranking model.'): 'Popular films to start.';
    return {movie,score,reason};
  }).sort((a,b)=>b.score-a.score||b.movie.vote_count-a.movie.vote_count||a.movie.id-b.movie.id).slice(0,limit);
  return {method:METHOD,items,active,signalCount,matchedRatings};
}
