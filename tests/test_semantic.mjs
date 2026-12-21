import test from "node:test";
import assert from "node:assert/strict";
import {createBrowserSearch, rankVectors, cosine} from "../web/semantic.mjs";

const movies = [
  {id: 1, title: "Future transmission", genres: ["Science Fiction"], overview: "A strange signal"},
  {id: 2, title: "Relationship", genres: ["Drama"], overview: "Two strangers"}
];

test("cosine and rank normalized vectors", () => {
  assert.equal(cosine([4, 0], [2, 0]), 1);
  assert.equal(cosine([0, 1], [2, 0]), 0);
  assert.deepEqual(rankVectors(movies, [[4, 0], [0, 1]], [2, 0]).map(r => r.movie.id), [1, 2]);
  assert.throws(() => cosine([0, 0], [1, 2]));
});

test("browser adapter caches model and catalog embeddings", async () => {
  let loads = 0, calls = [];
  const search = createBrowserSearch(async () => {
    loads++;
    return async texts => {
      calls.push(texts.length);
      return {tolist: () => texts.map(text => /transmission|time travel/i.test(text) ? [1, 0] : [0, 1])};
    };
  });
  assert.equal((await search(movies, "time travel", 1))[0].movie.id, 1);
  await search(movies, "drama", 1);
  assert.deepEqual(calls, [2, 1, 1]);
  assert.equal(loads, 1);
  await search(movies.map(m => ({...m, overview: "Changed"})), "drama", 1);
  assert.deepEqual(calls, [2, 1, 1, 2, 1]);
});

test("failed loader may be retried", async () => {
  let loads = 0;
  const search = createBrowserSearch(async () => {
    if (++loads === 1) throw new Error("unavailable");
    return async texts => ({tolist: () => texts.map(() => [1, 0])});
  });
  await assert.rejects(search(movies, "query", 1));
  assert.equal((await search(movies, "query", 1)).length, 1);
});
