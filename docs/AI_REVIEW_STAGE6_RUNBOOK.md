# Reading and Listening secure cutover runbook

This runbook prepares Stage 6. It has not been executed. Local code and synthetic
provider tests do not establish production configuration, deployment state, or cost
savings. An operator must approve the actual release identities and budget limits.

## Release profiles and ownership

Set `AI_REVIEW_PROFILE` independently and **explicitly** on backend and Worker. It is
server-side; never set it via NEXT_PUBLIC variables or accept it from request data.
On the Worker, a missing, blank, or unknown `AI_REVIEW_PROFILE` fails closed (`503`)
and never falls back to `LEGACY_COMPAT`. Before deploying the Worker, verify that
`AI_REVIEW_PROFILE` is explicitly configured in the target environment.

| Profile | Backend new inference | Public Explain | Cached results |
| --- | --- | --- | --- |
| LEGACY_COMPAT (default) | Gateway if explicitly enabled; otherwise legacy | Legacy generating compatibility | Available |
| SECURE_ENFORCED | Signed gateway only; gateway and issuance must both be enabled | 410, no context callback or provider | Available |
| SECURE_DEGRADED | No inference | 410 | Saved, valid shared and private hits remain available |

LEGACY_COMPAT is insecure and exists only until coordinated cutover. Setting only
the backend profile does not close an old Worker's public routes. Setting only the
Worker secure profile breaks an old backend's legacy Explain dependency. Secure
activation is a coordinated release gate, not a promise made by one boolean.
Invalid Worker profile returns 503; invalid backend profile fails settings validation.
Missing keys, unknown kid, wrong HMAC/audience/context, missing required tables, and
inconsistent gateway/issuance flags never select legacy in either secure profile.

Quota modes are independent: `AI_REVIEW_QUOTA_MODE=off|observe|enforce`, default off.
Observe records admissions and would-reject events but does not enforce limits.
Enforce applies whichever limits the operator explicitly configures. It is valid to
use HMAC enforcement with quotas off; this is not monetary budget protection.

## Preflight evidence required

Record operator, UTC change window, backend/Worker release IDs and rollback IDs.
Do not print environment files, secret JSON, Authorization headers, ticket bodies,
learner answers, prompts, lease tokens or key material.

Run locally against the reviewed release first:

```sh
git rev-parse HEAD
git status --short
cd backend
.venv/bin/alembic heads
.venv/bin/alembic history
```

On the eventual deployment host, use the confirmed service name and release path.
Repository examples differ: `deploy/alua.service.example` uses 8101 while older
scripts mention another port. Discover actual settings; do not assume either.
Examples below are operator commands to run later, not results from production:

```sh
systemctl show "$ALUA_SERVICE" -p FragmentPath -p WorkingDirectory -p MainPID
systemctl is-active "$ALUA_SERVICE"
nginx -t
# Inspect ONLY timeout/location directives; never dump a full secret-bearing config.
nginx -T 2>/dev/null | rg 'location|proxy_(connect|read|send)_timeout'
df -h
```

Use the service's normal secret injection mechanism in its confirmed working
directory. Run a small presence-only check in that context:

```sh
.venv/bin/python - <<'PY'
from app.core.config import get_settings
from app.modules.practice.ai_gateway.service import rings
s = get_settings()
first, second = rings(s)
print({
  'profile': s.ai_review_profile,
  'gateway': s.internal_ai_gateway_enabled,
  'issuance': s.ai_inference_ticket_issuance_enabled,
  'firebase_enabled': s.firebase_auth_enabled,
  'legacy_auth_enabled': s.legacy_auth_enabled,
  'shared': s.shared_ai_review_enabled,
  'shared_write': s.shared_ai_review_write_enabled,
  'shared_canary': s.shared_ai_review_canary_percent,
  'quota_mode': s.ai_review_quota_mode,
  'inference_kid_present': s.ai_gateway_inference_kid in first,
  'independent_keyrings_valid': bool(first and second),
  'pool_size': s.database_pool_size,
  'max_overflow': s.database_max_overflow,
})
PY
.venv/bin/alembic current
```

Confirm DB capacity with the operator's approved read-only PostgreSQL connection:

```sql
SELECT version();
SELECT version_num FROM alembic_version;
SELECT pg_size_pretty(pg_database_size(current_database()));
SELECT state, count(*) FROM pg_stat_activity
 WHERE datname=current_database() GROUP BY state;
```

