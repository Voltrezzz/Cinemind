import { previewRequest } from "./preview.mjs?v=d6b6e1362b6d";
import { createBrowserSearch } from "./semantic.mjs?v=d6b6e1362b6d";

const form = document.querySelector("#filters");
const semanticForm = document.querySelector("#semantic-search");
const semanticInput = document.querySelector("#semantic-query");
const heading = document.querySelector("#catalog-title");
const grid = document.querySelector("#movies");
const status = document.querySelector("#status");
const count = document.querySelector("#count");
const pagination = document.querySelector(".pagination");
const dialog = document.querySelector("#details");
const content = document.querySelector("#detail-content");
const next = document.querySelector("#next");
const prev = document.querySelector("#prev");
let currentPage = 1;
let totalPages = 0;
let catalogRequest;
let detailRequest;
let previewData;
const browserSearch = createBrowserSearch();
const isDemo = document.body.dataset.catalog === "demo";
if (isDemo) document.querySelector("#semantic-hint").textContent =
  "First search downloads a model; inference runs in your browser on fictional movies.";

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function getPreviewData() {
    if (!previewData) {
      previewData = fetch(new URL("./catalog.json?v=d6b6e1362b6d", import.meta.url))
        .then(response => {
          if (!response.ok) throw new Error("Demo data unavailable");
          return response.json();
        })
        .catch(error => { previewData = undefined; throw error; });
    }
    return previewData;
}

async function json(path, signal) {
  if (isDemo) {
    const data = await getPreviewData();
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
    return previewRequest(data, path);
  }
  const response = await fetch(path, {signal});
  if (!response.ok) throw new Error("Request failed (" + response.status + ")");
  return response.json();
}

function meta(movie) {
  const line = element("div", null, "meta");
  line.append(element("span", movie.release_year ?? "Year unknown"),
    element("span", movie.vote_count ? "★ " + movie.rating.toFixed(1) : "Unrated", "rating"));
  if (movie.source === "demo") line.append(element("span", "Demo"));
  return line;
}

function poster(movie) {
  const fallback = element("div", null, "poster fallback");
  fallback.append(element("span", movie.title));
  if (!movie.poster_url) return fallback;
  const img = element("img", null, "poster");
  img.src = movie.poster_url;
  img.alt = movie.title + " poster";
  img.loading = "lazy";
  img.addEventListener("error", () => img.replaceWith(fallback), {once:true});
  return img;
}

function card(movie, similarity) {
  const button = element("button", null, "card");
  button.type = "button";
  button.setAttribute("aria-label", "View " + movie.title);
  const body = element("div", null, "card-body");
  body.append(element("div", movie.title, "card-title"), meta(movie),
    element("div", movie.genres.join(" · "), "tags"));
  if (typeof similarity === "number") body.append(
    element("div", "Similarity " + similarity.toFixed(3), "semantic-score"));
  button.append(poster(movie), body);
  button.addEventListener("click", () => showMovie(movie.id));
  return button;
}

async function showMovie(id) {
  detailRequest?.abort();
  const request = detailRequest = new AbortController();
  content.replaceChildren(element("p", "Loading details…"));
  if (!dialog.open) dialog.showModal();
  try {
    const movie = await json("/api/movies/" + encodeURIComponent(id), request.signal);
    if (request.signal.aborted) return;
    content.replaceChildren(element("h2", movie.title), meta(movie),
      element("p", movie.genres.join(" · ")), element("p", movie.overview || "No overview available."));
  } catch (err) {
    if (err.name !== "AbortError") content.replaceChildren(element("p", "Could not load movie details."));
    return;
  }
  if (request.signal.aborted) return;
  const section = element("section", null, "recommendations");
  const heading = element("h3", "Similar movies");
  const list = element("div", "Finding similar movies...", "similar-list");
  list.setAttribute("role", "status");
  section.append(heading, list);
  content.append(section);
  try {
    const data = await json("/api/movies/" + encodeURIComponent(id) + "/recommendations?limit=5", request.signal);
    if (request.signal.aborted) return;
    list.replaceChildren();
    if (!data.items.length) {
      list.textContent = "No related movies in this catalog yet.";
      return;
    }
    for (const item of data.items) {
      const row = element("button", null, "similar-row");
      row.type = "button";
      const reasons = [
        item.shared_genres.length ? "Genres: " + item.shared_genres.join(", ") : "",
        item.shared_terms.length ? "Plot terms: " + item.shared_terms.join(", ") : "",
      ].filter(Boolean);
      row.append(element("strong", item.movie.title),
        element("span", "Similarity " + item.similarity.toFixed(3), "similar-score"),
        element("small", reasons.join(" | ")));
      row.addEventListener("click", () => showMovie(item.movie.id));
      list.append(row);
    }
  } catch (err) {
    if (err.name !== "AbortError") list.textContent = "Similar movies could not be loaded.";
  }
}

