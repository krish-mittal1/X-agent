# Phase 5 — Real Content Generation Report

## Provider execution

The configured Gemini provider was exercised on the production app container with
publishing disabled. The bounded probe returned successfully:

- Model: `gemini-3.5-flash-lite`
- Probe latency: approximately 722 ms
- Probe usage: 29 prompt tokens, 39 completion tokens
- Estimated cost: `$0.00`
- Observed limiter: 15 requests/minute, 250,000 tokens/minute, 500 requests/day

The key was never printed. No X request was made.

## Thirty-draft run

Thirty real source-backed drafts were generated through `ContentWriter` using the
configured Gemini provider and stored in the production review queue as IDs 1029–1058.

- Ready: 13
- Blocked: 17
- Published: 0 during this run
- Estimated model cost recorded: `$0.00`

The verifier blocked unsupported factual sentences and `NO_POST_WORTHY_ANGLE` cases.
This is expected safety behavior. Several accepted drafts were still too close to
straight-news copy, so they require human review before use.

## Persona update

The active account `india-pulse-newsdesk` moved from version 19 to version 20 through
the supported recommendation/version-history mechanism. Version 19 was preserved in
`persona_version_history` as the rollback point. The new guidance adds multilingual
English/Hindi/Hinglish support, varied openings, topic breadth, meaningful replies and
quote suggestions, and bans repeated catchphrases.

## Research configuration

Default trend queries now cover Indian and international technology, AI, business,
sports, entertainment, internet culture, memes, and GitHub releases. Production
discovery still has a limited active RSS set and empty GitHub source configuration;
these remain a source-diversity limitation, not a claim of broad live coverage.

## Original media

The local generator produced and visually inspected a 1200×675 PNG text card from
operator-supplied text. It records `generated_locally_from_operator_supplied_text` and
contains no third-party media. Video generation was not claimed or attempted.

## Verification

- Full local suite: 340 passed, 92 skipped.
- Ruff: passed.
- Mypy: passed.
- VPS readiness and queue monitor: healthy.
- No automated likes, mass replies, rights-uncleared media reuse, or external publishing
  were enabled.

## Remaining limitations

The 30-draft run demonstrates real provider execution and safety enforcement, not growth.
The current accepted sample is still too news-heavy and has not produced measurable new
reach. A seven-day human-reviewed experiment with reliable analytics snapshots is still
required before claiming organic growth.
