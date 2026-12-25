# Alua release / rollback — verified preparation (2026-12-26, Asia/Almaty)

Status: **Stage 5B deployed and smoke-tested on 2026-12-26 (Asia/Almaty).**
The owner confirmed the Cloudflare account prerequisite was resolved; upload/deployment succeeded.
See the Stage 5B operational record at the end for active versions and rollback targets.
The original Stage 0 full-configuration recovery procedure is retained below as disaster recovery.
For this release, use the narrower Stage 5A procedure at the end; never run the old rollback script.
The Stage 0/5A sections below are historical preparation; Stage 5B performed the
authorized migration, Alua service switch and Worker deployment. No rollback was needed.
Existing `deploy/stage1/rollback-safe.sh` must not be used: its October release is
not this baseline and later drop-ins override its `20-stage1-release.conf`.

## Previous production versions — retained rollback targets

- Oracle `oracle-alua`: `/opt/alua/releases/ai-review-20261207`.
- `alua-api.service`: direct WorkingDirectory/ExecStart to that release; no active symlink.
  Python: `.venv/bin/python -B -m uvicorn app.main:app --host 127.0.0.1 --port 8010
  --proxy-headers --forwarded-allow-ips=127.0.0.1 --no-access-log`.
- PostgreSQL 17.11, database `alua`, Alembic **20261207_0016**.
- Cloudflare `alua-ielts`: **e564b5aa-b584-4d06-9daa-fa91a71b98c1**, 100% traffic;
  deployment `7374a712-8bdd-4121-9bcd-381663ad536c` (2026-12-07 11:23:29 UTC).
- Local code checkpoint: 8d3ee399a0f14101c328e2b21d34c17cbfc44531; Oracle source checkpoint: 56dc8f6a321dd6f3a23f0f6cdd3c0ed0bc6476b6,
  under `snapshots/oracle-ai-review-20261207/backend/` (not the top-level backend).

## Before an approved rollback

1. Obtain explicit authorization for the concrete production-changing commands.
   These instructions are a future procedure, not permission to execute it.
2. Preserve failed release/configuration and obtain a new encrypted DB backup.
   Record current Worker traffic split, database revision and service configuration.
3. Verify target release files, `.venv`, package inventory and dependency paths.
   Compare with the preserved source/config inventories; do not rebuild from `origin/main`.
4. Check schema compatibility with the failed release's migrations. No automatic
   `alembic downgrade`, database replacement or data restore is part of rollback.
5. Ensure the Worker version is still deployable and its bindings, secrets and static
   asset references remain usable. Version metadata does not prove those dependencies
   can be recovered after deletion. Current edge assets are not separately archived.

## Backend recovery order (manual, not executed)

1. Keep the existing baseline release intact. Restore missing source from the Oracle
   checkpoint only into a new release directory. Reconstruct `.venv` using `uv.lock`
   and the captured installed package inventory if necessary; validate it locally first.
2. The protected configuration archive is
   `~/Backups/Alua/stage0-20261222/production-config.tar.gz.age`.
   Decrypt with `~/.config/alua-backup/stage0-20261222.agekey` into a private directory
   (`umask 077`), outside Git. Verify the archive/checksums before secure transfer.
   Do not copy secrets into tickets, chat, logs or repository files.
3. Preserve the future unit and **entire** future drop-in directory under a unique
   backup name outside the active `.service.d` directory. Restore the captured
   `alua-api.service` and complete baseline `.service.d` set from the archive.
   Adding another `20-*.conf` or changing a nonexistent `current` symlink is insufficient.
   There are 33 files on disk; only 30 `.conf` drop-ins appear in systemd DropInPaths.
4. Review environment dependencies before restoring any env file: `/etc/alua/alua.env`,
   `runtime-limits.env`, `firebase-auth.env`, `ai-gateway.env`, and
   `/opt/alua/shared/writing-bridge.env`. Keep valid credentials; do not blindly restore
   revoked keys. Preserve `/opt/alua/shared/listening/audio`, AI-cache paths and
   Firebase credential files. Their paths/names are in the private inventory/archive.
