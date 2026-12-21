import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {previewRequest} from "../web/preview.mjs";

const data = JSON.parse(readFileSync(new URL("../docs/static/catalog.json", import.meta.url)));

test("demo search and combined filters", () => {
  const result = previewRequest(data, "/api/movies?q=signal&genre=Thriller&year=2024&min_rating=8");
  assert.equal(result.total, 1);
  assert.equal(result.items[0].title, "The Last Signal");
});
test("sort and paginate", () => {
  const result = previewRequest(data, "/api/movies?sort=newest&page=2&page_size=2");
  assert.equal(result.total_pages, 3);
  assert.deepEqual(result.items.map(movie => movie.release_year), [2023, 2022]);
});
test("details and recommendation results match Python export", () => {
  assert.equal(previewRequest(data, "/api/movies/-1").title, "The Last Signal");
  const r = previewRequest(data, "/api/movies/-1/recommendations?limit=1");
  assert.equal(r.items.length, 1);
  assert.deepEqual(r.items, data.recommendations["-1"].slice(0, 1));
  assert.throws(() => previewRequest(data, "/api/movies/99"));
});
test("no matches and genre list", () => {
  assert.equal(previewRequest(data, "/api/movies?q=nonexistent").total, 0);
  assert.ok(previewRequest(data, "/api/genres").items.includes("Thriller"));
});
