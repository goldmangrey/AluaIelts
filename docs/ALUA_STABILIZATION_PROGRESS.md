# Alua stabilization progress

Updated: **2026-12-25, Asia/Almaty**. Stages 1–2 accepted and integrated; Stage 3 locally implemented. No deployment.

## Approved roadmap

| Stage | Status | Scope | Completed work | Remaining work | Validation | Commit hash | Blockers |
|---|---|---|---|---|---|---|---|
| 0 — Production Safety | COMPLETE WITH LIMITATIONS | Preserve code, DB, rollback and design; isolate development | Local + Oracle checkpoints, encrypted off-VM backup/full local restore, 18 screenshots, rollback guide, two worktrees | Release rehearsal; exact frontend source parity; full local audio provision if needed | See evidence below | `8d3ee399a0f14101c328e2b21d34c17cbfc44531` product; `56dc8f6a321dd6f3a23f0f6cdd3c0ed0bc6476b6` Oracle; final baseline tag `safety/stage0-ready-20261222` | Unattended rollback blocked; no full frontend disaster-recovery rehearsal |
| 1 — Reading & Listening Quality | ACCEPTED WITH LIMITATIONS | Datasets, scoring, assets, validators | 73 Reading failures and 22 Listening positions repaired; snapshots preserved | Source/provenance limitations in Stage 1 report | 5,760-question validator; targeted regression rerun after integration | `efec24336dd7`, report `a8302ccfd83b` | LS-004, LS-007 and three closed Reading exams remain gated |
| 2 — Writing Reliability | ACCEPTED WITH LIMITATIONS | Personal assessment, recovery, accounting | Lease recovery, bounded format repair, validation and migration 0017 preserved | Paid calibration/rollout excluded | Writing contracts + PostgreSQL regressions | `71e37eb`, report `a7c263f` | Groq-only numeric Band gate preserved; no live calibration |
| 3 — AI Gateway & Cache Optimization | COMPLETE WITH LIMITATIONS | Safe exact reuse, bounded concurrency, telemetry | Canary traffic explained; matching eligibility, Translate reuse, thread admission, truncation guard, metrics | Future production observation; no rollout | See Stage 3 evidence below | Integration merges `0546af3`, `5e762fa`; implementation `7f8d31f` | No paid inference; Worker log retention/provider availability not fully verified |
| 4 — Final Regression | NOT STARTED | Cross-module functional and visual checks | Design baseline preserved | Targeted regression and release compatibility checks | Future automated/manual checks | — | Depends on Stages 1–3 |
| 5 — Production Release | NOT STARTED | Reviewed deployment and recovery readiness | Rollback procedure documented | Approvals, rehearsal, backup and controlled release | Future production smoke checks | — | No deployment authorized; rollback currently blocked |

Stage 1 and Stage 2 will run **in parallel, in separate worktrees**, starting from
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
No Stage 4 activity or deployment is authorized by this completion.