5. With approval, run `sudo systemctl daemon-reload`, then inspect
   `systemctl show alua-api.service -p WorkingDirectory -p ExecStart -p EnvironmentFiles -p DropInPaths`.
   Stop if anything still points at the failed release. Only then run
   `sudo systemctl restart alua-api.service`.
6. Check local `/api/v1/health`, then the public API and read-only authenticated routes.
   Do not run the old rollback script's bootstrap POST as a smoke test.

## Frontend recovery order (manual, not executed)

After backend compatibility is verified, use the retained deployed version rather
than rebuilding the unproven local frontend:

```sh
cd /Users/yeskendir/Projects/Alua/web
./node_modules/.bin/wrangler versions view e564b5aa-b584-4d06-9daa-fa91a71b98c1
# Production-changing command below requires separate explicit approval:
./node_modules/.bin/wrangler versions deploy e564b5aa-b584-4d06-9daa-fa91a71b98c1@100% --name alua-ielts
./node_modules/.bin/wrangler deployments status
```

Deployed `worker.js` + sourcemap are privately archived as
`cloudflare-worker-content.multipart` in the backup directory. They are build artifacts,
not committed source and not a complete substitute for retained Cloudflare versions/assets.
4/11 matching `.open-next` modules differ from local artifacts; original TS parity is unverified.
Do not change DNS, Firebase or runtime secrets as part of routine version rollback.

## Database and post-rollback checks

- Restore was proven **only locally** with PostgreSQL 17 and `--no-owner --no-privileges`.
  Encrypted globals are also saved, but role/privilege disaster recovery was not rehearsed.
- If future migrations are not backward compatible, code-only rollback is blocked.
  Prefer a reviewed forward repair. Restoring the Stage 0 dump loses subsequent writes;
  never restore it into production as a routine rollback.
- Verify service active state, expected process cwd, effective flags, schema revision,
  health, public frontend, auth navigation, Reading/Listening catalogs and saved results,
  Writing saved-result rendering. Use read-only fixtures/test account; no AI calls.
- Inspect error counts without exposing user content. Compare desktop/mobile with
  `docs/design-baseline/manifest.json`. Keep Speaking paused.
- Remove BLOCKED only after an isolated end-to-end deployment/rollback rehearsal and
  compatibility review. No restart rehearsal was authorized in Stage 0.


## Stage 5A — current evidence and bounded Stage 5B procedure

Read-only inspection on 2026-12-26 Asia/Almaty reverified the pinned backend,
Worker and DB versions above. MainPID was 1137768; health was OK. There are still
33 drop-in files / 30 effective `.conf` entries; no active release symlink.
The complete app/alembic/runtime-scripts snapshot (2,941 files) matches current
production bytes. The original Stage 0 archive omitted `backend/scripts`; its
read-only supplemental copy is stored outside Git at
`~/Backups/Alua/stage5a-20261226/production-runtime-scripts.tar.gz`.
The complete extracted rehearsal source is in that directory's `previous-backend`.
No old backup was modified. Production `pyproject.toml` and `uv.lock` match candidate.

Local PostgreSQL rehearsal:

```sh
PATH=/opt/homebrew/opt/postgresql@17/bin:$PATH backend/.venv/bin/python -B \
  scripts/rehearse-application-rollback.py \
  --previous-backend "$HOME/Backups/Alua/stage5a-20261226/previous-backend"
```

It creates its own socket-only cluster and synthetic users/data. Separate Python
processes run actual old source at 0016, candidate after additive 0017, then old
source again without downgrade or dump restore. Both generations of Reading /
Listening snapshots, essays/completed assessments, saved-review/progress storage
sentinels and ownership checks survive; new cost-accounting rows remain. Real
old/new app health, History and Progress routes pass; no external provider call.
This is application/schema rehearsal, not a Linux service restart or a real
Cloudflare traffic switch. Old Writing recovery limitations can return after code
rollback; completed results and new user data remain present.

### 1. Fresh protected backup, immediately before the authorized migration

**Future Stage 5B commands only.** Do not run the existing daily backup job for
this purpose: it rotates old archives. The following read-only stream creates a
new off-VM encrypted file, with no plaintext DB file and no old-backup deletion:

