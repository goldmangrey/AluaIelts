# Alua stabilization progress

Updated: **2026-12-26, Asia/Almaty**. Stages 0–4 accepted and preserved; Stage 5A technical preparation completed, external release prerequisite unresolved. No deployment.

## Approved roadmap

| Stage | Status | Scope | Completed work | Remaining work | Validation | Commit hash | Blockers |
|---|---|---|---|---|---|---|---|
| 0 — Production Safety | COMPLETE WITH LIMITATIONS | Preserve code, DB, rollback and design; isolate development | Local + Oracle checkpoints, encrypted off-VM backup/full local restore, 18 screenshots, rollback guide, two worktrees | Release rehearsal; exact frontend source parity; full local audio provision if needed | See evidence below | `8d3ee399a0f14101c328e2b21d34c17cbfc44531` product; `56dc8f6a321dd6f3a23f0f6cdd3c0ed0bc6476b6` Oracle; final baseline tag `safety/stage0-ready-20261222` | Unattended rollback blocked; no full frontend disaster-recovery rehearsal |
| 1 — Reading & Listening Quality | ACCEPTED WITH LIMITATIONS | Datasets, scoring, assets, validators | 73 Reading failures and 22 Listening positions repaired; snapshots preserved | Source/provenance limitations in Stage 1 report | 5,760-question validator; targeted regression rerun after integration | `efec24336dd7`, report `a8302ccfd83b` | LS-004, LS-007 and three closed Reading exams remain gated |
| 2 — Writing Reliability | ACCEPTED WITH LIMITATIONS | Personal assessment, recovery, accounting | Lease recovery, bounded format repair, validation and migration 0017 preserved | Paid calibration/rollout excluded | Writing contracts + PostgreSQL regressions | `71e37eb`, report `a7c263f` | Groq-only numeric Band gate preserved; no live calibration |
| 3 — AI Gateway & Cache Optimization | COMPLETE WITH LIMITATIONS | Safe exact reuse, bounded concurrency, telemetry | Canary traffic explained; matching eligibility, Translate reuse, thread admission, truncation guard, metrics | Future production observation; no rollout | See Stage 3 evidence below | Integration merges `0546af3`, `5e762fa`; implementation `7f8d31f` | No paid inference; Worker log retention/provider availability not fully verified |
| 4 — Final Regression | PASS WITH LIMITATIONS | Cross-module functional and visual checks | Dataset/browser/API regression, cache concurrency, migration/build checks; draft lease fix | Stage 5 security decision, rollback rehearsal, real release configuration | See Stage 4 evidence below | `63ff81a` implementation/tests; journal in following commit | No reproduced functional P0/P1 remains; release gates below |
| 5A — Release Preparation | BLOCKED — external prerequisite | Security patch, real public build, rollback preparation, Git publication | Technical checks and local rollback rehearsal PASS; implementation pushed | Owner must resolve private Cloudflare account prerequisite | See Stage 5A below | `825fa8b` implementation; following journal commit | External account prerequisite; no production deployment |
| 5B — Production Deployment | NOT STARTED | Approved controlled release and monitoring | Exact procedure in `docs/ALUA_ROLLBACK.md` | Fresh backup, final drift checks, migration/switch, smoke and monitoring | Future production checks only | — | Separate authorization; Stage 5A external prerequisite |

Stage 1 and Stage 2 ran **in parallel, in separate worktrees**, starting from
the same commit resolved by `git rev-parse safety/stage0-ready-20261222`.
A commit cannot contain its own hash; the immutable local tag pins the complete
Stage 0 baseline including this log and design assets. No push was performed.

## Principles

1. Correctness first.
2. Preserve existing design.
3. No unnecessary refactoring.
4. No overengineering.
5. AI quality before token savings.
6. Reuse existing implementations.
7. Speaking remains paused.
8. Protect existing production users.

## State preserved and actual differences

- Original repo: `/Users/yeskendir/Projects/Alua`, branch `main`, HEAD
  `29b0222239c3101266aff798e168ebfe8f16fc68` (Speaking checkpoint preserved unchanged).
- Origin: `https://github.com/goldmangrey/AluaIelts.git`; actual `ls-remote main`
  `466d96c714c3806fad4ea50e7e7d1036b6724bc1`. Local main is ahead by that one Speaking commit.
  Original index had no staged changes; 59 tracked modifications and existing untracked files
  were inventoried. Main/HEAD/index and all 7,374 inventoried file contents are preserved.
- Safety branch `safety/stage0-local-20261222`: 103 selected changed/new product/test/template
  files saved by explicit paths; Reading, Listening, Writing, AI Gateway/Review/Cache,
  auth, all 16 migrations and existing deployment code included through ancestry.
  Generated `web/next-env.d.ts` and browser-result JSON were excluded; originals remain.
  Existing untracked Speaking drafts, audit, archives, logs and work files remain in place.
- Oracle exact-source branch `safety/stage0-production-20261222`, commit `56dc8f6a321dd6f3a23f0f6cdd3c0ed0bc6476b6`:
  2,911 source/content/test/template files saved under `snapshots/oracle-ai-review-20261207/backend/`.
  This snapshot is deliberately separate and was not merged over the local implementation.
- Backend comparison: 2,899 byte-identical files; 8 different; 4 initially classed production-only
  (3 dotfile inventory exclusions actually exist locally, plus old Speaking catalog).
  Product API/config differences are the frozen local Speaking integration/settings;
  five test files are older in production; Writing archive CSV differs only in line endings.
  Reading/Listening/Writing/AI implementation and migrations match. Local extras include
  Listening provenance/reconciliation and newer tests. No conflict was auto-merged.
- Production-only historical Speaking catalog is preserved as snapshot data, never enabled
  or used to modify the frozen prototype. No Speaking implementation was edited.
- Git-only historical release branches (`release/*`) are retained; no checkout/prune/reset/clean
  was applied to the original tree. They were not selected as the development baseline.
- New migrations 0012–0016 and AI Gateway were absent from the original Git HEAD/remote,
  now present in safety Git. No database migration was applied on Oracle.
- Backend release: `/opt/alua/releases/ai-review-20261207`; process cwd verified, PID 1025827;
  direct ExecStart, **no active symlink**. 33 drop-in files on disk, 30 effective `.conf` paths.
- Effective process flags: `APP_ENV=production`, `DEBUG=false`, Firebase/legacy/self-registration
  enabled; AI profile `SECURE_ENFORCED`, internal gateway/ticket/shared reviews enabled,
  canary 5%, quota `observe`, DB pool 2 + 1 overflow. Private inventory lists env dependency
  names/paths and config hashes, not secret values. Configs are additionally encrypted off-VM.
- DB: PostgreSQL 17.11; `alembic_version=20261207_0016`, 447,305,395 bytes at inspection.
  Local migration graph: exactly 16 revisions, single head `20261207_0016`.
- Worker `alua-ielts`: `e564b5aa-b584-4d06-9daa-fa91a71b98c1`, 100%; deployment
  `7374a712-8bdd-4121-9bcd-381663ad536c`. Compatibility date `2026-10-23`;
  bindings AI, ASSETS and WORKER_SELF_REFERENCE. Secret **names only** checked with Wrangler.
  Bundle + sourcemap captured outside Git. 4/11 comparable compiled modules differ locally;
  sourcemap contains compiled modules, so exact original TS parity cannot be proven.

## Backup and restore evidence

- Existing mechanism: daily `pg_dump -Fc`, archive-list check, `age` encryption;
  weekly private-cluster restore check. Local 14-archive rotation and hourly checker;
  reported external destination remains unconfigured. It was not changed.
- Latest existing archive: `alua-20261220T233251Z.dump.age`, 62,669,234 bytes;
  SHA-256 `c8c893909cc69ad1017fe9608a2fc0d1775e57ef55c89069e70ed46107fcbaa7`.
  Copied byte-for-byte to the Mac. Its old recipient identity was not located; old archive
  decryption was not claimed. Scheduled last restore marker: 2026-12-13 23:38:11 UTC.
