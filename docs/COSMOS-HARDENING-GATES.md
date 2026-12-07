# Cosmos hardening gates

This runbook records the production gates that sit after the source binding and
catalog freshness checks. The current release is suitable for the bounded
public catalog and graph surface; these gates keep that claim honest as the
estate grows.

## Provenance and rollback

Every promotion must retain the anatomy source commit, the Hugging Face Space
revision, and the publication receipt. The post-promotion probe must verify
SOURCE_BOUND, RUNNING, revision_relation=MATCH for the Cosmos self node,
and six fresh public streams. A mismatch fails promotion and raises an
incident. The rollback drill must restore a known-good receipt and return the
same checks to green within the agreed recovery target (proposed target:
15 minutes).

The Cloudflare account currently has no Cosmos route or hostname. Do not
create a route as part of this gate until a canonical hostname and an explicit
origin policy are selected. When that decision exists, wire the same receipt
fields into the Worker telemetry schema and alert on binding mismatch,
PARTIAL, STALE, or UNAVAILABLE catalog states.

## Upstream fault behavior

The catalog must keep the last good observation per stream when an upstream
timeout, 429, 5xx, or malformed payload occurs. A failed stream is marked
STALE once it has a prior observation and UNAVAILABLE on a cold start.
The aggregate must never claim FRESH while any stream is failed or truncated.
The fault-injection tests in spaces/cosmos/tests/ exercise these invariants.

## Determinism and UI gates

The CI test job sets PYTHONHASHSEED=0 and SOURCE_DATE_EPOCH=0 and runs a
golden hash over the canonical catalog snapshot. Keep this hash stable when
changing the schema; update it only with a reviewed schema change.

Before calling the graph ready for a larger audience, run the browser matrix
at the maximum supported node count and at twice the expected catalog request
rate. The acceptance targets are p95 catalog latency below 500 ms, p99 below
2 seconds, no retry amplification after 429 responses, bounded node/edge
counts, keyboard and screen-reader access to every catalog record, and a
usable catalog when WebGL is disabled. These are operational acceptance
criteria, not claims about an SLA that has not been measured.