```sh
set -euo pipefail
umask 077
ALUA_BACKUP_DIR="$HOME/Backups/Alua/stage5b-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -m 700 "$ALUA_BACKUP_DIR"
ALUA_BACKUP_RECIPIENT="$(age-keygen -y "$HOME/.config/alua-backup/stage0-20261222.agekey")"
ssh -o BatchMode=yes oracle-alua \
  'sudo -n runuser -u postgres -- pg_dump -Fc --lock-wait-timeout=10s --dbname=alua' \
  | age -r "$ALUA_BACKUP_RECIPIENT" > "$ALUA_BACKUP_DIR/alua.dump.age.part"
age -d -i "$HOME/.config/alua-backup/stage0-20261222.agekey" \
  "$ALUA_BACKUP_DIR/alua.dump.age.part" | pg_restore --list > /dev/null
mv "$ALUA_BACKUP_DIR/alua.dump.age.part" "$ALUA_BACKUP_DIR/alua.dump.age"
shasum -a 256 "$ALUA_BACKUP_DIR/alua.dump.age" > "$ALUA_BACKUP_DIR/SHA256SUMS"
ssh -o BatchMode=yes oracle-alua \
  'sudo -n tar -cz /etc/systemd/system/alua-api.service /etc/systemd/system/alua-api.service.d /etc/alua /opt/alua/shared/writing-bridge.env' \
  | age -r "$ALUA_BACKUP_RECIPIENT" > "$ALUA_BACKUP_DIR/alua-config.tar.gz.age"
```

Verify decryption, a fresh isolated restore and required credentials/archive
coverage before migration. Keep the original configuration manifest privately;
never print environment-file contents or place the backup in Git. The latest
observed daily backup was `alua-20261224T233711Z.dump.age`, 66,309,263 bytes;
its actual SHA-256 matches the service status. Stage 0's 27 archive checksums,
decryption and pg_restore TOC passed again; its earlier full restore evidence is
preserved. No new production backup job or rotation was run in Stage 5A.

### 2. Prepare the immutable backend candidate, then migrate

Use the final reviewed integration SHA from the progress journal/remote check.
Candidate ID must be `alua-stabilization-<first-12-sha>` under `/opt/alua/releases`.
Recheck current health, revision 0016, old release hashes and effective systemd
configuration first; abort on drift. Keep existing release directories intact.
Use `git archive <SHA> backend` to create the backend-only source archive; extract
with `--strip-components=1` into a **new** candidate directory owned by `alua`.
Copy the current release's `.venv` into that directory (dependencies/locks were
verified identical); invoke its Python with `-B -m`, rather than copied console
script shebangs. Do not copy/delete/change `shared/audio` or AI cache directories.
Do not use an older production archive to overwrite accepted candidate sources.

To inherit the existing effective runtime environment without echoing credentials,
the approved migration invocation on Oracle is this root-run Python block (set
`ALUA_CANDIDATE` to the reviewed candidate path first):

```sh
sudo -n python3 - "$ALUA_CANDIDATE" <<'PYCODE'
import os, re, subprocess, sys
from pathlib import Path
candidate = Path(sys.argv[1])
assert re.fullmatch(r'/opt/alua/releases/alua-stabilization-[0-9a-f]{12}', str(candidate))
assert candidate.is_dir() and not candidate.is_symlink()
pid = subprocess.check_output(['systemctl','show','alua-api','--value','-p','MainPID'], text=True).strip()
assert os.readlink('/proc/'+pid+'/cwd') == '/opt/alua/releases/ai-review-20261207'
env = {k.decode():v.decode() for k,v in [p.split(b'=',1) for p in Path('/proc/'+pid+'/environ').read_bytes().split(b'\0') if b'=' in p]}
assert env.get('APP_ENV') == 'production'
env['PYTHONDONTWRITEBYTECODE'] = '1'
env['PGOPTIONS'] = (env.get('PGOPTIONS', '') + ' -c lock_timeout=5000 -c statement_timeout=60000').strip()
subprocess.run(['runuser','-u','alua','--preserve-environment','--',str(candidate/'.venv/bin/python'),'-B','-m','alembic','upgrade','20261222_0017'], cwd=candidate, env=env, check=True)
PYCODE
```

