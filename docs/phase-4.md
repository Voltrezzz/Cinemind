# Phase 4 — Personalization and hybrid ranking

## Interaction loop

1. Open a movie and rate it 1–5 or toggle the watchlist.
2. My library shows saved and/or rated items and their current state.
3. For you ranks the remaining movies. Changing preferences changes the next ranking; a rating can be cleared, and a movie can be removed from the watchlist.

For the local FastAPI app, a user registers with a username and password. Preferences are stored in the database under that account. For GitHub Pages, the same UI uses local storage and no credentials. It does not send preference records to a server or synchronize them to other browsers.

## Ranking

Let `s(i,j)` be the existing TF-IDF cosine similarity of two movies in the same catalog. For each rated film, `w = (rating - 3) / 2`, so 1 star penalizes similar films, 3 is neutral, and 5 favors similar films. A saved but unrated film has `w = 0.35`. An explicit rating overrides an implicit watchlist signal.

```text
affinity(j) = sum(w_i * s(i,j)) / max(1, sum(abs(w_i)))
prior(j)    = 0.5 * log(1 + votes_j) / log(1 + max_votes)
            + 0.5 * catalog_rating_j / 10
score(j)    = 0.8 * affinity(j) + 0.2 * prior(j)
```

When all vote counts are zero, the popularity component is zero. A profile with no nonzero in-catalog signals uses the prior alone. Saved and rated films are omitted; rank ties use vote count and movie ID. The top positive similarity contributions produce factual “Because of …” labels. Scores are ranking signals, not calibrated probabilities. Ratings are from the user, separate from the TMDB catalog rating.

The preview exports the similarity matrix calculated by Python and reranks using the same formula in JavaScript. Cross-runtime tests compare complete ranked results for cold-start, positive, negative, saved and neutral preferences. This is not collaborative filtering, and no user embeddings are trained. The hand-selected weights and six fixtures are insufficient evidence of real-world quality.

## Persistence and API

The relational tables `profiles`, `sessions`, and `preferences` are created by catalog initialization. The two-part preference key is account ID and movie ID. Password hashes use scrypt with random salts. Opaque, randomly generated sessions are stored as token hashes, expire after seven days, and are revoked on logout. The session cookie is HTTP-only, SameSite Strict, and Secure for HTTPS requests. Private HTTP mutations require the `X-Cinemind-Action: 1` header; private responses are no-store. No account ID is accepted from the client for accessing private preferences.

Register/login with `{"username":"viewer","password":"a-long-unique-password"}`. Set a movie preference with `PUT /api/me/preferences/{movie_id}` and `{"rating":5,"watchlisted":true}`. `null` and `false` together remove the preference. See the main README for the remaining routes.

## Validation and constraints

Unit tests exercise SQLite persistence, valid/invalid passwords, account isolation, stored-token hashing, revocation and expiry, rating validation, signal direction, and browser/Python parity. The authored FastAPI HTTP integration test still needs installed dependencies to run. PostgreSQL and real movie ingestion remain unverified. Do not expose the development server publicly until rate limiting, HTTPS/reverse-proxy handling, recovery, account lifecycle, monitoring, and a security review are in place. The Pages demo is public but has no backend login.
