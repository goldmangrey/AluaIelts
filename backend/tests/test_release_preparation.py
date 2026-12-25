"""Safety boundaries for the local-only release builder; no cloud or build calls."""
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

import pytest


def builder():
    path = Path(__file__).resolve().parents[2] / 'scripts/build-production-release.py'
    spec = importlib.util.spec_from_file_location('release_builder', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_release_rejects_server_secret_in_public_env(tmp_path):
    module = builder()
    env = tmp_path / 'public.env'
    env.write_text('WRITING_BRIDGE_SECRET=synthetic-never-read\n')
    with patch('sys.argv', ['builder', '--public-env', str(env)]):
        with pytest.raises(SystemExit, match='Only six explicit'):
            module.main()


def test_static_retention_never_overwrites_newer_bytes(tmp_path):
    import hashlib

    module = builder()
    module.ROOT = tmp_path
    config = {key: 'public-fixture' for key in module.PUBLIC}
    config.update(NEXT_PUBLIC_API_BASE_URL='https://alua-api.flora-flowers.kz/api/v1',
                  NEXT_PUBLIC_FIREBASE_PROJECT_ID='alua-6153b',
                  NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN='alua-6153b.firebaseapp.com')
    env = tmp_path / 'public.env'
    env.write_text(''.join(key + '=' + value + '\n' for key, value in config.items()))
    relative = Path('_next/static/chunks/collision.js')
    target = tmp_path / 'web/.open-next/assets' / relative
    target.parent.mkdir(parents=True)
    target.write_bytes(b'newer-bytes')
    built = tmp_path / 'web/.next/static/chunks/collision.js'
    built.parent.mkdir(parents=True)
    built.write_bytes(b'newer-bytes')
    archive = tmp_path / 'baseline'
    source = archive / relative
    source.parent.mkdir(parents=True)
    source.write_bytes(b'older-bytes')
    (archive / 'manifest.json').write_text(json.dumps({
        'worker_version': 'e564b5aa-b584-4d06-9daa-fa91a71b98c1',
        'assets': [{'path': '/' + str(relative), 'retrieved': True,
                    'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}],
    }))
    with patch('sys.argv', ['builder', '--public-env', str(env), '--verify-only',
                            '--retain-static-from', str(archive)]):
        with pytest.raises(SystemExit, match='Static URL collision'):
            module.main()
    assert target.read_bytes() == b'newer-bytes'