Set bounded migration `lock_timeout` / `statement_timeout` for the approved
session and check PostgreSQL locks first; do not wait indefinitely behind active
traffic. 0017 adds nullable retry metadata and a new indexed accounting table;
no essay rewrite, key replacement or historical backfill. Verify exactly one head
and revision 0017. The old backend remains operational on that schema. Start a
bounded candidate smoke process on **127.0.0.1:8011** using the same inherited env
and `-m uvicorn app.main:app`; verify health and unauthenticated protected APIs,
then stop only that child. No provider endpoint, bootstrap POST or paid AI call
belongs in a pre-switch smoke. A smoke failure stops the release.

### 3. Switch only Alua's backend; retain a one-file undo

Use a new drop-in, not an edit to any of the 33 existing files:
`/etc/systemd/system/alua-api.service.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-alua-stabilization.conf`.
Its filename was verified to sort after every current drop-in. Before writing,
assert it does not exist and recheck the baseline unit/drop-in hashes. Save the
new drop-in's digest outside the active `.d` directory. Contents:

```ini
[Service]
WorkingDirectory=/opt/alua/releases/alua-stabilization-<first-12-sha>
ExecStart=
ExecStart=/opt/alua/releases/alua-stabilization-<first-12-sha>/.venv/bin/python -B -m uvicorn app.main:app --host 127.0.0.1 --port 8010 --proxy-headers --forwarded-allow-ips=127.0.0.1 --no-access-log
```

Only after approval and successful `systemd-analyze verify alua-api.service`:

```sh
sudo -n systemctl daemon-reload
sudo -n systemctl show alua-api.service -p WorkingDirectory -p ExecStart -p EnvironmentFiles -p DropInPaths
# STOP unless cwd, executable, env references and last drop-in match the plan.
sudo -n systemctl restart alua-api.service
curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8010/api/v1/health
```

For backend rollback, verify that single added file still matches its recorded
digest, all original unit/drop-in hashes are intact, and the old release/.venv
exist. Then remove **only the added file** (future production-changing commands):

```sh
sudo -n rm -- /etc/systemd/system/alua-api.service.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-alua-stabilization.conf
sudo -n systemctl daemon-reload
sudo -n systemctl show alua-api.service -p WorkingDirectory -p ExecStart -p EnvironmentFiles -p DropInPaths
# STOP unless cwd and executable returned to ai-review-20261207.
sudo -n systemctl restart alua-api.service
curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8010/api/v1/health
```

