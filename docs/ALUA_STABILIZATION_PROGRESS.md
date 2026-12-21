# Alua stabilization progress

Updated: **2026-12-22, Asia/Almaty**. Stage 0 only; no product fixes begun.

## Approved roadmap

| Stage | Status | Scope | Completed work | Remaining work | Validation | Commit hash | Blockers |
|---|---|---|---|---|---|---|---|
| 0 — Production Safety | COMPLETE WITH LIMITATIONS | Preserve code, DB, rollback and design; isolate development | Local + Oracle checkpoints, encrypted off-VM backup/full local restore, 18 screenshots, rollback guide, two worktrees | Release rehearsal; exact frontend source parity; full local audio provision if needed | See evidence below | `8d3ee399a0f14101c328e2b21d34c17cbfc44531` product; `56dc8f6a321dd6f3a23f0f6cdd3c0ed0bc6476b6` Oracle; final baseline tag `safety/stage0-ready-20261222` | Unattended rollback blocked; no full frontend disaster-recovery rehearsal |
| 1 — Reading & Listening Quality | NOT STARTED | Datasets, scoring, assets, automated validators | Stage 0 baseline prepared | Implement and validate audit-confirmed fixes | Existing independent audit; future targeted tests | — | Local full audio corpus not provisioned; Oracle source available read-only |
| 2 — Writing Reliability | NOT STARTED | Assessment, Band Score, retries, pending recovery, validation | Stage 0 baseline prepared | Implement and validate fixes | Existing audit + future synthetic fixtures/calibration without unauthorized AI calls | — | AI calls require later explicit budget authorization |
| 3 — AI Gateway & Cache Optimization | NOT STARTED | Gateway reliability, safe reuse and cache efficiency | Current implementation preserved | Optimize after correctness fixes | Future contract/concurrency/cache validation | — | Depends on Stages 1–2 |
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
