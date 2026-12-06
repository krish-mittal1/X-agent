# Phase 4 — Live Content Validation

## Scope

Validated from commit `2befcb6`, deployed to the VPS. Restricted outbound publishing,
automated likes, unsolicited mass replies, and rights-uncleared media reuse remain disabled.

## Evidence from production

- Scheduler job history shows recurring `rss_ingestion`, `github_discovery`, `drafting`,
  `ranking`, `analytics`, `growth_plan`, `publishing`, and `outbound_engagement` slots.
- Recent drafts include ready, blocked, and published records. Unsupported claims and
  `NO_POST_WORTHY_ANGLE` are still blocked by the verifier.
- The last-100-post audit found 64 originals, 36 replies, and 0 quote-post records.
- Recent browser analytics observations were approximately 2–7 impressions with no
  visible likes, replies, or reposts. This is poor distribution, not proof of a restriction.
- No auth-shaped publish failures were recorded. Browser-visible metrics are incomplete,
  so eligibility or shadow-ban status cannot be established from this system.

## Changes delivered

1. Added `tzdata` to runtime requirements for reliable Windows/CI `zoneinfo` behavior.
2. Added queue-health monitoring for queued, stale-running, and failed publishing tasks.
3. Expanded default trend queries to Indian and international technology, business, sports,
   entertainment, internet-culture, and GitHub/open-source topics. Leads still require
   source verification.
4. Added review-only opportunity scoring using freshness, relevance, conversation quality,
   audience overlap, commentary opportunity, observed engagement, and account-relative reach.
   Missing metrics are not converted to zero-valued fabricated observations.
5. Added local original visual-card generation from operator-supplied text. Generated asset
   provenance is recorded as `generated_locally_from_operator_supplied_text` and no remote
   media is embedded.
6. Added editorial anti-repetition rules for hooks and catchphrases.

## Tests

- Full local suite: 337 passed, 92 skipped.
- Unit and policy suites: 329 passed.
- New opportunity/media tests: 14 passed.
- Ruff: passed.
- Mypy: passed.
- The 92 skips are integration tests requiring an isolated PostgreSQL/pgvector endpoint;
  they were not run against production.

## Provider and pilot limitations

No Gemini request was made in this validation cycle, so 30 provider-generated drafts cannot
be honestly claimed. The production pipeline generated ordinary scheduled drafts, but a
large real-provider sample requires explicit operator authorization and a configured
zero-cost budget.

The active account persona remains the operator-managed `india-pulse-newsdesk` version 19;
the default persona improvements do not silently overwrite that custom row.

## Experiment readiness

The dashboard/review queue, source links, media previews, duplicate checks, manual feedback,
and analytics summaries are available for a seven-day human-reviewed experiment. Publishing
must remain manual until the operator reviews source quality, originality, rights, and metrics.
