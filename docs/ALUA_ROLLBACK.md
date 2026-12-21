# Alua rollback — Stage 0 baseline (2026-12-22, Asia/Almaty)

Status: **BLOCKED for unattended rollback; manual recovery path documented.**
No rollback, restart, deployment, migration or configuration change was performed.
Existing `deploy/stage1/rollback-safe.sh` must not be used: its October release is
not this baseline and later drop-ins override its `20-stage1-release.conf`.

## Pinned working versions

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
