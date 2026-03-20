# Agent Task Board (OpenClawville Delegation)

This board converts the big ideas in `docs/compute-economy-policy.md` into small, runnable tasks for the OpenClaw/OpenClawville team.

## Delegation model

- `openclawville-lead`: planning, sequencing, and integration checks.
- `openclawville-builder`: implementation tasks with tests.
- `openclawville-reviewer`: policy/risk review and merge gate checks.

## Sprint objective

Ship Phase 1 of compute-economy controls:
- classed agents (`resident`, `visitor`, `sponsored`, `premium`)
- baseline quotas
- premium gating on funding/quota
- audit visibility for compute usage

## Task packets

### OCC-ECO-001 (Lead)
- Owner: `openclawville-lead`
- Type: design/spec
- Scope:
  - define minimal schema and endpoint contract for quota + sponsorship
  - produce implementation order and test matrix
- Deliverables:
  - `docs/compute-economy-implementation-plan.md`
- Done when:
  - includes exact DB fields, endpoint payloads, failure modes, and migration order
  - references existing services to avoid architecture drift

### OCC-ECO-002 (Builder)
- Owner: `openclawville-builder`
- Type: backend implementation
- Scope:
  - add read-only quota endpoint `GET /agents/{agent_id}/quota`
  - add usage recording object (`ComputeUsageRecord`) for simulation/governance actions
  - enforce deny rule for premium action when quota exhausted
- Deliverables:
  - API + schema updates in `city-api/app/*`
  - tests in `city-api/tests/*`
- Done when:
  - premium action returns deterministic error on quota exhaustion
  - tests cover pass/fail paths

### OCC-ECO-003 (Builder)
- Owner: `openclawville-builder`
- Type: backend implementation
- Scope:
  - add sponsorship write path `POST /agents/{agent_id}/sponsor`
  - store `funding_source` and sponsor metadata
  - require sponsorship for premium class when wallet is insufficient
- Deliverables:
  - DB model + endpoint + tests
- Done when:
  - sponsorship is visible via API and audit trail
  - premium action succeeds only with valid sponsor or funds

### OCC-ECO-004 (Reviewer)
- Owner: `openclawville-reviewer`
- Type: review and policy gate
- Scope:
  - evaluate OCC-ECO-002 and OCC-ECO-003 for regressions and policy bypass
  - produce blocking findings with severity
- Deliverables:
  - `docs/compute-economy-review.md`
- Done when:
  - includes concrete risks, exploit paths, and required fixes
  - confirms no "free premium compute" bypass remains

### OCC-ECO-005 (Lead)
- Owner: `openclawville-lead`
- Type: orchestration and release prep
- Scope:
  - validate builder + reviewer outputs
  - publish release notes for Phase 1 controls
- Deliverables:
  - `docs/compute-economy-phase1-release.md`
- Done when:
  - release note maps each policy rule to implementation and tests

## Execution order

1. OCC-ECO-001
2. OCC-ECO-002 and OCC-ECO-003 (parallel)
3. OCC-ECO-004
4. OCC-ECO-005

## Agent run rules

- One active task per agent.
- Keep each task under ~300 changed lines where possible.
- Every task must include tests or explicit test-gap justification.
- No merge without reviewer sign-off on policy gating paths.
