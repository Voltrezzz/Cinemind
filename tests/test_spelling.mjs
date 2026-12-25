import test from 'node:test';
import assert from 'node:assert/strict';
import {CatalogSpeller,editDistance,spellerFor} from '../web/spelling.mjs';
const films=[{title:'The Last Signal',genres:['Science Fiction'],overview:'A radio engineer hears a transmission.'},{title:'Dune',genres:['Adventure'],overview:'A planet.'},{title:'Duke',genres:['Drama'],overview:'A story.'}];
test('edit distance supports transposition, insertion, deletion, substitution and cutoff',()=>{
  assert.equal(editDistance('singal','signal'),1);assert.equal(editDistance('dne','dune'),1);
  assert.equal(editDistance('dunee','dune'),1);assert.equal(editDistance('dane','dune'),1);assert.equal(editDistance('abc','abcdefgh',2),3);
});
test('conservative suggestions preserve valid and ambiguous words without rewriting',()=>{
  const s=new CatalogSpeller(films);
  assert.equal(s.suggest('The Last Singal'),'The Last Signal');
  assert.equal(s.suggest('more like Duen after 2010'),'more like Dune after 2010');
  assert.equal(s.suggest('Dune'),null);assert.equal(s.suggest('radio engineer'),null);
  assert.equal(s.suggest('Dule'),null);assert.equal(s.suggest('why first'),null);assert.equal(spellerFor(films),spellerFor(films));
});
