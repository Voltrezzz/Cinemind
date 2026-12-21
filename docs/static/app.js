import { previewRequest } from "./preview.mjs?v=0e15c87aaafd";
import { createBrowserSearch } from "./semantic.mjs?v=0e15c87aaafd";
import { rankPreview, readPreferences, savePreference } from "./personalization.mjs?v=0e15c87aaafd";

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
const accountForm = document.querySelector("#account-form");
const profileActions = document.querySelector("#profile-actions");
const profileStatus = document.querySelector("#profile-status");
let profile = null;
let preferences = {};
let view = "browse";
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
      previewData = fetch(new URL("./catalog.json?v=0e15c87aaafd", import.meta.url))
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

async function privateRequest(path, method = "GET", body) {
  const response = await fetch(path, {method, credentials:"same-origin", cache:"no-store",
    headers:{"X-Cinemind-Action":"1", ...(body ? {"Content-Type":"application/json"} : {})},
    ...(body ? {body:JSON.stringify(body)} : {})});
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : `Request failed (${response.status})`);
  }
  return response.json();
}

function renderProfile() {
  document.querySelector("#profile-mode").textContent = isDemo ? "Local preview profile" : (profile?.username || "Guest");
  document.querySelector("#profile-info").textContent = isDemo
    ? "Rate or save a movie to tailor your picks. Your preferences stay in this browser; no account is created."
    : profile ? "Rate or save movies to tailor your recommendations." : "Sign in or create an account to save movies and personalize your recommendations. New passwords must be at least 12 characters.";
  accountForm.hidden = isDemo || Boolean(profile);
  profileActions.hidden = !profile;
  document.querySelector("#sign-out").hidden = isDemo || !profile;
}

async function refreshPreferences() {
  if (isDemo) {
    preferences = readPreferences(localStorage);
    const data = await getPreviewData();
    return data.movies.filter(movie => preferences[movie.id]).map(movie => ({movie, ...preferences[movie.id]}));
  }
  const data = await privateRequest("/api/me/preferences");
  preferences = Object.fromEntries(data.items.map(({movie, rating, watchlisted}) => [movie.id, {rating, watchlisted}]));
  return data.items;
}

async function initializeProfile() {
  try {
    if (isDemo) profile = {username:"Local preview"};
    else profile = await privateRequest("/api/me");
    await refreshPreferences();
  } catch (error) {
    profile = null;
    preferences = {};
    if (isDemo) profileStatus.textContent = "Local profile unavailable. Check browser storage settings.";
  }
  renderProfile();
}

accountForm.addEventListener("submit", async event => {
  event.preventDefault();
  const mode = event.submitter?.value === "register" ? "register" : "login";
  const buttons = accountForm.querySelectorAll("button");
  buttons.forEach(button => button.disabled = true);
  profileStatus.textContent = "Working...";
  try {
    profile = await privateRequest("/api/auth/" + mode, "POST", Object.fromEntries(new FormData(accountForm)));
    accountForm.reset();
    await refreshPreferences();
    profileStatus.textContent = "Signed in.";
    renderProfile();
  } catch (error) { profileStatus.textContent = error.message; }
  finally { buttons.forEach(button => button.disabled = false); }
});

document.querySelector("#sign-out").addEventListener("click", async () => {
  try {
    await privateRequest("/api/auth/logout", "POST");
    profile = null;
    preferences = {};
    renderProfile();
    profileStatus.textContent = "Signed out.";
    loadMovies();
  } catch (error) { profileStatus.textContent = error.message; }
});

