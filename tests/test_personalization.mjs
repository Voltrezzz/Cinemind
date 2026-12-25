import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {readPreferences, savePreference, rankPreview, STORAGE_KEY} from '../web/personalization.mjs';

const data = JSON.parse(readFileSync(new URL('../docs/static/catalog.json', import.meta.url), 'utf8'));
function storage() {
  const map = new Map();
  return {getItem: key => map.get(key) ?? null, setItem: (key, value) => map.set(key, value)};
}

test('local rating and watchlist persist and clear', () => {
  const store = storage();
  assert.deepEqual(readPreferences(store), {});
  savePreference(store, -1, {rating:5, watchlisted:true});
  assert.deepEqual(readPreferences(store), {'-1':{rating:5, watchlisted:true}});
  savePreference(store, -1, {rating:null, watchlisted:false});
  assert.deepEqual(readPreferences(store), {});
});

test('invalid input and malformed data are handled', () => {
  const store = storage();
  assert.throws(() => savePreference(store, -1, {rating:6, watchlisted:true}));
  assert.throws(() => savePreference(store, 1, {rating:5, watchlisted:true}));
  store.setItem(STORAGE_KEY, '{bad');
  assert.throws(() => readPreferences(store));
});

test('ranking responds to preferences and excludes known films', () => {
  const cold = rankPreview(data, {});
  const liked = rankPreview(data, {'-1':{rating:5, watchlisted:false}});
  const disliked = rankPreview(data, {'-1':{rating:1, watchlisted:false}});
  assert.equal(cold.personalized, false);
  assert.equal(liked.personalized, true);
  assert.equal(liked.items.length, 5);
  assert.ok(!liked.items.some(item => item.movie.id === -1));
  const match = liked.items.find(item => item.movie.id === -4);
  assert.ok(match.affinity > 0);
  assert.ok(match.score > disliked.items.find(item => item.movie.id === -4).score);
  assert.deepEqual(match.because, ['The Last Signal']);
  assert.equal(match.evidence[0].direction, 'positive');
  assert.equal(match.evidence[0].pair.sources[0].movie_id, -1);
  assert.equal(disliked.items.find(item => item.movie.id === -4).evidence[0].direction, 'negative');
  assert.throws(() => rankPreview(data, {}, 0));
});

test('half ratings and watched-only entries survive reload and independent clearing',()=>{
  const store=storage();
  savePreference(store,-1,{rating:3.5,watchlisted:false,seen:true});
  savePreference(store,-2,{rating:null,watchlisted:false,seen:true});
  assert.equal(readPreferences(store)[-1].rating,3.5);
  assert.equal(readPreferences(store)[-2].seen,true);
  savePreference(store,-1,{rating:null,watchlisted:false,seen:true});
  assert.equal(readPreferences(store)[-1].seen,true);
  assert.ok(!rankPreview(data,readPreferences(store)).items.some(row=>row.movie.id===-2));
  savePreference(store,-1,{rating:null,watchlisted:false,seen:false});
  assert.equal(readPreferences(store)[-1],undefined);
  for(const rating of [3.2,5.5,0,true])assert.throws(()=>savePreference(store,-1,{rating,watchlisted:false,seen:false}));
});