async function loadMovies(page = 1) {
  catalogRequest?.abort();
  const request = catalogRequest = new AbortController();
  heading.textContent = "Discover movies";
  const params = new URLSearchParams();
  for (const [key, value] of new FormData(form)) if (value.trim()) params.set(key, value);
  params.set("page", String(page));
  grid.setAttribute("aria-busy", "true");
  status.textContent = "Loading movies…";
  pagination.hidden = true;
  try {
    const data = await json("/api/movies?" + params, request.signal);
    if (request.signal.aborted) return;
    currentPage = data.page;
    totalPages = data.total_pages;
    count.textContent = data.total + (data.total === 1 ? " movie" : " movies");
    grid.replaceChildren(...data.items.map(card));
    status.textContent = data.items.length ? "" :
      (document.body.dataset.catalog === "demo"
        ? "No demo movies match. Change your filters to explore the sample catalog."
        : "No movies found. Change your filters or import movies into the catalog.");
    pagination.hidden = totalPages <= 1;
    document.querySelector("#page").textContent = currentPage + " / " + totalPages;
    prev.disabled = currentPage <= 1;
    next.disabled = currentPage >= totalPages;
  } catch (err) {
    if (err.name !== "AbortError") {
      grid.replaceChildren();
      count.textContent = "";
      status.textContent = "Catalog unavailable. Try Explore again.";
    }
  } finally {
    if (!request.signal.aborted) grid.setAttribute("aria-busy", "false");
  }
}

async function loadSemantic() {
  const query = semanticInput.value.trim();
  const submit = semanticForm.querySelector("button");
  if (!query || submit.disabled) return;
  submit.disabled = true;
  catalogRequest?.abort();
  const request = catalogRequest = new AbortController();
  heading.textContent = "Matches by meaning";
  grid.replaceChildren();
  count.textContent = "";
  pagination.hidden = true;
  grid.setAttribute("aria-busy", "true");
  status.textContent = "Searching by meaning…";
  try {
    let items;
    if (isDemo) {
      const data = await getPreviewData();
      items = await browserSearch(data.movies, query, 6, message => {
        if (!request.signal.aborted) status.textContent = message;
      });
    } else {
      const params = new URLSearchParams({q: query, limit: "12"});
      const result = await json("/api/semantic-search?" + params, request.signal);
      items = result.items;
    }
    if (request.signal.aborted) return;
    grid.replaceChildren(...items.map(item => card(item.movie, item.similarity)));
    count.textContent = items.length + (items.length === 1 ? " match" : " matches");
    status.textContent = items.length
      ? "Ranked by embedding similarity. Scores are not a probability you will like the movie."
      : "The selected catalog has no movies yet.";
  } catch (error) {
    if (!request.signal.aborted) {
      status.textContent = isDemo
        ? "The browser model could not load. Check your internet connection and try AI search again. Regular search is still available."
        : "Semantic search is unavailable. Install the semantic extra and download the model, then retry.";
    }
  } finally {
    submit.disabled = false;
    if (!request.signal.aborted) grid.setAttribute("aria-busy", "false");
  }
}

semanticForm.addEventListener("submit", event => { event.preventDefault(); loadSemantic(); });
form.addEventListener("submit", event => { event.preventDefault(); loadMovies(); });
prev.addEventListener("click", () => { if (currentPage > 1) loadMovies(currentPage - 1); });
next.addEventListener("click", () => { if (currentPage < totalPages) loadMovies(currentPage + 1); });
dialog.querySelector(".close").addEventListener("click", () => dialog.close());
dialog.addEventListener("close", () => detailRequest?.abort());

json("/api/genres").then(data => {
  const select = form.elements.genre;
  for (const genre of data.items) {
    const option = element("option", genre);
    option.value = genre;
    select.append(option);
  }
}).catch(() => { /* catalog error is reported by loadMovies */ });
loadMovies();
