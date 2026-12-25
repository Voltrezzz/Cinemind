# Architecture decision records

These decisions describe the shipping system, not hypothetical production infrastructure. ADRs are append-only; supersede an accepted record with a new one when evidence or requirements change.

```mermaid
flowchart LR
  TMDB[TMDB discovery and details] --> ING[Checkpointed importer]
  ING --> DB[(Public SQLite checkpoint)]
  DB --> EXP[Catalog exporter]
  ML[Pinned MovieLens CSVs] --> FIT[Offline aggregate item models]
  EXP --> ART[Catalog and release manifest]
  FIT --> ART
  ART --> VERIFY[Tests, privacy guard, benchmarks]
  VERIFY --> PAGES[GitHub Pages]
  PAGES --> BROWSER[Browser search, ranking and local preferences]
  APP[Optional FastAPI service] --> PRIVATE[(SQLite or PostgreSQL accounts)]
  APP --> CACHE[Revision-aware model and response caches]
```

## ADR-001: Static public deployment and separate optional backend

**Status:** Accepted. **Context:** The user chose GitHub Pages for the public site, but Pages cannot execute the Python API or host account state.

**Decision:** Generate a real TMDB snapshot in a trusted release job, ship aggregate item models and browser ranking adapters, keep personal state in browser storage on Pages. Maintain FastAPI and SQLite/PostgreSQL locally as a separate runtime. **Alternatives:** expose provider token in the browser; deploy a managed backend. The former risks abuse and cannot provide reliable account security; the latter requires an approved host and operational cost.

**Consequences:** No public live account API, full catalog query or cross-device sync; published catalog freshness is governed by scheduled CI. No secrets or raw user-level MovieLens records ship. Revisit when persistent hosting is approved. Evidence: [Phase 19](phase-19.md), [Pages guide](tmdb-pages.md).

## ADR-002: Transactional checkpoints, revision-aware local caches

**Status:** Accepted. **Context:** Discovery pages overlap and change; interrupted scans and repeated writes should not invalidate every cached model.

**Decision:** Persist per-feed generations and atomic page cursor/member/delta writes. Use committed revisions to invalidate an in-process model cache and bounded response LRU. **Alternatives:** rebuild everything every request; use distributed Redis and change-data-capture. The former is wasteful; the latter adds unneeded infrastructure and discovery is not a provider change log.

**Consequences:** Scans still re-fetch discovery pages. Every cache lookup checks the revision; cross-release Actions cache is best-effort. Cache scope is per process, not globally coherent. Revisit on multi-worker load or a managed host. Evidence: [Phase 19](phase-19.md), [Phase 21](phase-21.md), [Phase 25](phase-25.md).

## ADR-003: Exact sparse similarity over experimental approximate retrieval

**Status:** Accepted. **Context:** Sparse TF-IDF/cosine is interpretable and inexpensive for hundreds of films; LSH can reduce candidates but may miss neighbors.

**Decision:** Keep exact ranking and treat LSH as an offline benchmark. Use historical aggregate collaborative/matrix models and pre-test-fitted rankers as explicit additional signals; never claim synthetic search diagnostics prove human relevance. **Alternatives:** ANN as default; popularity only; opaque generative recommendation. The measured multiprobe exact-neighbor recall was 34.3%, which is not acceptable as a drop-in replacement.

**Consequences:** Exact scan scales linearly in catalog size; ranking quality stays stable. Revisit when catalog size or latency measurement warrants a recall-constrained ANN experiment. Evidence: [Phase 23](phase-23.md), [Phase 13](phase-13.md).

## ADR-004: Forward-only migrations and reproducible release gates

**Status:** Accepted. **Context:** Historic databases and public checkpoint caches must survive schema upgrades without exposing accounts; release outputs should be attributable to inputs and code.

**Decision:** Maintain namespace/version/checksum ledger with transactional DDL, SQLite immediate and PostgreSQL advisory locks, no implicit destructive downgrade. Verify catalog bytes, model sections, pinned data hashes and release allowlists before publishing. **Alternatives:** untracked startup DDL; Alembic with ORM rewrite; signed supply-chain attestation. Untracked DDL lacks history, ORM migration would be disproportionate to the current SQL layer, and signature infrastructure is not configured.

**Consequences:** Migration failure blocks startup, incompatible checksums require explicit forward repair, and a trusted manifest is required for meaningful integrity verification. Manifest is unsigned and does not ensure bitwise reproducible training across environments. Evidence: [Phase 26](phase-26.md), [Phase 28](phase-28.md), [Phase 29](phase-29.md).