function preferenceControls(movie) {
  const section = element("section", null, "preference-section");
  section.append(element("h3", "Your preferences"));
  if (!profile) {
    section.append(element("p", isDemo ? "Local profile unavailable." : "Sign in to rate or save this movie."));
    return section;
  }
  let pref = preferences[movie.id] || {rating:null, watchlisted:false};
  const actions = element("div", null, "preference-actions");
  const ratingBox = element("div", null, "rating-box");
  const ratingLabel = element("span", "Your rating", "rating-label");
  const stars = element("div", null, "rating-stars");
  stars.setAttribute("role", "group"); stars.setAttribute("aria-label", "Rate this movie out of five stars");
  const captions = ["Not rated", "Disliked", "Below average", "Neutral", "Liked", "Loved it"];
  const buttons = Array.from({length:5}, (_, index) => {
    const value = index + 1;
    const button = element("button", "\u2605", "star-button");
    button.type = "button";
    button.setAttribute("aria-label", `${value} ${value === 1 ? "star" : "stars"}: ${captions[value]}`);
    button.addEventListener("click", () => persist({...pref, rating:value}));
    stars.append(button);
    return button;
  });
  const ratingCaption = element("span", "Not rated", "rating-caption");
  const clear = element("button", "Clear rating", "clear-rating"); clear.type = "button";
  clear.addEventListener("click", () => persist({...pref, rating:null}));
  ratingBox.append(ratingLabel, stars, ratingCaption, clear);
  const save = element("button"); save.type = "button";
  const message = element("p", ""); message.setAttribute("role", "status");
  function update() {
    buttons.forEach((button, index) => {
      button.classList.toggle("filled", index < (pref.rating ?? 0));
      button.setAttribute("aria-pressed", String(index + 1 === pref.rating));
    });
    ratingCaption.textContent = pref.rating ? `${pref.rating}/5 - ${captions[pref.rating]}` : captions[0];
    clear.hidden = pref.rating === null;
    save.textContent = pref.watchlisted ? "Remove from watchlist" : "Add to watchlist";
    save.setAttribute("aria-pressed", String(pref.watchlisted));
  }
  async function persist(next) {
    [...buttons, clear, save].forEach(button => button.disabled = true);
    try {
      if (isDemo) preferences = savePreference(localStorage, movie.id, next);
      else {
        await privateRequest("/api/me/preferences/" + movie.id, "PUT", next);
        if (next.rating === null && !next.watchlisted) delete preferences[movie.id];
        else preferences[movie.id] = next;
      }
      pref = next;
      message.textContent = "Saved. Your recommendations have been updated.";
      if (view === "personal" || view === "library") loadProfileView(view);
    } catch (error) { message.textContent = "Could not save: " + error.message; }
    finally { update(); [...buttons, clear, save].forEach(button => button.disabled = false); }
  }
  save.addEventListener("click", () => persist({...pref, watchlisted:!pref.watchlisted}));
  update(); actions.append(ratingBox, save); section.append(actions, message);
  return section;
}

function similarityLabel(value) {
  return `${Math.round(value * 100)}% similarity`;
}

function audienceRating(movie) {
  const block = element("div", null, "audience-rating");
  if (!movie.vote_count) { block.append(element("span", "Not yet rated")); return block; }
  const stars = element("span", "\u2605\u2605\u2605\u2605\u2605", "audience-stars");
  stars.setAttribute("aria-hidden", "true");
  const fill = element("span", "\u2605\u2605\u2605\u2605\u2605", "audience-stars-fill");
  fill.style.width = `${Math.max(0, Math.min(100, movie.rating * 10))}%`;
  stars.append(fill);
  block.append(stars, element("strong", movie.rating.toFixed(1) + "/10"),
    element("span", `${movie.vote_count.toLocaleString()} ${movie.source === "demo" ? "demo" : "TMDB"} votes`, "rating-caption"));
  return block;
}

function evidencePanel(item) {
  const panel = element("details", null, "evidence-panel");
  panel.append(element("summary", "Why this recommendation?"));
  const evidence = item.explanation;
  if (!evidence) return panel;
  const total = evidence.genre_contribution + evidence.plot_contribution;
  if (total > 0) {
    const genreShare = Math.round(100 * evidence.genre_contribution / total);
    panel.append(element("p", `Share of this similarity score: ${genreShare}% genre features, ${100 - genreShare}% plot words.`, "evidence-breakdown"));
  }
  if (evidence.shared_genres.length) panel.append(element("p", "Shared genres: " + evidence.shared_genres.join(", ")));
  if (evidence.shared_terms.length) panel.append(element("p", "Shared plot words: " + evidence.shared_terms.join(", ")));
  for (const source of evidence.sources) {
    if (!source.overview_excerpt) continue;
    const quote = element("blockquote", null, "evidence-quote");
    quote.append(element("cite", `${source.title} - ${source.source === "demo" ? "Demo catalog" : "TMDB"} synopsis excerpt`),
      element("p", source.overview_excerpt));
    panel.append(quote);
  }
  return panel;
}

