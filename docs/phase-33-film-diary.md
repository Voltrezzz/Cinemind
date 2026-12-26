# Phase 33 — Film diary and review context

## Guest-first rating workflow

Guests choose a half-star rating before authentication. Drafts live in a separate `sessionStorage` key (up to 100 films, browser tab scoped), not the catalog, authenticated preferences, or community histogram. Sign-in explicitly explains the transfer. `cinemind_claim_guest_ratings` validates all entries and performs ordered PostgreSQL upserts in a transaction. It updates only unrated rows, preserving prior account ratings and watched/watchlist flags. Drafts survive failed transfer and can be retried from the profile. The optional standalone API uses a best-effort merge; the production Pages/Supabase path has the atomic RPC.

## Profile and friendship

The profile aggregates the current account's catalog-backed library by rated, watched and saved films, computes the arithmetic average and a ten-bin half-star histogram, and sorts by activity, score or title. `rated_at` is independent of `updated_at`; changing watch status does not change the rating date. The migration backfills older ratings with their last known preference modification time, not an invented original rating timestamp. The diary displays current saved ratings and latest rating dates, not a complete historical log of every changed score.

`cinemind_friend_ratings(movie_id)` joins accepted friendships and preferences using the authenticated caller. It returns only friends' public handles and scores on that film, including ratings outside the recent social feed. The section is absent when there are no accessible friend ratings. The migration preserves private schema grants and denies anonymous access to both new RPCs.

## TMDB reviews and UI

Catalog enrichment requests `credits,keywords,reviews` in a single authenticated TMDB detail request; old cached details without reviews become due for bounded refresh. Only three public review previews with author display name, rating, date, ID and at most 240 characters are included. Arbitrary URLs, account data and full reviews are not exported. React escapes text, and the detail page links back to TMDB. Older cached details and movies without reviews display an honest empty/unavailable state. The existing TMDB attribution stays intact. Discover filters and authentication are redesigned, while the redundant real catalog banner and static catalog selector are hidden.

## Deployment

Apply `supabase/migrations/202612270001_film_diary.sql` after the accounts migration before the new Pages release. PostgreSQL CI exercises anonymous denial, authenticated import, conflict preservation, friendship eligibility and revocation; browser CI exercises guest draft transfer, profile tabs, friend ratings and review UI. The migration has been applied and the restricted grants were verified on the live project. [Release 51977776736](https://github.com/Voltrezzz/Cinemind/actions/runs/51977776736) passed all jobs and deployed successfully; the live site showed working guest star selection and three real Interstellar review previews. Custom Brevo SMTP is enabled using a verified sender without a custom domain. Real signup delivery and live two-account behavior await the owner's verification. Never commit SMTP credentials.
