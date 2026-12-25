// New-viewer ridge regression against fixed, aggregate movie factors. No
// training user vectors, account IDs, network calls, or shared user histories.
export function matrixAvailable(data) {
  const m = data.matrix;
  return data.source === 'tmdb' && m?.method === 'biased-mf-sgd-v1' && Number.isInteger(m.config?.factors) &&
    m.config.factors >= 1 && m.config.factors <= 64 && Number.isFinite(m.mean) &&
    Number.isInteger(m.minimum_profile_ratings) && m.minimum_profile_ratings >= 2 &&
    Number.isInteger(m.minimum_item_ratings) && m.minimum_item_ratings >= 10 &&
    Number.isFinite(m.fold_in_regularization) && m.fold_in_regularization > 0 &&
    m.items && typeof m.items === 'object' && Object.keys(m.items).length >= m.minimum_profile_ratings;
}

const dot = (a,b) => a.reduce((total,x,i)=>total+x*b[i],0);

export function solveSPD(matrix, rhs) {
  const d = rhs.length;
  const l = Array.from({length:d},()=>Array(d).fill(0));
  for(let i=0;i<d;i++) for(let j=0;j<=i;j++) {
    let v=matrix[i][j];
    for(let k=0;k<j;k++) v-=l[i][k]*l[j][k];
    l[i][j]=i===j?Math.sqrt(v):v/l[j][j];
  }
  const y=Array(d).fill(0), x=Array(d).fill(0);
  for(let i=0;i<d;i++) {
    let v=rhs[i];for(let j=0;j<i;j++)v-=l[i][j]*y[j];y[i]=v/l[i][i];
  }
  for(let i=d-1;i>=0;i--) {
    let v=y[i];for(let j=i+1;j<d;j++)v-=l[j][i]*x[j];x[i]=v/l[i][i];
  }
  return x;
}

function validItems(data) {
  const model=data.matrix, size=model.config.factors;
  return new Map(data.movies.flatMap(movie=>{
    const row=model.items[movie.id];
    return row && Number.isFinite(row.bias) && Array.isArray(row.vector) && row.vector.length===size &&
        row.vector.every(Number.isFinite) && Number.isInteger(row.rating_count) && row.rating_count>=model.minimum_item_ratings ?
      [[movie.id,{movie,...row}]]:[];
  }));
}

export function fitMatrixProfile(data, preferences) {
  if (!matrixAvailable(data)) return {matchedRatings:0, profile:null};
  const m=data.matrix, size=m.config.factors+1, items=validItems(data);
  const matrix=Array.from({length:size},(_,i)=>Array.from({length:size},(_,j)=>i===j?m.fold_in_regularization:0));
  const rhs=Array(size).fill(0);
  let matchedRatings=0;
  for(const [id,item] of items) {
    const stars=preferences[id]?.rating;
    if(!Number.isFinite(stars)||!Number.isInteger(stars*2)||stars<.5||stars>5)continue;
    const x=[1,...item.vector], target=stars-m.mean-item.bias;
    for(let i=0;i<size;i++) {
      rhs[i]+=x[i]*target;
      for(let j=0;j<size;j++)matrix[i][j]+=x[i]*x[j];
    }
    matchedRatings++;
  }
  if(matchedRatings<m.minimum_profile_ratings)return {matchedRatings,profile:null};
  const solution=solveSPD(matrix,rhs);
  return {matchedRatings,profile:solution.every(Number.isFinite)?{bias:solution[0],vector:solution.slice(1)}:null};
}

export function rankMatrix(data, preferences, limit=24) {
  if(!Number.isInteger(limit)||limit<1||limit>50)throw new Error('Invalid matrix ranking limit');
  const result=matrixScores(data,preferences);
  return {...result,items:result.items.slice(0,limit)};
}

// Full candidate predictions for the hybrid. Never truncate before fusion.
export function matrixScores(data, preferences) {
  const {matchedRatings,profile}=fitMatrixProfile(data,preferences);
  if(!profile)return {matchedRatings,ready:false,items:[]};
  const items=[...validItems(data).values()].filter(item=>!preferences[item.movie.id]).map(item=>({
    movie:item.movie,score:data.matrix.mean+profile.bias+item.bias+dot(item.vector,profile.vector),ratingCount:item.rating_count,
  })).filter(item=>Number.isFinite(item.score)).sort((a,b)=>b.score-a.score||b.ratingCount-a.ratingCount||a.movie.id-b.movie.id);
  return {matchedRatings,ready:true,items};
}