- Fresh consistent backup: `/Users/yeskendir/Backups/Alua/stage0-20261222/alua-stage0-20261222.dump.age`, **63,320,458 bytes**;
  SHA-256 `675fdd126c33b09f248cff3723afb8e5c98997b7b0b685dbf33c652e7a772092`.
  Created by read-only `pg_dump -Fc --lock-wait-timeout=10s` streamed over SSH to local age.
  No new VM archive, backup rotation/deletion, service restart or production write.
- Full age decryption/authentication and `pg_restore --list`: PASS.
  Full `pg_restore --exit-on-error --no-owner --no-privileges`: **PASS** into a new
  local PostgreSQL 17 Unix-socket-only cluster, TCP disabled, port 65439, schema verified.
  Cluster stopped and temporary plaintext dump/database removed after successful verification.
  No user rows, essays or PII were printed.
- Files/directories: backup root `~/Backups/Alua/stage0-20261222/` (0700), files 0600.
  New key: `~/.config/alua-backup/stage0-20261222.agekey` (0600; parent 0700), outside Git
  and separate from archive directory. `age` CLI installed locally for this task.
  Independent offline storage of this key remains advisable; this task created one Mac copy.
- Also preserved encrypted PostgreSQL globals and production systemd/env/Nginx configuration.
  Roles/privileges restore, whole-VM recovery, static edge assets and full audio off-site
  recovery were not rehearsed. Config archive readability and hashes checked separately.
- Private evidence/inventories: `backup-verification.json`, original/local/prod SHA manifests,
  source comparisons, configuration inventory, Cloudflare deployment/bundle inventories,
  installed Python packages, staged diffs, and initial Git index/status in the same backup root.
  These artifacts and backups were not sent to GitHub, AI services or third-party storage.

## Validation and design

- Existing audit reused: requested five reports read; no new comprehensive audit.
- 18 baseline PNGs + checksums/provenance: `docs/design-baseline/manifest.json`.
  13 reused audit screenshots, 5 local Playwright supplements; all nine requested screens
  covered on desktop/mobile. Home uses authenticated desktop and guest mobile;
  Writing mobile editor is 320x568; other mobile views are 390x844.
  Listening catalog metadata is synthetic; no real-user session/DB is used.
- Local supplements: Reading Catalog x2, Listening Catalog x2, Listening Review mobile.
  No page errors/failure states; image dimensions/PNG signatures/checksums verified.
- Targeted existing offline Gateway protocol suite: **38 passed**; no network/AI provider calls.
  Existing migration 0015 whitespace warnings were retained without editing source.
- Rollback: **BLOCKED** for unattended use. See `docs/ALUA_ROLLBACK.md` for the manual
  order, pinned versions, whole drop-in restoration, dependency checks and DB restrictions.
  No real rollback or restart rehearsal was performed.

## Parallel workspace handoff

| Owner | Absolute worktree | Branch | Local ports frontend/backend/PG socket |
|---|---|---|---|
| Antigravity | `/Users/yeskendir/Projects/Alua-worktrees/antigravity` | `fix/reading-listening-quality` | 3401 / 8101 / 55441 |
| Codex | `/Users/yeskendir/Projects/Alua-worktrees/codex` | `fix/writing-reliability` | 3402 / 8102 / 55442 |

- Both branches are pinned to `safety/stage0-ready-20261222`; no Stage 1/2 changes started.
- Dependencies use separate local APFS-cloned `web/node_modules` and `backend/.venv`;
  no shared writable dependency/build directory. Use `.venv/bin/python -m ...` so copied
  console-script shebangs cannot accidentally select the original environment.
- Private runtime state: `~/.local/share/alua/stabilization/antigravity/` and `/codex/`;
  separate socket paths, DB names, caches, logs, HOME and TMP directories.
  Each worktree receives local-only env files; no production credentials/Firebase config copied.
- The existing `scripts/local-stack.py` has a shared hardcoded state location and real Firebase
  setup; **do not run it for these worktrees**. Private launch instructions/env are in each
  workspace runtime `README.txt`. Tests use existing isolated PostgreSQL/synthetic fixtures.
- Reading Cambridge PDFs: 18 originals at `/Users/yeskendir/Projects/Alua/ieltsbooks/`,
  available as **read-only input** by absolute path; do not edit/move them or copy the corpus.
  Reading/Listening datasets, images, transcripts, waveforms and automated tests are in each
  Git worktree. Existing audit is read-only reference at the original project's `audit/`.
- Full original Listening audio is not local at the former `~/Desktop/Listening` path.
  Available on Oracle `/opt/alua/shared/listening/audio`; use authorized **read-only selective**
  retrieval into the requesting agent's private state if a concrete test needs original audio.
  No gigabytes of audio/PDF were duplicated. Synthetic audio is available through test fixtures.
- Scope ownership: Antigravity edits Reading/Listening/data/assets/validators; Codex edits Writing
  assessment/retry/pending/validation. Coordinate shared api/config/migration files before edits;
  no common file/worktree/DB/build directory may be written by both agents.

## Closing constraints

Production service/configuration/Worker/DNS/Firebase and user data were not modified.
No push, deployment, restart, production migration/restore, paid AI call, design change,
Speaking change, destructive Git command, backup deletion or release deletion was performed.
Final verdict: **STAGE 0 COMPLETE WITH LIMITATIONS**. Do not start Stage 1 or Stage 2 automatically.


## Stage 3 — AI Gateway & Cache Optimization (2026-12-25)

**QUALITY FIRST. COST OPTIMIZATION SECOND. STAGE 3 COMPLETE WITH LIMITATIONS.**
No Stage 4, push, deployment, production flags/migrations/writes/restart, paid AI calls,
Billing activation, new service or infrastructure. No UI/CSS/navigation/Speaking changes.

### Integration and isolation

- Worktree `/Users/yeskendir/Projects/Alua-worktrees/integration`, branch
  `integration/alua-stabilization`, created at `90a1ba2b987463e26f237d5ed2eb9c50cfa6fcbb`.
- Stage 3 implementation commit: `7f8d31f0a0c8ed93b0b4729c595ca981431411db`.
- Non-fast-forward merges `0546af3` (Stage 1 report head `a8302ccfd83b`),
  then `5e762fa` (Stage 2 report head `a7c263f`). Both implementation/report pairs
  remain ancestors. Zero conflicts. Original dirty main and both agent branches untouched.
- Production snapshot branch never merged over newer local fixes. Dataset history,
  repairs, contracts, Writing recovery and migration `20261222_0017` preserved.
  Stage 1 dataset/grading/UI files are byte-identical to the accepted implementation.
  `.gitignore` gains a local evidence exclusion; Stage 3 separately fixes the legacy Reading
  disk-flight guard on read-only cache probes. Stage 2 has additive Groq telemetry, anonymous Writing
  request/cache-hit logs and contract-test updates. Assessment/recovery behavior is preserved.
  One migration head; fresh upgrade and incremental 0016→0017 are tested locally.
  Old Gateway migration test expected 0016: updated to the accepted 0017 head.
- Separate APFS-cloned `.venv` and `web/node_modules`; no shared writable dependencies.
  Tests provision disposable PostgreSQL Unix sockets `/tmp/alua-pg-*`, TCP disabled,
  synthetic learners/media and mock providers. No original `.env` copied, no production
  database restored into the test cluster. No shared persistent development DB used.
- Stage 1 validator rerun: 5,760 positions, 69/69 open Reading 40/40,
  72/72 Listening 40/40/Band 9, 801 assets, zero reachability/scoring failures.
  Historical results/snapshots are not rewritten; content/key changes affect new snapshots.

### Why shared cache is empty — observed production aggregates

Read-only SSH to the existing authorized `oracle-alua`; connection forced PostgreSQL
`default_transaction_read_only=on` and bounded statement timeout. Only aggregate output
left the VM. No learner identifiers, answers, essays, prompts or credentials printed.

