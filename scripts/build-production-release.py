#!/usr/bin/env python3
"""Build locally with an explicit public-only configuration; never upload/deploy."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = {
    'NEXT_PUBLIC_API_BASE_URL', 'NEXT_PUBLIC_FIREBASE_API_KEY',
    'NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN', 'NEXT_PUBLIC_FIREBASE_PROJECT_ID',
    'NEXT_PUBLIC_FIREBASE_APP_ID', 'NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-env', type=Path, required=True)
    parser.add_argument('--retain-static-from', type=Path, help='Verified baseline edge archive; keep old hashed chunks for open pages')
    parser.add_argument('--verify-only', action='store_true', help='Verify an already built local artifact')
    args = parser.parse_args()
    config = {}
    for line in args.public_env.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        name, value = line.split('=', 1)
        if name not in PUBLIC or not value or value != value.strip():
            raise SystemExit('Only six explicit nonempty production PUBLIC settings are allowed')
        if name in config:
            raise SystemExit('Duplicate public configuration key')
        config[name] = value
    if set(config) != PUBLIC:
        raise SystemExit('Incomplete public configuration')
    if config['NEXT_PUBLIC_API_BASE_URL'] != 'https://alua-api.flora-flowers.kz/api/v1':
        raise SystemExit('Unexpected production API origin')
    if config['NEXT_PUBLIC_FIREBASE_PROJECT_ID'] != 'alua-6153b' or config[
        'NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN'
    ] != 'alua-6153b.firebaseapp.com':
        raise SystemExit('Unexpected production Firebase project')
    env = {k: v for k, v in os.environ.items() if not k.startswith('NEXT_PUBLIC_')}
    env.update(config, WRANGLER_SEND_METRICS='false', NEXT_TELEMETRY_DISABLED='1')
    # Do not inherit provider/server credentials into a frontend build process.
    for name in list(env):
        if name.endswith(('_SECRET', '_TOKEN', '_KEY', '_KEYS')) and name not in PUBLIC:
            env.pop(name)
    web = ROOT / 'web'
    for command in [
        ['pnpm', 'install', '--frozen-lockfile'],
        ['pnpm', 'run', 'build'],
        ['pnpm', 'run', 'build:workers'],
        ['pnpm', 'run', 'verify:workers-bundle'],
    ]:
        if not args.verify_only:
            subprocess.run(command, cwd=web, env=env, check=True)
    assets = web / '.open-next/assets'
    # Validate active client chunks; retained baseline chunks are inventoried separately.
    js = [p for p in assets.rglob('*.js') if (web / '.next' / p.relative_to(assets).relative_to('_next')).is_file()]
    retained = []
    if args.retain_static_from:
        archive = args.retain_static_from.resolve()
        inventory = json.loads((archive / 'manifest.json').read_text())
        if inventory.get('worker_version') != 'e564b5aa-b584-4d06-9daa-fa91a71b98c1':
            raise SystemExit('Unexpected rollback baseline; refresh reviewed release plan')
        for item in inventory['assets']:
            if not item['retrieved'] or not item['path'].startswith('/_next/static/'):
                continue
            relative = Path(item['path'].lstrip('/'))
            if '..' in relative.parts:
                raise SystemExit('Invalid archive asset path')
            source, target = archive / relative, assets / relative
            if hashlib.sha256(source.read_bytes()).hexdigest() != item['sha256']:
                raise SystemExit('Baseline asset checksum mismatch')
            if target.exists() and target.read_bytes() != source.read_bytes():
                raise SystemExit('Static URL collision; never overwrite newer bytes')
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copyfile(source, target)
            retained.append(str(relative))
    text = '\n'.join(p.read_text() for p in js)
    for value in config.values():
        if value not in text:
            raise SystemExit('A configured public value is missing from client assets')
    prohibited = [
        rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY',
        rb'\b(?:sk-|gsk_)[A-Za-z0-9_-]{30,}',
        rb'\bgh[pousr]_[A-Za-z0-9]{30,}',
    ]
    if any(re.search(pattern, text.encode()) for pattern in prohibited):
        raise SystemExit('Possible server credential in client assets')
    # Literal Firebase credential metadata and browser-location fallbacks are not
    # configured network endpoints. Keep this pinned-SDK allowlist narrow and visible.
    placeholders = [
        'requestUri:"http://localhost",returnSecureToken:!0',
        'R()?S():"http://localhost"',
        't=t||"http://localhost",l.scrollbars="yes"',
    ]
    placeholder_count = sum(text.count(value) for value in placeholders)
    network_text = text
    for value in placeholders:
        network_text = network_text.replace(value, '<Firebase SDK metadata/location fallback>')
    local_urls = sorted(set(re.findall(r'https?://(?:localhost|127\.0\.0\.1)(?::\d+)?[^\s"\x27<>`]*', network_text)))
    manifest = {
        'verification_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'src_tree': subprocess.check_output(['git', 'rev-parse', 'HEAD:web/src'], cwd=ROOT, text=True).strip(),
        'package_sha256': hashlib.sha256((web / 'package.json').read_bytes()).hexdigest(),
        'lockfile_sha256': hashlib.sha256((web / 'pnpm-lock.yaml').read_bytes()).hexdigest(),
        'worker_sha256': hashlib.sha256((web / '.open-next/worker.js').read_bytes()).hexdigest(),
        'next': json.loads((web / 'node_modules/next/package.json').read_text())['version'],
        'public_config_sha256': hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
        'assets': {str(p.relative_to(assets)): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in assets.rglob('*') if p.is_file()},
        'retained_baseline_static_paths': retained,
        'client_js_count': len(js),
        'local_network_url_literals': local_urls,
        'firebase_oauth_metadata_placeholder_count': placeholder_count,
        'server_credential_pattern_check': 'pass',
    }
    output = ROOT / 'work/stage3/stage5a/release-build.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'client_js_count': len(js), 'local_network_url_literals': local_urls,
        'firebase_oauth_metadata_placeholder_count': placeholder_count,
                      'manifest': str(output)}))
    if local_urls:
        raise SystemExit('Local URL literals require review before release')


if __name__ == '__main__':
    main()