Record actual Firebase settings without changing them. Check current login,
practice, Submit/scoring, saved Reading/Listening review and playback health.
Record cache hits, Review failure/latency rates and current Explain behavior.
Worker `web/wrangler.jsonc` names `alua-ielts`, preserves dashboard vars and has
observability disabled. Verify the actual account/version, runtime bindings and
approved safe event sink before relying on Worker event counts. Do not enable
request/header body logging. Use the operator's authenticated Cloudflare dashboard
or existing approved release tooling; do not assume this local repository describes
the deployed version or automatically deploy a dirty checkout.

## Additive migration

Expected local linear head: `20261207_0016`, parent `20261121_0015` (which follows `20261120_0014`).
Existing ticket/job tables cannot count distinct cross-owner admissions or globally
bound active work. 0015 adds `ai_review_quota_gate` and `ai_review_budget_reservations`,
and 0016 adds the partial settlement index `ix_ai_budget_unreleased` on
`ai_review_budget_reservations (scope, claim_identity, fence) WHERE released_at IS NULL`.
No attempts, saved reviews, scoring or source material are rewritten.

Back up using the existing approved backup/restore process. Verify backup age and
restore evidence. With new generation paused and the correct release/service DB
configuration, the later operator may run:

```sh
.venv/bin/alembic upgrade head
.venv/bin/alembic current
.venv/bin/alembic heads
```

Alembic revision tracking makes a repeated successful upgrade a no-op. On failure,
stop cutover, inspect safe errors and confirm transaction rollback/revision. Do not
manually edit alembic_version or mark an unapplied revision applied.

```sql
SELECT to_regclass('ai_inference_tickets'),
       to_regclass('personal_ai_review_jobs'),
       to_regclass('ai_review_quota_gate'),
       to_regclass('ai_review_budget_reservations');
SELECT count(*) FROM ai_review_quota_gate WHERE id=1;
SELECT indexname FROM pg_indexes
 WHERE tablename='ai_review_budget_reservations';
SELECT conname FROM pg_constraint
 WHERE conrelid='ai_review_budget_reservations'::regclass;
```

Singleton count must be one. Never downgrade/drop additive ticket, admission or
budget tables during emergency rollback. Preserve consumption evidence and quotas.

## Directional secrets and destinations

Backend requires `AI_GATEWAY_INFERENCE_KEYS`, `AI_GATEWAY_CALLBACK_KEYS`,
`AI_GATEWAY_INFERENCE_KID`, `AI_GATEWAY_ENVIRONMENT`,
`AI_GATEWAY_WORKER_ORIGIN`, both gateway flags and release profile.
Worker requires both keyrings, `AI_GATEWAY_CALLBACK_KID`,
`AI_GATEWAY_CALLBACK_URL`, `AI_GATEWAY_ENVIRONMENT`,
`INTERNAL_AI_GATEWAY_ENABLED` and release profile. Existing provider configuration
stays unchanged. Configure secrets with the established secret manager/dashboard,
not committed files, command-line literals, shell history or logs.

Keyrings are JSON kid-to-hex mappings validated by the existing protocol. Directions
must have independent key material. Verify valid keyrings and selected kid presence
without displaying values. Current/next rotation: install both accepted keys on both
sides, switch the signing kid, retain the old verification key beyond outstanding
15s tickets plus skew/deployment overlap, then retire it after safe smoke checks.

Production endpoints enforced by source:

- Backend -> `https://alua.study/api/internal/ai/reading/infer` and Listening equivalent.
- Worker -> `https://alua-api.flora-flowers.kz/api/v1/internal/ai/inference/redeem-context`.
- Audiences `alua-worker:production`, `alua-backend:production`; protocol `alua-ai-v1`.

Confirm DNS/TLS, ingress routing and path compatibility separately. Local HTTP
exceptions are only for explicit local tests. Do not configure a production callback
from request Host/Origin or browser data. No learner Bearer travels on internal hops.

## Compatibility matrix and deployment order

| Worker / backend | Flags/profile | Result and decision |
| --- | --- | --- |
| Old / old | Legacy | Existing behavior; bypass remains |
| New / old | Worker LEGACY_COMPAT | Temporary compatibility; bypass remains |
| Old / new | Backend LEGACY_COMPAT, gateway off | Temporary compatibility; bypass remains |
| Old / new | Backend secure | Cannot establish secure cutover: old Worker still exposes Explain; signed routes may be absent |
| New / old | Worker secure | Old backend misses fail closed at Explain; use a generation pause, not a recursive shim |
| New / new | Legacy, gateway off | Compatible but insecure |
| New / new | Gateway on, enforcement off | Signed backend path can work; direct Explain remains exposed |
| New / new | Both SECURE_ENFORCED, both gateway flags on | Candidate secure state, subject to keys/schema/smokes |
| New / new | Secure, gateway or issuance off | Cached reads; new generation unavailable; no unsigned fallback |
| New / new | Secure, missing secret/schema | Cached reads where underlying tables are available; new generation unavailable |
| New / new | Both SECURE_DEGRADED | Cached-only recovery state |