| Observation, 25 December | Result |
|---|---:|
| Personal reviews | 940: Reading 522, Listening 418 |
| Secure inference tickets | 359: Reading 220 consumed, Listening 138 consumed + 1 revoked |
| Shared tickets / reviews / jobs | 0 / 0 / 0 |
| Current canary population | 76 of 1,678 learner profiles |
| Tickets belonging to current deterministic 5% cohort | **0 of 359**, from 31 distinct active ticket owners |
| Saved reviews belonging to cohort | 6; all **17 November**, four Reading and two Listening |
| Earliest / latest secure ticket | 7 December / 25 December |

Effective process flags reconfirmed: `SECURE_ENFORCED`, internal Gateway enabled,
shared read/write enabled, canary 5%. Cohort computation is unchanged:
`int(sha256(uid)[:8],16) % 100 < 5`. No UID/attempt ID enters the shared key.
The six historical personal reviews predate every retained secure ticket. The canary is sticky
per learner, not a random 5% sample of individual requests; all 31 active ticket owners are outside it.
**No new inference traffic from the current pilot cohort is observed.** Zero shared jobs
therefore does not establish a publication/transaction defect. Local eligible signed
requests do publish and reuse correctly. Personal hits legitimately bypass shared work.

Limits of this conclusion: the original cohort assignment/configuration history and
all rejected request events are not retained in these tables. A request-level historical
breakdown of eligibility bypasses, canary entry, provider timeouts/429 and invalid outputs
cannot be reconstructed from saved successes. Thus absence of a hidden historic failure
is not asserted. New anonymous structured events close part of this observability gap.
Listening real-corpus provenance remains a separate intentional restriction, not a cache defect.

### Providers: verified IDs, routing and availability