No schema downgrade or DB dump restore. If other unit/env files changed, this
one-file undo is no longer sufficient: stop and use reviewed manual recovery,
not a blanket archive overwrite. Do not touch Flora, the mentor bot, Nginx,
other services, old releases or shared storage. Linux systemd switching is a
Stage 5B operational check; Stage 5A verified its ordering and documented
[drop-in/reset semantics](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html#ExecStart=).

### 4. Frontend build, deploy and exact version rollback

Reproducible **local build only**, already executed with verified public settings:

```sh
python3 scripts/build-production-release.py \
  --public-env "$HOME/.config/alua-backup/stage5a-public.env" \
  --retain-static-from "$HOME/Backups/Alua/stage5a-20261226/edge-assets"
```

The helper freezes the lockfile, builds Next and OpenNext, runs the bundle verifier,
checks public values and fingerprints source/config/assets. The retention option
adds checksum-verified baseline hashed static files without overwriting collisions,
so already-open baseline pages can still fetch their chunks after deployment. It never uploads.
The env file contains only six public API/Firebase values, stored outside Git.
Client assets have no configured localhost/test API/Firebase values or detected
server credentials. Four Firebase SDK localhost metadata/location fallbacks are
explicitly reported, not confused with configured API endpoints or removed.

Before future deploy, recheck the active version and preserve both current and
candidate content-hashed static assets where necessary for already-open pages.
Do not replace a same-path/different-hash file silently. The current retained
version is deployable and includes ASSETS + AI + WORKER_SELF_REFERENCE and its
secret bindings. Current static references are archived outside Git in
`~/Backups/Alua/stage5a-20261226/edge-assets/`; this is a referenced/public-path
archive, not a full independent Cloudflare manifest export. Routine rollback
uses Cloudflare's retained immutable version, avoiding unproven source rebuilds.
[Cloudflare versions include code, static assets, bindings and compatibility settings](https://developers.cloudflare.com/workers/versions-and-deployments/).
Revalidate retention immediately before deploy; keep baseline within the most
recent 100 versions. No storage binding/resource is created/deleted in this release.

Future Stage 5B frontend deploy, from `web`, only after backend smoke and approval:
`pnpm run deploy:workers`. Existing `keep_vars: true`, `--keep-vars`, secret names,
ASSETS, AI, service binding and compatibility settings must be preserved. Capture
the resulting version/deployment IDs. Do not change canary, provider routing,
models, CORRECT AI, Writing Groq-only gate or Speaking's production denial.

Exact frontend rollback command, verified against the installed CLI (not executed):

```sh
cd /Users/yeskendir/Projects/Alua-worktrees/integration/web
WRANGLER_SEND_METRICS=false node node_modules/wrangler/bin/wrangler.js versions deploy \
  e564b5aa-b584-4d06-9daa-fa91a71b98c1@100% --name alua-ielts --yes
node node_modules/wrangler/bin/wrangler.js deployments status --name alua-ielts
```

A version rollback restores its asset set, not an external database. Old/new open
pages can still request chunks from the other version; validate retained static
URLs and recovery/reload behavior during Stage 5B. A full loss of Cloudflare's
version/asset retention is a separate disaster-recovery limitation; the archived
Worker bundle alone is not proof that every edge asset can be rebuilt.

### 5. Smoke and monitoring, after the separately authorized switch

Check old frontend/new backend compatibility before frontend deployment; then
login, a small Reading/Listening save/resume/submit flow, real media range/seek,
existing Writing results and History/Progress with an authorized test account.
New paid inference remains excluded unless separately authorized. Read aggregate
request errors, invalid generations, pending lease age and persistence failures;
use `scripts/ai-cache-metrics.py` for existing telemetry without exposing essays,
raw answers, tokens, prompts or responses. Roll back immediately on reproducible
data loss, auth/isolation breach, persistent 5xx or critical exam regression.
Do not claim success from health alone. No Stage 5B step was executed in Stage 5A.

## Stage 5B — actual operational record (2026-12-26, Asia/Almaty)

Active application SHA: `1be5cb499c2a82ca9ae469100f99a14447ef796c`.
Backend: `/opt/alua/releases/alua-stabilization-1be5cb499c2a`.
Worker: `4db8b5fb-435d-419b-9257-0e0369e16c49`, 100% frontend traffic.
Database: `20261222_0017`. Shared AI canary remains **5%**.

The approved switch used only the final 40-`z` Alua override documented above.
Its digest and all 33 previous directory-file hashes were rechecked after deployment;
the original unit, previous release and `.venv` remain intact. Recovery state is
`/var/backups/alua/stage5b-1be5cb499c2a/release-state.json` on Oracle. Read that
state and verify hashes immediately before using the one-file backend rollback.
The previous Worker version `e564b5aa-b584-4d06-9daa-fa91a71b98c1` was fetched
successfully again after deployment, and remains the exact frontend rollback target.
Use the documented `versions deploy <previous-version>@100%` command; retain
schema 0017. Never restore a stale dump over new learner data for ordinary rollback.

Fresh encrypted DB/config copies are outside Git under
`~/Backups/Alua/stage5b-20261225T202533Z/` (directory timestamp is UTC).
SHA256SUMS, authenticated decryption, `pg_restore --list` and a complete restore
into a disposable local PostgreSQL cluster passed. No previous backup was removed.
No production rollback or database restore was performed. The existing 8011
candidate service was left untouched; the temporary smoke candidate used 18011
and only its own process group was terminated. No other application was restarted.

The Stage 5A isolated old → candidate → old application rehearsal remains the
backward-compatibility evidence; production application rollback was not exercised.
Real deployment/smoke/monitoring results and remaining verification limits are
recorded in `ALUA_STABILIZATION_PROGRESS.md`.