Stage reviewed artifacts and an additive migration first while preserving known
compatibility. Do not leave this preparation period indefinite. Before security
cutover, use a tightly controlled pause of NEW Reading/Listening AI generation only:
apply cached-only on ticket-capable releases, or an ingress rule blocking inference
while an older release is replaced. Preserve login, practice, Submit, scoring,
saved reviews, progress and playback. The exact ingress control must be reviewed
against actual deployment topology; no broad application shutdown is prescribed.

Deploy the new Worker and backend during that pause, configure keys/profile/flags
on both, verify routes/schema/rotation compatibility, then set both to
SECURE_ENFORCED before reopening new generation. This avoids promising impossible
zero-downtime security during mixed old/new versions. An old backend cannot safely
serve new inference after public Explain closure.

## Cutover decision gates and smoke checks

Require all of the following before reopening generation:

1. Reviewed ticket-capable backend and Worker releases match recorded artifacts.
2. 0016 schema is applied and both directional keyrings/kids validate.
3. Correct production audiences, HTTPS origins and fixed paths are confirmed.
4. Public Explain closure is active on EVERY serving Worker version/route.
5. No backend unsigned caller is reachable under the secure profile.
6. Signed Reading and Listening personal-only smokes pass with one ticket/router
   entry/result each. Any live provider smoke is a separate explicitly authorized
   Stage 6 action; Stage 5.4 tests use fake providers only.
7. Synthetic approved shared tests pass locally/staging; do not fabricate real
   Listening approvals or insert synthetic content into production.
8. Saved/historical/private/shared cache reads are verified under quota exhaustion
   and degraded configuration; no hit consumes a reservation.
9. Quota mode is explicitly chosen. Observe/off is not enforcement. Approved limits
   are recorded if enforce is selected; no numerical business defaults are supplied.
10. Health, latency, timeout, DB pool/disk headroom and rollback gates are approved.

Non-generating HTTP checks (run later; never print a learner token):

```sh
curl --silent --output /dev/null --write-out '%{http_code}\n' \
  -X POST https://alua.study/api/reading/explain
curl --silent --output /dev/null --write-out '%{http_code}\n' \
  -X POST https://alua.study/api/listening/explain
curl --silent --output /dev/null --write-out '%{http_code}\n' \
  -X POST https://alua.study/api/internal/ai/reading/infer -d '{}'
```

Expect Explain 410 in secure profiles (and never 200/422/generating on missing or
unknown profiles — missing/invalid profiles fail closed with 503) and internal
inference non-success without HMAC. Repeat with a valid learner identity via the
approved test client, encoded/query/trailing-slash variants, wrong methods and
generic `/api/alua/internal/*`. Verify presence-only that `AI_REVIEW_PROFILE` is
explicitly set on both Worker and backend before cutover.
Generic browser proxy denies internal paths and never forwards HMAC headers.
Successful Review smoke requests must use real authorized completed attempts and
existing public Review contracts; do not synthesize claims or expose tickets.

## Quotas and timing

Configurable variables: `AI_REVIEW_QUOTA_WINDOW_SECONDS` (default 3600),
`AI_REVIEW_QUOTA_LEARNER_LIMIT`, `AI_REVIEW_QUOTA_GLOBAL_LIMIT`,
`AI_REVIEW_QUOTA_GLOBAL_CONCURRENCY`, `AI_REVIEW_QUOTA_LEARNER_CONCURRENCY`.
All limits default unset; quotas default off. Fixed windows start at UTC epoch
multiples of the configured seconds; boundary bursts are an explicit fixed-window
tradeoff. Learner windows/concurrency span both modules. Shared work is charged to
the actual requesting winner, once; sharing beneficiaries are not charged.

One short locked singleton transaction serializes indexed reservation counts and
ticket insert across processes. Contenders/cache hits never reach reservation.
Quota rejection returns 429 with conservative Retry-After derived from DB window
reset/active deadlines. No global or other-user counts are exposed. Database quota
failure fails closed. Observe/admitted events emitted before commit are provisional;
the committed reservation table is accounting truth. Reconcile events with committed
tickets; do not interpret log count alone as paid execution count.

Completion releases active slots. Known pre-consumption personal failures can
release slots. Window counts are deliberately not refunded, even for known failures;
this conservative policy prevents retries from laundering admission allowance.
Unknown consumed work retains its active slot until signed deadline + 5s. It remains
charged in its window and quarantined afterwards; slot expiry is not permission to
repeat that claim. Shared pre-consumption failures conservatively retain the slot
until the same deadline. Crashes cannot retain active concurrency forever.