function profileReason(item, personalized) {
  if (!personalized) return "Suggested using catalog rating and popularity.";
  if (!item.evidence?.length) return "No overlapping preference signals; ranked using catalog rating and popularity.";
  return item.evidence.map(({pair, direction, rating}) => {
    const name = pair.sources[0].title;
    const overlap = [...pair.shared_genres, ...pair.shared_terms].slice(0, 3).join(", ");
    return `${direction === "positive" ? "Boosted" : "Lowered"} by ${name} (${rating == null ? "watchlist" : rating + "/5"}): ${overlap}`;
  }).join(". ");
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

function card(movie, similarity, reason) {
  const button = element("button", null, "card");
  button.type = "button";
  button.setAttribute("aria-label", "View " + movie.title);
  const body = element("div", null, "card-body");
  body.append(element("div", movie.title, "card-title"), meta(movie),
    element("div", movie.genres.join(" · "), "tags"));
  if (typeof similarity === "number") body.append(
    element("div", similarityLabel(similarity), "semantic-score"));
  if (reason) body.append(element("div", reason, "reason"));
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
    const hero = element("div", null, "detail-hero");
    const info = element("div", null, "detail-info");
    info.append(element("h2", movie.title), element("div", [movie.release_year, ...movie.genres].filter(Boolean).join(" \u00b7 "), "detail-meta"),
      audienceRating(movie), element("p", movie.overview || "No overview available."));
    hero.append(poster(movie), info);
    content.replaceChildren(hero);
    content.append(preferenceControls(movie));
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
  section.append(element("p", "Similarity measures catalog feature overlap, not the chance you will like a film.", "rating-caption"));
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
        element("span", similarityLabel(item.similarity), "similar-score"),
        element("small", reasons.join(" | ")));
      row.addEventListener("click", () => showMovie(item.movie.id));
      const result = element("article", null, "similar-item");
      result.append(row, evidencePanel(item));
      list.append(result);
    }
  } catch (err) {
    if (err.name !== "AbortError") list.textContent = "Similar movies could not be loaded.";
  }
}

async function loadMovies(page = 1) {
  view = "browse";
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
    grid.replaceChildren(...data.items.map(movie => card(movie)));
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
  view = "semantic";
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

async function loadProfileView(mode) {
  if (!profile) return;
  view = mode;
  catalogRequest?.abort();
  const request = catalogRequest = new AbortController();
  heading.textContent = mode === "library" ? "My library" : "Recommended for you";
  count.textContent = ""; status.textContent = "Loading...";
  grid.replaceChildren(); pagination.hidden = true; grid.setAttribute("aria-busy", "true");
  try {
    const library = await refreshPreferences();
    if (request.signal.aborted) return;
    if (mode === "library") {
      grid.replaceChildren(...library.map(item => card(item.movie, undefined,
        [item.watchlisted ? "Watchlist" : "", item.rating ? `Rated ${item.rating}/5` : ""].filter(Boolean).join(" · "))));
      count.textContent = `${library.length} saved or rated`;
      status.textContent = library.length ? "" : "Open a movie and add it to your watchlist or rate it to build your library.";
    } else {
      const data = isDemo ? rankPreview(await getPreviewData(), preferences) : await privateRequest("/api/me/recommendations");
      if (request.signal.aborted) return;
      grid.replaceChildren(...data.items.map(item => card(item.movie, undefined,
        profileReason(item, data.personalized))));
      count.textContent = `${data.items.length} picks`;
      status.textContent = !data.items.length ? "You have saved or rated every available movie." : data.personalized
        ? "Ranked using your ratings, watchlist and movie metadata. Saved or rated films are excluded."
        : "Popular, highly rated movies to get you started. Rate or save films to personalize your picks.";
    }
  } catch (error) { if (!request.signal.aborted) status.textContent = "Could not load your profile: " + error.message; }
  finally { if (!request.signal.aborted) grid.setAttribute("aria-busy", "false"); }
}

document.querySelector("#for-you").addEventListener("click", () => loadProfileView("personal"));
document.querySelector("#library").addEventListener("click", () => loadProfileView("library"));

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
initializeProfile();
