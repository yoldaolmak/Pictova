# Maintenance priorities

1. Validate exact heading-to-photo matching with labeled travel photographs,
   including look-alike landmarks and negative cases.
2. Retain a controlled editorial-site draft verification separately from the
   passing installed WordPress sandbox and synthetic CI.
3. Review provider download redirects, license consumption and source rights.
4. Reduce compatibility code only where tests establish equivalent native
   behavior. Preserve existing CLI and site configuration contracts.

## Scoped capability roadmaps

Existing four maintenance priorities remain the only order. Local/sandbox acceptance is not a live editorial publication or proof of match quality.

These are addressable refinements of existing work, not an additional backlog.
All gates below are prospective. Read the current [contributor contract](../AGENTS.md)
and the relevant section. Use existing positive and negative regression checks,
independent review, exact revision and postmerge verification. No external
effect, credentials, new service, release, or license grant follows.

### Heading-to-Photo Matching

- Scope and evidence: Use exact section intent and legitimate photo evidence.
- Bounded acceptance: Independent labeled travel cases, look-alike landmarks and negatives; preregister precision/recall criteria, preserve no-image.
- Subsequent use: verify actual independently reviewed outcome on the authorized
  scope. Retain failures, unknowns, and meaningful comparators. Do not infer
  commercial adoption or live release from tests.

### Provider and Rights Evidence

- Scope and evidence: Bind source, redirects, license and asset identity.
- Bounded acceptance: Independent unauthorized/ambiguous rights and unsafe redirect cases; no clearance from download success.
- Subsequent use: verify actual independently reviewed outcome on the authorized
  scope. Retain failures, unknowns, and meaningful comparators. Do not infer
  commercial adoption or live release from tests.

### Editorial Placement and Draft Review

- Scope and evidence: Preserve native CLI, site configuration and actual editor authorization.
- Bounded acceptance: Independent controlled draft readback, wrong target/replay and rollback, sandbox vs real site distinct.
- Subsequent use: verify actual independently reviewed outcome on the authorized
  scope. Retain failures, unknowns, and meaningful comparators. Do not infer
  commercial adoption or live release from tests.

### Native Compatibility and Recovery

- Scope and evidence: Remove compatibility code only on equivalent behavior.
- Bounded acceptance: Independent exact interface and regression evidence, reversible migration, no discarded working capability.
- Subsequent use: verify actual independently reviewed outcome on the authorized
  scope. Retain failures, unknowns, and meaningful comparators. Do not infer
  commercial adoption or live release from tests.

See [Architecture](architecture/overview.md), [Operations](ops/runbook.md) and
[Security](../SECURITY.md).
