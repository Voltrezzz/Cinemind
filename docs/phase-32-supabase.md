# Phase 32 — Supabase accounts on GitHub Pages

## Architecture

The public TMDB catalog, posters, Discover, keyword/semantic retrieval and
similar-film recommendations remain available without login. Pages serves
the static React application and movie dataset. The Supabase JavaScript
client handles email/password authentication and session refresh. PostgreSQL
stores durable preferences, watched flags, friend requests and suggestions.

Authenticated users can rate in 0.5-star increments, save films, access their
library and recommendations, and connect across devices. The rating prompt
returns the user to their selected movie after sign-in. Friends must explicitly
accept incoming requests before either party can view shared rated/watched
activity or send suggestions. Watchlists are private. Community averages
and ten-bin rating histograms are visible without authentication.

Movie metadata is still the TMDB snapshot. Account records use stable TMDB
movie IDs and the browser joins them to the current catalog; a film absent
from the published snapshot is retained in the database but not displayed.
The offline fictional demo remains local, and the optional FastAPI deployment
continues using its own account backend. Browser-local preferences from previous
Pages builds are not silently uploaded, merged or attributed to a new account.

## Provisioning checklist (dedicated project)

Deployment status (2026-12-26): the dedicated Cinemind Free project in Mumbai
has been provisioned and the account migration applied successfully. The Pages
site URL and redirect are configured, email confirmation is enabled, and only
the public project URL and publishable key are checked into this repository.
Custom SMTP is configured through Brevo using its domain-free verified sender,
port 587, a dedicated active SMTP-only credential and Cinemind as the sender
name. The credential is stored encrypted by Supabase, never in the repository.
Brevo's freemail sender rewriting may affect appearance/deliverability. The
owner will test real verification delivery later; delivery and two-account
end-to-end verification are still pending. The dedicated key expires after
one year (2027-12-26) or 90 days without use, whichever comes first. Rotate it
before expiration. No paid service or domain was purchased.

1. Create a free project at [Supabase](https://supabase.com/dashboard). Do not
   enable paid resources. Use a unique strong database password and save it
   securely; it is never needed in the frontend.
2. In SQL Editor run the complete
   [accounts migration](../supabase/migrations/202612260001_accounts.sql)
   once on the new dedicated project. Then run the
   [film diary migration](../supabase/migrations/202612270001_film_diary.sql)
   and the [avatar migration](../supabase/migrations/202701010001_avatars.sql)
   in order. Verify that the functions and tables exist.
   Prefer the Supabase migration tool when available.
3. In Authentication, keep Email/password signups and email confirmation
   enabled. Set the Site URL and permitted redirect URL to
   `https://voltrezzz.github.io/Cinemind/`. Set a minimum password length of
   8 in the provider settings as well as the UI. Longer passwords are supported.
4. Configure a custom SMTP provider in Authentication before public registration.
   Supabase's built-in test SMTP is restricted to team addresses. See
   [official SMTP setup](https://supabase.com/docs/guides/auth/auth-smtp).
   Use a verified sender/domain and private SMTP credentials; do not put SMTP
   credentials in code or GitHub Pages. Confirm that signup actually delivers
   email to an account outside the project team.
5. Copy `supabase/public-config.example.json` to
   `supabase/public-config.json`. Replace the example with your project's
   HTTPS URL and **publishable** key (prefix `sb_publishable_`). The URL and
   publishable key are intended for public browser use. Never include a
   secret/service-role key, database password, JWT secret or email provider
   credentials. The Pages workflow validates and copies only these public fields.
6. Commit the config, wait for the Pages deployment, then register two real
   separate test accounts with verified emails. Check sign-out/reload,
   half-star rating updates, public mean, watched history, request/accept,
   friend suggestion, removal, and privacy from a third account.

## Authorization and correctness

All account tables live in a private schema with RLS enabled and no grants
to public browser roles. Narrow `SECURITY DEFINER` functions have an empty
search path and explicit schema qualification. Their grants are revoked from
PUBLIC and granted only to authenticated users, except the aggregate rating
function which is also granted to anonymous users.

The database resolves the acting account from `auth.uid()`, never from a
provided ID or username. Profile handles are unique and case-normalized.
Preferences have a composite primary key (user, film), half-star constraints,
and indexes for aggregates and activity. The ordered UUID pair is the
friendship key; a pending request is accepted only by the recipient. Removing
a friendship revokes access and deletes its suggestions. Suggestions require
an accepted friendship and a row lock against concurrent removal.

## Verification scope

The CI PostgreSQL test runs the same migration with stand-in Supabase JWT roles
and exercises permission denial, privacy, half-star validation, aggregates,
acceptance and removal. Chromium uses the real SDK and React against isolated
mock provider endpoints to exercise the UI; these tests do not provision or
verify an actual hosted Supabase project. A public deployment with no provider
configuration deliberately permits read-only catalog access; it cannot create
accounts until a real project is connected.

The live database checks returned four private tables, all with RLS enabled;
neither anonymous nor authenticated browser roles have direct private-schema
access. Anonymous users may execute the community aggregate, but not the
preference-writing RPC; authenticated users may execute that RPC. The initial
community count for TMDB film 157336 is zero. This verifies live schema and
grants, not email delivery or an authenticated friend workflow.

## Profile pictures

Members choose one of 12 built-in movie icons or crop a JPG, PNG or WebP
photo of up to 5 MB. The browser draws a 256 × 256 thumbnail and discards the
original. The database caps the encoded thumbnail at 64 KiB. Row-level
security restricts reads and writes to the signed-in owner. A blank value
restores the initial avatar and overrides any icon selected at registration.

Only an icon ID can go into signup metadata. When a photo is chosen before
email confirmation, the browser stages one pending thumbnail for up to 24
hours. On sign-in from the same browser, the app checks the ID, expiry and
existing avatar before inserting. Members who confirm on another device can
use **Profile → Edit avatar** there. Standalone demo and local API builds
keep pictures in browser storage, scoped by username.