The original AI-001 finding is **not confirmed**. All three disputed IDs have official
supporting documentation: [Gemini 3.5 Flash-Lite](https://docs.cloud.google.com/gemini/platform/models/guides/gemini-3-5-flash-lite)
and [GPT-5.6 Terra/Luna](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-5.6&site_locale=en).
No model replacement made. Additional official sources:
[Groq GPT-OSS 120B](https://console.groq.com/docs/model/openai%2Fgpt-oss-120b),
[Cloudflare Gemma 4](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/),
[OpenRouter free model](https://openrouter.ai/google/gemma-4-26b-a4b-it%3Afree).
A public read-only OpenRouter `/api/v1/models` GET confirms the exact configured free ID,
zero published pricing, text output and `response_format`; no inference performed.

| Function | Primary / fallbacks | Timeout / retries / token cap / structure | Runtime and observed status |
|---|---|---|---|
| Reading Review | Groq `openai/gpt-oss-120b` → CF `@cf/google/gemma-4-26b-a4b-it` → Gemini `gemini-3.5-flash-lite` → OpenRouter `google/gemma-4-26b-a4b-it:free` | Attempts 18/12/8/7 s; total task 45 s, secure inference bounded to 42 s, transport 43 s; no same-provider retry; 2,400 tokens; JSON object + source/evidence validators | Groq/CF configured and enabled routing; successful saved usages **313/209**. Gemini/OpenRouter configured in source; sensitive tasks default denied unless `AI_EXTERNAL_TASKS` includes task and key/enable flags permit; live account routability **not verified** |
| Listening Review | Same chain and IDs | 18/12/8/7 s; when only Groq/CF eligible CF cap 18 s; 1,800 tokens; JSON + verified evidence gates | Groq/CF successful usages **340/77**, one legacy empty provider. Other providers not observed; audio shared publication requires verified binding |
| Writing assessment | **Groq only**, same 120B | Stage 2: each call ≤35 s; task 40 s, up to two reserved calls only for format repair; route total 100 s, client 110 s; 5,000 tokens; strict `json_schema` + server contract | 33 completed assessments, numeric fallback disabled. No new calibration, no cheap-model substitution |
| Smart Translate | Same chain as Reading | 5/4/3/3 s within 15 s including backend checks; configured cap 160; Groq reasoning floor **1,200 retained**; JSON + exact expression/offset validator | Source routing enabled; no historical durable provider-usage table. Mock route verified. Live usage cannot be inferred from review counts |
| AI Progress report/chat | Backend OpenAI `gpt-5.6-terra` | Timeout 30 s per parse, outer retry + SDK retry; 3,000 output tokens; Responses Pydantic parse | Runtime key absent, flag **false**, 0 reports/conversations: configured ID, **disabled/unavailable in this runtime**, successful usage not observed |
| Exercise generation | Backend OpenAI `gpt-5.6-luna` → deterministic generator | Timeout 20 s, SDK retry setting 1 (not an extra outer retry); 2,500 output tokens; Responses Pydantic parse | Runtime key absent, flag **false**, 0 sessions: configured ID, **disabled/unavailable in this runtime** |

Other discovered AI routes are disabled Worker placeholders; Speaking excluded and unchanged.
Provider states are deliberately distinct: a documented ID/configured route does not prove
credentials, task flags, quota or successful live inference. Current Worker external-task flags
and live Gemini account availability were not independently queried. Existing successes prove
Groq/CF usage, not why another provider failed. Fallback share is not a timeout statistic.
Backend OpenAI's dormant 12 s generic proxy versus 20/30 s provider budgets remains a
known activation limitation; no blanket timeout increase or activation performed.
OpenRouter's cold catalog GET remains inside its attempt deadline and fail-closed free policy.

### What changed and what can be reused

- Existing PostgreSQL personal/shared tables, leases, fences, signed Worker contract,
  validation and persistence retained. No new schema/migration/infrastructure.
- Shared and personal waiters now poll up to 40 s within the existing 48 s request deadline,
  with persistence reserve and `503 Retry-After: 5` when the bounded window expires.
  Synthetic adapter wait is bounded to 5 s/50 polls. Non-running admissions return immediately;
  waiters observe failure/lease expiry with read-only checks and stop promptly. A final cache
  recheck covers publication racing with status observation. Leases/retry quarantine unchanged.
- Reading read-only disk-cache probes no longer enter the legacy generation flight;
  otherwise a durable personal waiter could receive 429 before reaching admission. Atomic
  private cache publication and the generation flight itself are preserved.
- Public review routes await a separate per-app limiter of 16 review threads. The default
  callback/dependency limiter stays available. Queue time counts against the original deadline;
  no inference is detached on cancellation. Secure paths return DB sessions before polling/network.
  Explicit `LEGACY_COMPAT` retains its older transaction-bound saved-review lock; production
  remains `SECURE_ENFORCED` and no profile was changed.
  A stalled synchronous driver can still exceed a cooperative deadline; this pre-existing
  limitation is not disguised as a hard real-time guarantee.
- Independent Reading `matching_information`, `matching_features`,
  `matching_sentence_endings` can share only exact offered labels with complete trusted
  context and no group/visual/source issue. Added `form_completion` to unanswered policy;
  incorrect free text remains bounded by the existing source/privacy safeguards.
- TFNG/YNNG/single choice exact wrong answers and eligible unanswered continue to share.
  Bounded source-derived text typos remain **exact distinct keys**: `hill`, `hil`, `hell`,
  case and whitespace variants are never fuzzily merged. The one-edit check is only an
  eligibility privacy gate, never key equality or grading. Existing constraints unchanged.
- Whole raw shared explanations now receive UID/attempt/contact prose rejection, including
  choice/unanswered output; previously this extra check applied only to exact-text schema.
- Non-Writing `finish_reason=length` is rejected even if JSON parses, preventing a truncated
  review/translation from entering cache. Writing's Stage 2 truncation gate unchanged.
- Translate still authenticates identity, attempt ownership, private-practice policy and exact
  source membership before every cache read. Key now hashes `translate-v2`, fixed `ru`, full
  frozen public block and exact sentence/selection/offsets. Same context across learners and
  attempts can reuse the existing 60 s per-isolate cache/inflight promise. Arbitrary text and
  different contextual meanings cannot collide. No cross-isolate durability is claimed.
- Anonymous structured backend events record request/cohort, eligibility reasons, personal
  and shared hits/misses, claims and publication. Worker telemetry records actual inference
  dispatches separately from configuration/catalog rejection, sanitized available token counts,
  latency, invalid output, rate limits and fallback success. No full prompt/response/PII logging.

Shared key already includes module, exam/question, source/context/key digests, grading policy,
wrong-answer/unanswered state, exact answer, language, prompt/validation/schema/model-policy
versions and evidence provenance. Content revision and frozen key changes invalidate reuse;
UID/attempt/fingerprint are excluded. No unnecessary new version dimensions added.
Historical personal reviews remain owner/attempt/input-fingerprint scoped, intentionally stable
across provider upgrades; changed snapshots/answers/results produce a different fingerprint.
Current review/translation product language is Russian; language-separated key behavior is tested
at repository contract level, not presented as a new multilingual UI feature.

Intentionally not shared: Writing essays/feedback, correct-answer AI (still disabled),
user history, arbitrary private text, ambiguous/unsupported visuals, grouped/multi-selection
or unordered answers, headings with unsupported roman-label contract, unsupported maps/diagrams,
unverified Listening provenance, invalid/partial output. Unavailable/ineligible source falls
back to the existing personal path or explicit source-unavailable result; it never broadens
publication just to improve hit rate. No common-base multi-layer explanation system introduced.

### Reproducible mock economics and concurrency

Before is the integrated accepted source `5e762fa`, not old production code.
All counts below are measured with local mocks; no financial savings estimate is inferred.

| Scenario | Before provider calls | After provider calls | Quality/isolation result |
|---|---:|---:|---|
| A first eligible exact wrong answer | 1 | 1 | Full validated generation |
| A reopen | 0 extra | 0 extra | Personal saved review, owner isolated |
| B identical existing eligible error | 0 extra | 0 extra | Existing shared behavior preserved |
| C different incorrect answer | 1 extra | 1 extra | Separate key and explanation |
| Two eligible unanswered users | 1 total | 1 total | No invented learner reason; sentinel key |
| Independent matching, each of 3 real examples, two users | **2 total** | **1 total** | Real endpoints/evidence validators; exact error preserved |
| Translate same public context, two users/different attempts | **2 total** | **1 total** | Authentication/policy still checked on hits |
| Translate `bank` in different sentences | 2 total | 2 total | Different meanings isolated |
| Different language, content context, answer key | 1 per distinct key | 1 per distinct key | No stale cross-version reuse |
| Invalid generation | 1 attempted | 1 attempted | Zero shared publication |
| Writing same essay, two users; changed essay | 2 + 1 | 2 + 1 | Personal assessments, reopens zero calls |
| Listening unapproved binding | 1 personal | 1 personal | Zero shared publication; unavailable source zero calls |

Actual before/after trusted-adapter PostgreSQL concurrency matrix:

| Mock delay | Concurrency | Calls before → after | Errors before → after |
|---|---|---|---|
| 0.1 / 0.7 / 2.2 s | each of 1, 5, 10, 20, 50 | 1 → 1 in every case | 0 → 0 |
| 8.5 s | 1 / 5 / 10 / 20 / 50 | 1 → 1 in every case | 0/4/9/19/49 → 0/0/0/0/0 |
| 35 s | 50 | 1 → 1 | 49 → 0 |

Additional end-to-end public API tests: **50 simultaneous signed HTTP reviews**, one
PostgreSQL connection, mock Worker delay 5.5 s: both personal-only and two-user shared
paths returned **50/50 HTTP 200**, **one provider router entry**, and one/two distinct
personal saved reviews respectively. A read-only disk probe no longer returns legacy 429.

The change reduces repeated generations for newly eligible matching and public Translate.
The concurrency fix improves delivery and avoids unnecessary manual retry pressure; it does
not falsely claim to reduce an already deduplicated one-call generation. Quality is preserved
by retaining model/prompt budgets, exact error separation, source validators and personal Writing.
There is no claim of 90–95% production savings or a corpus-size-derived hit-rate ceiling.

### Checks and operating command

Validation artifacts (ignored, no user data) live in `work/stage3/`.
- Final cache/adapter/orchestrator/acceptance run: **170 passed**, including 21 concurrency
  combinations (20 matrix cells + 50 requests/35 s), exact-error, unanswered, version/language,
  ownership, invalid output and personal Writing isolation. Before-source runs are separate.
- Additional signed HTTP-50 personal/shared regressions: **2 passed**.
- AI/Translate contracts: **139 passed**; Writing reliability contracts: **26 passed**.
- TypeScript `tsc --noEmit --incremental false`: PASS. ESLint on all changed TS: PASS.
  Targeted Ruff and `git diff --check`: PASS. Metrics backend/Worker JSONL smoke: PASS.
- Full targeted backend run (Gateway/protocol/signed HTTP/cutover, Writing, Reading,
  Listening, exam reliability, AI evidence/provenance/reconciliation): **375 passed,
  1 skipped**, 197 pre-existing warnings. Optional full Writing browser fixture skipped;
  Writing's 26 contract cases and backend recovery/migration regressions passed.
- After the final Reading read-only flight fix, targeted Reading AI + secure regressions:
  **85 passed**, 18 intentionally deselected browser/fault cases already covered above.
  Both HTTP-50 cases also passed on that fix. The later personal-hit logging addition
  is metadata-only and passed targeted Ruff; it does not alter return/control flow.
- Known Alembic config and Pydantic warnings were retained, not polished away.
  Test-generated tracked screenshots restored to their committed baseline and excluded
  from the implementation commit; there are no screenshot/design changes.

Run the existing suites from their own directories (local PostgreSQL binaries on PATH):

```sh
(cd backend && PATH="/opt/homebrew/opt/postgresql@17/bin:$PATH" .venv/bin/python -m pytest -q tests/test_shared_adapters.py tests/test_review_orchestrator.py tests/test_shared_reviews.py tests/test_stage3_cache.py)
(cd web && node node_modules/@playwright/test/cli.js test --config=playwright.ai.config.ts)
(cd web && node node_modules/@playwright/test/cli.js test --config=playwright.writing.config.ts)
```

For before-source reproduction, `git show 5e762fa:backend/app/modules/practice/review_orchestrator.py`
can be saved under ignored `work/stage3/orchestrator_before.py`; set `ALUA_STAGE3_BASELINE` to
its absolute path when running `test_stage3_cache.py -k measured`. The same approach with
`shared_adapters.py` / `ALUA_STAGE3_SOURCE_BASELINE` runs the three matching cases;
`web/src/app/api/translate/route.ts` / `ALUA_STAGE3_TRANSLATE_ROUTE` runs the two-user
Translate contract. Baseline hooks affect tests only; production code never loads them.

One read-only command after a future authorized deployment, from the integration root:

```sh
ssh -o BatchMode=yes oracle-alua 'sudo -n journalctl -u alua-api --since "30 days ago" -o json --no-pager' | python3 scripts/ai-cache-metrics.py
```

The script reports 24-hour / 7-day / 30-day windows by module. Optional retained Worker JSONL
can be passed together with backend journal JSONL as positional filenames. Worker logs must
actually be captured/retained; current Worker observability is disabled. No flag is changed here.
Missing samples are **unknown**, not fabricated zeros. Token/latency sums include sample counts;
no dollar conversion. Duplicate successful inference cannot be proven from existing anonymous
logs and is explicitly `null`; job/ticket fencing and local measured call counts are the available
correctness evidence. Script never connects to a database or invokes a provider.

Remaining limitations: production effectiveness after rollout is unmeasured; no paid quality
calibration, external-provider credential/quota verification or full historical eligibility
reconstruction. Dormant backend OpenAI timeout alignment requires attention before activation.
Persistent/distributed Translate caching and generalized group/visual sharing intentionally deferred.
Existing Stage 1 source/provenance and Stage 2 calibration limitations remain in their reports.
At Stage 3 completion, Stage 4 required separate authorization, subsequently supplied. Deployment remains unauthorized.


## Stage 4 — Final Integration & Regression Validation

**Verdict: STAGE 4 PASS WITH LIMITATIONS.** Completed locally on 2026-12-26,
Asia/Almaty. No functional P0/P1 remains reproduced after the targeted fix. This is
regression acceptance, not permission to deploy or a claim that all release gates
have been cleared. Stage 5 has not started.

### Integration and isolation

- Worktree `/Users/yeskendir/Projects/Alua-worktrees/integration`, branch
  `integration/alua-stabilization`; clean starting HEAD `57b4dfdb5e0da34e539bf2940ec503417cedd989`.
  Ancestors `0546af3`, `5e762fa`, `7f8d31f` and both accepted implementation/report
  pairs verified. No new merge or conflict resolution was necessary.
- Source changes: **`63ff81a`**. Original `main` remains
  `29b0222239c3101266aff798e168ebfe8f16fc68`; Stage 1/2 branch heads remain
  `a8302ccfd83b2fcdc649d3d6208004affc555767` and
  `a7c263ff6102e243dc6763ccbe6ff9c83ac02bd9`.
- Backend fixtures used fresh socket-only disposable PostgreSQL clusters under
  `/tmp/alua-pg-*`. Browser apps used loopback APIs, isolated identities, private
  cache directories and mock providers. No production DB, paid inference, live
  Firebase login, production configuration, deployment or Git push was used.
- One Alembic head: `20261222_0017`. Fresh head migrations and the explicit
  **0016 → 0017** preservation test pass. Existing assessments, learner identity
  and attempt data survive the tested upgrade. No migration source was changed.
- Reading/Listening content, dataset revisions, answer keys, backend runtime,
  Gateway routing/models/budgets, Writing quality gate, lockfiles, Wrangler,
  CSS/design and Speaking have no Stage 4 source changes. Existing API contracts
  and historical attempt snapshots remain compatible in the tested scenarios.

### Reproduced defect and bounded repairs

**E2E-002, draft lease self-expiration (P1):** an active owner's delayed heartbeat
could leave its own IndexedDB lease expired, rejecting further draft writes even
when no other tab had acquired it. Reproduced in real Chromium and WebKit by
advancing time ten seconds without a heartbeat. Before: both rejected the write.
After: both save successfully. `draft-storage.ts` now renews the same owner's
lease inside the existing atomic drafts/leases transaction. Another owner's lease
still fences the stale tab; higher revisions and account revocation remain checked.
TTL, lease acquisition, schema and autosave architecture are unchanged.

The existing reliability script now covers this actual-browser case, takeover,
stale-owner rejection and UID isolation. It also covers a delayed final answer
flush before timer refresh GET. Stage 1 already supplied that timer ordering;
no second timer product fix was needed. Server deadlines remain strict: offline
expiry preserves the local unsent draft but cannot promise grading after deadline.

Test-only maintenance, separate from product defects:

- The Firebase 0005 fixture already contained the modern schema and replayed later
  Gateway DDL after retagging, causing duplicate-table errors. It now tests the
  missing additive 0006 migration explicitly, retaining learner/data assertions.
  Fresh full-head and incremental 0017 upgrades are tested separately; no skip added.
- Reading start-button locators were stale. The existing real HTTP lifecycle now
  additionally asserts AI Explain and saved reopen with exact provider counts.
- Listening assertions now wait for asynchronous native audio playback, and assert
  the actual one-POST recovery contract after the first Submit committed but its
  response was lost; submitted state and the final answer are explicitly checked.
- Listening's isolated auth stub includes the existing `retrying` field. Two old
  build runners retry **once, unchanged in the same sandbox**, only for Next's
  explicit `SecurityFatalError` / `Retry the same command` reminder. Other failures
  still fail. The dependency advisory remains a release gate below.

### Measured regression evidence

Ignored local artifacts: `work/stage3/stage4/` (logs, browser results and image
comparisons), plus existing `work/stage1/` validator/control fixtures. Failed first
runs remain beside successful retests; counts below distinguish suites and are
not summed as unique tests. Existing heavy backend runs on accepted Stage 3 were
reused where runtime code did not change; they were not mislabeled as fresh runs.

| Area | Actual result |
|---|---|
| Datasets | 72 Reading + 72 Listening exams / 5,760 questions checked; **69/69 open Reading 40/40**, **72/72 Listening 40/40 and Band 9**; 801 assets, zero reachability/scoring failures. All 73 Reading and 22 Listening repairs remain. Three closed Reading exams stay closed. |
| Browser answer controls | **141 exams / 5,640 real rendered controls** exercised with reference answers; matching/reusable options, grouped/unordered answers, limits, images/tables/diagrams included by existing validators. |
| Real PostgreSQL scoring | All **141 browser-entered exam answer sets** round-tripped through create/sync/reload/submit/results/review APIs; combined with Firebase regressions: **22 pytest passed**. |
| Reading full HTTP E2E | **6 Playwright passed**, Chromium + WebKit: start, input, autosave, refresh/resume, Submit, Results/Review/AI Explain, saved reopen, History; rapid 15/40-answer final snapshots and 422 recovery. Wrapper pytest **1 passed**. Two AI review attempts, **2 mock calls total; reopens 0 additional**. |
| Reading critical browser cases | **6 passed**, Chromium + WebKit: two-tab fencing/conflict preservation, offline timer expiry, logout cleanup and account isolation. |
| Listening lifecycle | **10 unique selected cases passed** across desktop Chromium/mobile WebKit, combining the 7 successful cases in `listening-lifecycle-final2.log` with 4 retests in `listening-failed-cases-retest.log` (one retested case was already passing). This was not a single green ten-case run. Playback, pause/seek, part switching, reload/resume, storage/network/conflict and lost-response Submit recovery checked. |
| Listening moments | **6 passed**: verified synthetic Play/Loop Moment, navigation and correct-answer non-AI replay. Real timestamps were not fabricated. |
| Real media sample | Existing Stage 1 MP3/M4A samples reused read-only; hashes checked, decode/seek/switch/resume passed, **4 Range requests**. No audio corpus download. |
| Writing browser | Fresh post-fix run passes desktop Chromium + mobile WebKit: save, word count, refresh, submit/retry/recovery, band/feedback/results/history, completed reopen and independent changed essay. **5 mock calls / 5 route calls; 0 live calls**. Reopens require no extra generation. Four criteria also explicitly rendered in both widths. |
| Writing contracts | **26 passed**, including HTTP 401/429/503, timeout/invalid result, reconciliation and retry behavior. Existing backend recovery tests cover stale pending, lease expiry, failed persistence, double/concurrent Submit, cooldown, old submitted essays and exhausted technical attempts. Groq-only numeric gate unchanged. |
| Cache fresh acceptance | **6 pytest passed**: exact errors, versions/languages, unanswered/invalid output, personal Writing, 50-request cases; additional matching **3 passed**. |
| AI/Translate contracts | Fresh **139 passed**: fallback/structured-output/truncation/privacy contracts and authenticated public contextual Translate reuse. CORRECT AI remains disabled; Listening provenance restrictions unchanged. |
| Authentication | Fresh **25 phase-B contracts passed**, Firebase/backend regressions above; expiry refresh, transient retry, logout/UID switch invalidate stale work. This is deterministic mocked auth, not live Firebase expiry validation. |
| Autosave/timer | Existing **25 controller failure-matrix scenarios passed**, plus actual-browser lease regression and delayed final-answer-before-GET regression. Unknown Submit responses reconcile committed state; offline/storage failure retains data and blocks unsafe Finish. |
| History/Progress | Fresh backend **7 passed**, including cross-module ownership/activity and consistency with results. Legacy test metadata does not enable Speaking or call an external model. |
| Backend broad regression | Accepted Stage 3 targeted run **375 passed, 1 optional browser skipped**, plus cache **170 passed** / signed HTTP **2 passed**, reused because backend runtime is unchanged. The optional Writing browser case was explicitly executed in Stage 4. Initial Firebase fixture failure is repaired and green, not hidden. |
| Static checks | TypeScript, full ESLint, targeted Ruff on changed Python tests, `git diff --check`: PASS. Existing Alembic/Pydantic warnings retained. |
| Builds | Next production build PASS; OpenNext Cloudflare Workers build PASS after explicit same-command security-reminder retries; existing Worker bundle verifier **40 JS assets PASS**. No upload or Cloudflare configuration change. |

Cache call counts measured again with existing fixtures (no cross-user personal
content, no fuzzy error matching):

| Scenario | Mock provider calls |
|---|---:|
| A first eligible error | 1 |
| A saved reopen | 0 additional |
| B identical eligible error | 0 additional |
| C different wrong answer | 1 additional, distinct explanation/key |
| Two eligible unanswered users | 1 total |
| Different language/content/answer key | 1 per distinct key; old review not returned |
| Independent matching, each of three tested examples, two users | 1 total per example |
| Same public Translate text/context/language, different user/attempt | 1 total |
| Same word in different sentence meanings | 2 total |
| Same Writing essay, two users; then changed essay | 2 + 1; saved reopens 0 |
| Invalid review | 1 attempted; 0 shared publications |
| 50 identical requests, trusted adapter, 35-second mock | **1; 0 errors** |
| 50 signed HTTP requests, 5.5-second mock, personal-only / two-user shared | **1 per scenario; 50/50 HTTP 200 each**, DB pool size 1 |

The accepted Stage 3 matrix of 1/5/10/20/50 requests with multiple delays remains
applicable; the slowest 50-request and both HTTP-50 cases were rerun here. These
are correctness/call-count measurements, not production hit rates or dollar savings.

### Frozen design comparison

Verified all 18 Stage 0 baseline screenshot hashes, then recaptured the same pages
and widths with matching fixtures. **16/18 bitwise identical**. Guest mobile Home
has 137 changed pixels over RGB delta 12 (**0.075%**) in the existing mascot
animation. Listening mobile exam differs only by maximum RGB delta 5 on a one-row
title antialiasing edge. No layout/color/font/navigation/style source changed.
Reading fixture alignment restored the original catalogue policy context; the
initial fixture-only extra Translate toolbar was not a product visual regression.
No cosmetic corrections were made. Writing editor/results and all Reading pairs
are pixel-identical; desktop/mobile browser behavior was separately checked.

### Release gates for Stage 5 — not performed here

1. **Dependency security decision before rollout.** The installed Next **16.4.3**
   emits a security reminder. Targeted current advisory metadata reports seven
   Moderate entries affecting this version, with patched **16.4.5**. See, for
   example, [response forwarding](https://github.com/advisories/GHSA-pc58-hwjq-p385)
   and [image optimization](https://github.com/advisories/GHSA-7qx7-33qx-rqx2).
   App code does not use the reported `use cache`/`unstable_cache` variants; API
   handlers use Node runtime and the app proxy buffers/allowlists upstream data.
   That is not a proof of safety for every OpenNext/platform path, particularly
   image optimization. Resolve applicability or perform an authorized patch with
   affected regression/build checks **before shipping**. Dependency upgrades were
   excluded from this targeted Stage 4; no advisory was silenced or called fixed.
2. **Real release artifacts/configuration.** Builds used dummy public Firebase
   values for isolated validation. Rebuild with intended public configuration;
   these local artifacts are not upload-ready. Existing variable families only:
   `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_FIREBASE_*`, backend `DATABASE_URL`,
   `APP_ENV`, existing Firebase auth settings, `WRITING_BRIDGE_SECRET`,
   `AI_REVIEW_PROFILE`, `INTERNAL_AI_GATEWAY_ENABLED`,
   `AI_INFERENCE_TICKET_ISSUANCE_ENABLED`, `AI_GATEWAY_*` signing/origin settings,
   `SHARED_AI_REVIEW_*`, `GROQ_API_KEY` and the existing Workers AI binding.
   No new environment variable or secret is required by Stage 4; values/flags
   and canary percentage were not changed. Retain existing cache/audio paths.
3. **Database/data compatibility.** Authorized release must account for production
   revision 0016 and locally proven additive 0017; coordinate backend/Worker
   protocol versions. Preserve old attempt snapshots and completed Writing
   assessments. Do not silently rescore historical attempts against repaired
   datasets or rewrite their keys; freeze and verify the accepted dataset revisions.
4. **Safety/recovery.** Use the existing `docs/ALUA_ROLLBACK.md`, pinned versions,
   fresh verified backup and separate Stage 5 release/rollback rehearsal. The
   Stage 0 unattended rollback limitation and original frontend source-parity
   uncertainty are not resolved by a local regression run. Production actions
   still require separate authorization; no Stage 5 action was taken here.

Known functional limitations that do not themselves invalidate this regression:
three Reading exams remain intentionally closed; real Listening timestamp/source
provenance coverage is still incomplete (verified synthetic moment tests do not
expand real eligibility); no live paid provider calibration or quota checks; no
live Firebase token-expiry test; no production cache-effectiveness measurement.
No content was opened/shared in violation of those gates.

Changed files in `63ff81a`: `web/src/features/reading/exam/draft-storage.ts` (sole
product change); existing scripts `check-exam-reliability.mjs`, `test-listening.mjs`,
`test-phase-c.mjs`; existing browser tests `listening.spec.ts`,
`reading-local-integration.spec.ts`; backend tests `test_firebase_auth.py`,
`test_reading_browser_integration.py`. This journal is the separate documentation
commit. Diff reviewed, credential-pattern check and manual review passed; ignored
local evidence is not committed. No new skip, secrets, temporary tracked files,
production access, infrastructure change, design change or Speaking change.


## Stage 5A — Production Release Preparation

**Verdict: STAGE 5A BLOCKED** by an external Cloudflare account prerequisite.
Technical release preparation below passes; the exact account notice is retained
only in private evidence/owner handoff, not published to this public repository.
No account/billing/security setting was changed. Stage 5B has not started.

### Preserved integration and actual production state

- Correct clean starting branch/worktree and HEAD `ba2de3a` verified; accepted
  baseline `90a1ba2`, merges `0546af3` / `5e762fa`, Stage 3 `7f8d31f`, Stage 4
  `63ff81a` and journal ancestry preserved. Original main and agent branches unchanged.
- `origin/main` remains `466d96c714c3806fad4ea50e7e7d1036b6724bc1`; it is an
  ancestor, with no newer commits to merge. At implementation `825fa8b`, integration
  is 14 commits ahead / 0 behind, 299 final changed paths. The subsequent journal
  commit changes only this document. The original local main stays `29b0222`.
- Oracle backend remains `/opt/alua/releases/ai-review-20261207`, active and healthy;
  direct systemd cwd/ExecStart, no active release symlink. 33 drop-in files / 30
  effective entries remain byte-identical to the preflight inspection.
- Current production source/data assets were hashed read-only, not assumed frozen:
  **2,941 app/alembic/scripts files** match the complete private previous-release
  snapshot. App/alembic match Stage 0; the missing runtime scripts in the Stage 0
  source archive were supplemented read-only into a new private snapshot directory.
  No new production hotfix was found to be overwritten or omitted. Production and
  candidate backend `pyproject.toml` / `uv.lock` are identical.
- DB remains **20261207_0016**; the candidate's single head is **20261222_0017**.
  Only read-only schema/aggregate queries were used against production. New live
  records have accumulated naturally; old Stage 3 zero-cache counts are not treated
  as current measurements. No user records, essays or answers are included here.
- Worker remains **e564b5aa-b584-4d06-9daa-fa91a71b98c1**, 100% traffic, retained and
  readable through the API/deployment history. Binding and compatibility metadata
  match the existing local configuration. Secrets were checked by name/availability,
  not printed; no live provider request was made.

### Minimal security patch and production configuration

- Installed/locked Next **16.4.3 → 16.4.5**, `eslint-config-next` aligned and pinned
  **16.4.5**; only related Next env/SWC/ESLint-plugin lock entries changed.
  OpenNext Cloudflare **1.20.15**, Wrangler **4.156.0**, React, package manager,
  architecture, AI providers/models and all other declared dependencies unchanged.
- The [official security release](https://nextjs.org/blog/november-2026-security-release)
  covers the seven advisories returned for 16.4.3, including
  [GHSA-pc58-hwjq-p385](https://github.com/advisories/GHSA-pc58-hwjq-p385).
  A fresh targeted npm advisory metadata request for **16.4.5** returns no entries.
  This is not a claim of a full dependency vulnerability audit. Installed adapter
  peer range includes 16.4.5; actual Next/OpenNext build and workerd tests pass.
- Six real public build values were isolated outside Git, verified byte-for-byte
  against currently served production JS. API is
  `https://alua-api.flora-flowers.kz/api/v1`, Firebase project `alua-6153b`.
  No server secret or Firebase Admin credential was copied into the frontend env.
- Production auth is enabled, Firebase credential file readable by the service;
  legacy/self-registration flags retained. CORS origin list remains empty: the
  browser uses the same-origin Worker proxy, which forwards server-to-server.
  Existing API/auth/proxy contracts pass; no CORS/configuration change needed.
- Runtime remains `SECURE_ENFORCED`, internal Gateway/tickets enabled, quota
  `observe`, shared read/write enabled and canary **5%**. Existing HMAC/bridge
  credentials are present, Worker secret bindings retained. No new runtime env
  variable is required; names/families remain those listed in Stage 4 above.
- Audio storage `/opt/alua/shared/listening/audio` is available to the service;
  read-only existing inventory checks report **288/288 parts across 72 exams**.
  Transcript manifests and shared cache paths exist; no audio was copied/changed.
  Speaking's existing production local-development gate is preserved; CORRECT AI
  remains off and Writing numeric assessment remains Groq-only.

### Actual checks and release artifacts

Local evidence is ignored under `work/stage3/stage5a/`. Sources now committed in
`825fa8b` are the ones used in these builds/tests; later changes are documentation
only. Identical heavy Stage 4 corpus/concurrency tests were not rerun unnecessarily.

| Check | Result |
|---|---|
| TypeScript / full ESLint / targeted Ruff / diff check | PASS |
| Next production build with real PUBLIC config | PASS, 16.4.5; no security-reminder retry needed |
| OpenNext Workers build | PASS, adapter 1.20.15; no upload/deploy |
| Existing bundle verifier | Original candidate **40 JS assets PASS**; with baseline static retention **70 JS assets PASS** |
| AI/Translate contracts | **139 passed** |
| Writing contracts | **26 passed** |
| Auth/contracts/pages, Chromium/WebKit/mobile | **38 passed** after stale locator repair |
| Workers transport / hydration / auth / proxy | **11 transport cases passed**, plus corrected guest/hydration page case **1 passed** separately; no false claim of one combined green run |
| Real isolated backend + browser wrappers | **3 pytest passed**; inner Reading **6**, Listening playback lifecycle **2** browser cases; Writing desktop/mobile both valid |
| Reading AI fixture | Two browser attempts: **2 mock calls**, saved reopens **0 additional** |
| Writing browser | **5 mock calls / 5 route calls; 0 live calls**, completed reopen cached |
| Release-helper safety tests | **2 passed**: reject server key in public env; reject static URL collision without overwriting newer bytes |
| Local old → candidate → old rehearsal | PASS on independent Python processes and one disposable PostgreSQL cluster; details below |

Initial failures were test/environment findings, not hidden patch regressions:
old Home heading / guest-login expectations predated the accepted frozen UI.
The two existing specs now assert the actual Home title, public catalogue and
protected attempt/result/review sign-in states, retaining URI/privacy checks.
No product/UI assertion was skipped and no design source changed. Rehearsal
setup initially lacked archived runtime scripts and synthetic audio; it now uses
complete checked old source and injected local silent media, with all production
audio/provenance gates unchanged. Failed setup logs are not reported as passing.

`python3 scripts/build-production-release.py --public-env <private-public.env>
--retain-static-from <private-baseline-edge-assets>` is the reproducible local-only
release command. See the exact invocation in `docs/ALUA_ROLLBACK.md`.
The helper enforces an explicit public allowlist and frozen install, then builds,
verifies and records public-config/package/lock/source/worker/asset fingerprints.
It rejects unknown/local API configuration and detected server-key patterns.
Four Firebase SDK localhost metadata/location fallbacks are reported explicitly;
there is **no configured localhost endpoint or test Firebase config**. The SDK
literals were not deceptively removed or called missing. Active client chunks
are checked separately from retained legacy static files.

Outside Git, **134/134 referenced/public static paths** were retrieved and hashed
for the active Worker; all **96 served public files** match the frozen local
public files. Baseline retention adds **38 checksum-verified hashed static paths**
to the candidate asset set without overwriting a URL collision. Old open pages can
therefore still fetch these baseline chunks after candidate deployment. The archive
is not advertised as a full independent Cloudflare asset-manifest export. The
retained immutable Cloudflare version remains the standard frontend rollback;
source-parity uncertainty no longer forces a rebuild for routine version rollback.

### Database and rollback readiness

`rehearse-application-rollback.py` takes the complete previous backend source;
it refuses non-disposable DB URLs for child phases, starts its own socket-only
cluster and creates synthetic data. Actual old source at 0016 creates the first
set of Reading/Listening/Writing attempts and completed Writing feedback. Candidate
health starts, then additive migration 0017 applies; candidate reads old data and
creates a second set/completed assessment. Old source then runs unchanged on
0017 and reads **both** sets. Essay/assessment JSON, immutable snapshots, owner
isolation, saved-review/progress storage sentinels, health, History and Progress
checks pass. One new Writing cost-ledger row survives code rollback. External
provider calls: **0**. No DB downgrade, reset or restore is used between phases.
Existing migration preservation tests from Stage 4 remain valid.

`docs/ALUA_ROLLBACK.md` now gives the bounded future sequence: fresh protected
backup, drift/health check, candidate copy, 0017 with bounded lock/statement timeout,
candidate smoke, one Alua-only final override, backend switch, frontend deploy,
smoke/monitoring and precise application/version rollback. The final override's
lexicographic ordering was checked against all current files; it resets ExecStart
and changes only cwd/executable. Removing only that new file restores the original
configuration. Original 33 files/env/shared directories are not edited. This is a
local application/schema rehearsal and a reviewed host procedure, **not a Linux
systemd or real Cloudflare switch rehearsal**. Those operational checks remain
part of the separately authorized Stage 5B. Old application behavior/limitations
can return after rollback, but newly saved user data is not replaced by an old dump.

Backup readiness: Stage 0's **27 checksums pass**, key is accessible, decryption
and `pg_restore --list` pass; previous full local restore evidence is preserved.
The actual newest server backup is `alua-20261224T233711Z.dump.age`, 66,309,263 bytes,
with matching recorded/actual SHA-256. A nonrotating fresh encrypted off-VM stream
command is prepared for immediately before Stage 5B migration. No backup deletion,
production restore or backup job/rotation was run. Full Cloudflare account/resource
loss is still a distinct disaster-recovery limitation; ordinary rollback relies
on retained versions/assets rather than claiming the Worker archive alone is complete.

### GitHub publication and final boundary

Read-only GitHub checks: **0 workflows, 0 webhooks, 0 environments**; default main
unchanged. Builds API access returned 403, so that did not prove disconnection.
An already-authorized Chrome Cloudflare session independently showed **no Git
repository connected**: Overview offered connection and Settings/Builds showed
GitHub/GitLab/Origin connection buttons, no repository/branch configuration.
No settings were edited. This resolved the trigger uncertainty before push.

Reviewed all 299 final paths relative to origin/main and reachable new blob
versions, including retained historical versions, for credential patterns, dumps,
credentials, user exports, generated builds/caches and temporary files. Binary
changes are the accepted design/UX regression evidence, not runtime dumps/builds.
A second read-only comparison checked text against **actual runtime secret
families and Firebase Admin private key on the VM**: no match; secret values
never left the VM. Private financial/account details, env values and backup/media
archives are excluded from Git. Stage 5A adds no new production user data.

Implementation commit **825fa8bc2edc9cd82157bf3772e3717118f79c1b** was pushed with
`git push -u origin integration/alua-stabilization`, followed by `git fetch origin`:
local and remote SHA matched exactly. This following journal commit is published
to the same branch and its final SHA is provided in the completion response
(a commit cannot include its own SHA). No force push, main push/merge or PR action.

Remaining release blocker: the owner must resolve the private Cloudflare account
prerequisite before production deployment. No security/model/design/Speaking
upgrade, canary expansion, infrastructure change, production migration, restart,
service switch, Worker upload/deploy, paid AI call or Stage 5B action occurred.

## Stage 5B — production deployment completed (2026-12-26, Asia/Almaty)

**STAGE 5B COMPLETE — PRODUCTION DEPLOYED AND VERIFIED.**
Application SHA: **1be5cb499c2a82ca9ae469100f99a14447ef796c**. No application
source, dependencies, models, routing or design changed during deployment.
The owner explicitly confirmed the Cloudflare account prerequisite resolved;
Billing API was not retried, no payment/subscription settings were changed,
and the actual Worker upload and deployment were accepted.

### LIVE VERIFIED

- Preflight found no new production hotfix/source/config drift. The pinned release
  and remote integration SHA matched, and origin/main had no independent changes.
- A fresh consistent PostgreSQL custom-format dump was encrypted with the existing
  age mechanism and streamed off Oracle into protected local storage:
  `~/Backups/Alua/stage5b-20261225T202533Z/`. DB archive SHA-256:
  `cdbbd0e8c08774f48b95da65b9804bb139e79e5aa12f1e8cce4ae5374db6e02a`.
  Encrypted configuration archive SHA-256:
  `f16537614510d499c8b5f21d90a685f21e397a990bae3cb7ec5ac7e0c475417c`.
  Checksums and complete authenticated decryption passed; old backups were retained.
- Backend changed from `/opt/alua/releases/ai-review-20261207` to the separate
  `/opt/alua/releases/alua-stabilization-1be5cb499c2a`. All 3065 pinned backend
  source files matched. Candidate smoke on loopback 18011 passed before switching.
  Only the Alua service was restarted; restart-to-health was 2.832 seconds.
  Effective cwd/executable are the candidate, and 24 runtime variables were preserved.
  Existing original unit/33 directory files, shared storage/audio and old releases
  were retained. The unrelated existing 8011 service was not modified.
- One Alembic head; bounded migration `20261207_0016` → `20261222_0017` succeeded.
  No lock wait, data deletion, mass recalculation or limit reset was performed.
- Worker changed from `e564b5aa-b584-4d06-9daa-fa91a71b98c1` to
  **`4db8b5fb-435d-419b-9257-0e0369e16c49`**, **100% frontend traffic**.
  Upload preceded activation; 14 bindings/secrets matched, 38 baseline hashed asset
  paths were retained. An atomic switch avoided mixed HTML/asset versions without
  affinity routing. Shared AI canary stayed **5%**, independently of frontend traffic.
- Public production smoke: Chromium desktop and WebKit mobile, seven pages each;
  14 visits, zero browser exceptions/HTTP 5xx observations, no horizontal overflow.
- With explicit owner permission, an isolated browser used the owner's existing
  Firebase identity for **three fresh QA attempts only**. Real Firebase custom-token
  sign-in, session restoration, forced token refresh, logout and re-login passed.
  Interactive password/Google popup entry was not exercised. No QA identity was
  created and no old learner work was edited.
- Reading catalogue: 72 total, 69 open; three closed exams stayed closed. New QA
  Reading: real UI autosave, refresh/resume, Submit, Results, read-only Review and
  History passed, **40/40, Band 9**. Corrected exam detail and task image loading checked.
- Listening: 72 exams, 288/288 available audio parts. New QA Listening: actual audio
  playback, pause, seek, refresh/resume, part switch, Submit and Review passed,
  **40/40, Band 9**. No timestamp/provenance gate was relaxed.
- Writing: new synthetic QA essay autosaved, survived refresh, submitted and reopened
  unchanged; recovery reported retryable. Its automatic assessment request was
  blocked **before dispatch**, so no new numerical score or live inference is claimed.
- Existing personal Listening review fetched twice: `cached=true`, identical saved
  response, **0 new provider calls**. Missing private attempt returns 404;
  unauthenticated protected routes return 401. No new LLM/Translate/assessment calls.
- Immediately before/after migration, user-facing aggregate counts were unchanged.
  After QA: profiles **1679**, Reading **1054** (was1053), Listening **1257** (was1256),
  Writing **392** (was391), saved reviews **952**, completed Writing assessments **33**,
  progress rows **1**, shared reviews/jobs **2/2**. Increases are exactly the three QA
  attempts; counts do not claim a byte-for-byte audit of every learner row.
- Key live Reading/Listening catalogues, Reading workspace and Writing Editor were
  visually compared with the preserved design baseline. No unsolicited design
  regression observed; task/text/answer/scroll/completion state differences are expected.
  This was selective production smoke, not a fresh 18-screen pixel-equality claim.
- Monitoring sampled production for **600 seconds**, 21:02:23–21:12:23 UTC, after full
  activation confirmed at21:01:29 UTC. Health/home were200; protected proxy401 expected.
  Backend restarts0, journal priority errors0, unhandled/database errors0; memory
  approximately140MB during that window, later173MB; final DB connections1active/2idle.
  Cloudflare analytics 21:01:29–21:21:23 UTC: **752 requests, 0 Worker runtime errors**;
  statuses include success/clientDisconnected. Runtime error counts are not a complete
  account-wide HTTP5xx metric. No production load test was run.
- Old backend/venv, original config and previous immutable Worker remain available;
  rollback was not needed. Schema0017 is retained for code rollback; no stale dump
  replacement is the normal recovery path. Exact commands/state are in ALUA_ROLLBACK.md.

### LOCALLY VERIFIED / limits

The fresh production archive additionally passed `pg_restore --list` and a full
restore into a disposable socket-only PostgreSQL cluster, with revision0016 and
all six checked aggregate counts matching. Stage5A production-build fingerprints
matched the pinned release, including the production public configuration, so the
same verified artifact was uploaded. Stage0–4 regression and Stage5A old/candidate/old
schema rehearsal evidence remain valid; identical heavy suites were not rerun.

**NOT VERIFIED live:** new provider inference, new Writing Band/criteria generation,
new Smart Translate generation, cross-user shared-cache hits and a second account
isolation flow. Free quota without paid-overage risk was not confirmed; no mock
success is presented as live inference. Local acceptance tests cover these contracts.
Historical Listening timestamp/provenance and incomplete-source restrictions remain.
No critical regression or release blocker was observed in the verified scope.

GitHub finalization fast-forwarded remote main to the exact application SHA above,
with annotated tag `release/alua-stabilization-20261226` pointing to that SHA.
Remote main and the peeled tag target were verified after push.
The integration branch receives this subsequent documentation-only record;
production artifacts and main stay pinned to the actual deployed application.
GitHub workflows/hooks/environments were rechecked:0/0/0; Stage5A's independent
Cloudflare UI check found no connected Git repository. The original dirty main
worktree and its local branch ref are intentionally untouched. No force push,
model/orchestrator upgrade, Speaking change, DNS change or further stage was started.