| Boundary | Before Stage 5.4 | Secure profile after Stage 5.4 |
| --- | --- | --- |
| Browser | 55s | 55s shared constant |
| Public Review proxy | 55s | 53s, leaving response margin |
| Backend cooperative Review | 48s | 48s; includes preparation and persistence |
| Signed transport | <=43s | <=43s; minimum remaining budget 6s |
| Ticket execution deadline | <=42s and claim | Same authoritative clamp |
| Callback | 3s | 3s |
| Provider router | task cap 45s | min(task cap, ticket remaining -1s, Worker remaining) |
| Worker handler guard | 50s | 50s plus signed deadline checks |
| Personal/shared lease | 65s / 50s | 65s / 50s; final DB-clock fencing |

All times are upper bounds or cooperative budgets, not additive promises. Existing
router fallback receives the remaining ticket budget and cannot start after expiry.
Ticket/HMAC clocks need synchronization; measure UTC skew before cutover. Gateway
SQL has local 250ms lock and 1s statement waits. Synchronous DB acquisition/thread
execution cannot be forcibly stopped by an asyncio timer; no strict ASGI wall-clock
SLA or cancellation of already billed provider work is claimed. Verify actual ingress
limits exceed the 53s proxy envelope; the repository nginx example's 90s is not proof
of live configuration. Do not increase all timeouts to mask failures.

## Observation and quarantine recovery

Use a read-only operator DB role and the reviewed release:

```sh
.venv/bin/python -m app.modules.practice.ai_gateway.diagnostics --limit 20
```

The CLI bounds output to at most 100 recent consumed tickets, reports unresolved
admission ID, module/scope/status/fence, consumed status, saved/private result flags,
source-current status and age. Each DB transaction is read-only and statement-bounded.
This is a recent sample, not an exhaustive backlog inventory. A private cache result
is marked recoverable only after existing evidence/source validation. A present shared
publication is not asserted validated just because a row exists. Inspection failures
return conservative flags without exception text containing private context.

Recovery through normal authenticated Review may return a saved result, revalidate a
shared publication, or complete personal persistence from validated private cache
with a fresh fence. No diagnostic endpoint or force-provider retry command exists.
Never reset consumed to issued, delete consumption evidence, refund unknown work or
remove fencing. If no validated result is recoverable, investigate provider telemetry,
context identity and timings. A second provider execution after uncertainty requires
a separate future explicit administrative policy and authorization; it is not offered
by this release. Learners continue to receive the existing bounded Retry/Unavailable UI.

## Canary and cost observability

Start security enforcement with shared flags OFF/OFF/0. Personal-only generation is
signed independently. Observe errors/cost admissions first. Enable shared canary only
in a later approved step and only for eligible sources; real Listening semantic
approvals remain pending. Do not alter shared identities or manufacture approvals.

Safe event taxonomy includes personal/shared cache hits, eligibility, claims,
contenders, quota reserve/reject, issued/consumed/rejected tickets, router start/
complete/fail, unknown outcome, personal saved/shared published, and Explain denied.
Use module/scope/outcome dimensions, not learner identifiers or prompts. Existing
router telemetry records provider attempt outcomes; one admission can have several
provider attempts. Compare committed new admissions/router entries with cache hits
for approximate generation avoidance. No monetary savings claim is valid without
measured token usage and confirmed pricing.

Abort rollout on unexplained duplicate entries, replay acceptance, unsigned traffic,
stale publication, quota over-admission, sustained DB lock/pool failures, cache-read
regression, privacy leakage or loss of Submit/scoring/playback. Choose thresholds
with the operator from observed baseline; no arbitrary production thresholds are set.

## Rollback and key incident response

After secure cutover, never silently restore LEGACY_COMPAT or a provider-generating
Explain release. Roll back to a previously verified ticket-capable backend AND
Worker, keeping SECURE_ENFORCED and additive schema. If none is known safe, set both
sides SECURE_DEGRADED and keep cached reads and ordinary practice available. Verify
Explain remains 410 and no new tickets/router entries occur. Repair keys/config/schema
or release, repeat gates, then explicitly reopen secure generation.

For suspected key compromise: pause new inference on both sides, remove compromised
kid from verification rings, install independent replacement direction keys, verify
presence/audiences without printing secrets, account for outstanding tickets and
unknown outcomes, then repeat signed/non-generating smokes. Preserve audit evidence.
Any exceptional return to an insecure legacy release requires a separate explicit,
time-bound security exception and remediation owner; it is not this rollback plan.
