#!/usr/bin/env python3
"""Run current production source -> candidate -> old source on disposable PostgreSQL.

Requires a read-only extracted production checkpoint; never uses production data.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def phase(name, source, state_path):
    # Each phase is a different Python process: no old/new module cache contamination.
    sys.path.insert(0, str(ROOT / 'backend/tests'))
    sys.path.insert(0, str(source))
    from alembic import command
    from alembic.config import Config
    from app.db.database import get_database
    from app.main import create_app
    from app.modules.writing.catalog import import_tasks
    from fastapi.testclient import TestClient
    from sqlalchemy import text
    from test_household_bootstrap import bootstrap, headers
    from test_writing import ESSAY, assessment, create, signed

    cfg = Config(str(source / 'alembic.ini'))
    cfg.set_main_option('script_location', str(source / 'alembic'))
    db = get_database()
    if name == 'current':
        command.upgrade(cfg, 'head')
    elif name == 'candidate':
        with db.engine.connect() as connection:
            assert connection.execute(text('SELECT version_num FROM alembic_version')).scalar() == '20261207_0016'
        # Candidate can start against 0016 for /health; data routes wait for migration.
        with TestClient(create_app()) as client:
            assert client.get('/api/v1/health').status_code == 200
        command.upgrade(cfg, 'head')
    state = json.loads(state_path.read_text()) if state_path.exists() else {'records': []}
    with TestClient(create_app()) as client:
        assert client.get('/api/v1/health').status_code == 200
        if name == 'current':
            owner, _ = bootstrap(client, 'husband')
            other, _ = bootstrap(client, 'wife')
            state.update(owner=owner, other=other)
        h, foreign = headers(state['owner']), headers(state['other'])
        # Synthetic local audio only; production files/manifests are never edited.
        from app.modules.listening.catalog import ListeningCatalog
        from app.modules.listening.router import get_service
        from app.modules.listening.service import ListeningService
        audio = state_path.parent / 'fixture.mp3'
        if not audio.exists():
            subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'lavfi',
                            '-i', 'anullsrc=r=44100:cl=mono', '-t', '1',
                            '-c:a', 'libmp3lame', str(audio)], check=True)
        catalog = ListeningCatalog(audio_root=state_path.parent)
        for parts in catalog.audio.values():
            for item in parts.values():
                item.update(relative_path=audio.name, byte_size=audio.stat().st_size,
                            mime_type='audio/mpeg')
        service = ListeningService(db, catalog)
        client.app.dependency_overrides[get_service] = lambda: service
        import_tasks(db)
        from app.db.models import ProgressAnalyticsRow
        from app.modules.practice.models import SavedReviewRow
        for record in state['records']:
            with db.session() as session:
                assert session.get(SavedReviewRow, record['saved_review']).response == record['sentinel']
                assert session.get(ProgressAnalyticsRow, (state['owner']['profile']['uid'], record['progress_period'])).payload == record['sentinel']
            for module in ['reading', 'listening', 'writing']:
                response = client.get(record[module], headers=h)
                assert response.status_code == 200
                if module == 'writing':
                    assert response.json()['essay'] == ESSAY
                    assert response.json()['assessment'] == record['assessment']
                else:
                    assert response.json().get('exam') is not None
                    with db.engine.connect() as connection:
                        snapshot = connection.execute(text('SELECT snapshot FROM ' + module + '_attempts WHERE id=:id'), {'id': record[module].rsplit('/', 1)[1]}).scalar_one()
                    assert snapshot == record[module + '_snapshot']
                    assert response.json()['answers'] == record[module + '_answers']
                assert client.get(record[module], headers=foreign).status_code == 404
        if name in ['current', 'candidate']:
            record = {}
            from uuid import uuid4
            for module in ['reading', 'listening']:
                body = {'event_id': str(uuid4()), 'exam_id': 'cambridge-18-test-01'}
                if module == 'reading':
                    body.update(mode='passage_practice', selected_passage=1 if name == 'current' else 2)
                else:
                    body['reuse_active'] = False
                response = client.post('/api/v1/' + module + '/attempts', headers=h, json=body)
                assert response.status_code == 201, (module, response.status_code, response.json())
                data = response.json()
                record[module] = '/api/v1/' + module + '/attempts/' + data['id']
                with db.engine.connect() as connection:
                    record[module + '_snapshot'] = connection.execute(text('SELECT snapshot FROM ' + module + '_attempts WHERE id=:id'), {'id': data['id']}).scalar_one()
                record[module + '_answers'] = data['answers']
            a = create(client, h)
            path = '/api/v1/writing/attempts/' + a['id']
            assert client.put(path, headers=h, json={'expected_version': 0, 'essay': ESSAY}).status_code == 200
            assert client.post(path + '/submit', headers=h, json={'expected_version': 1}).status_code == 200
            claim = path + '/assessment/claim'
            response = client.post(claim, **signed(claim, h, {}))
            assert response.status_code == 200
            complete = path + '/assessment/complete'
            payload = {'lease': response.json()['lease'], 'review': assessment(), 'provider': 'groq', 'model': 'mock'}
            if name == 'candidate':
                payload['provider_calls'] = 1
            response = client.post(complete, **signed(complete, h, payload))
            assert response.status_code == 200, response.status_code
            record['writing'], record['assessment'] = path, response.json()['assessment']
            assert client.post(claim, **signed(claim, h, {})).json()['cached']
            from datetime import UTC, datetime
            record.update(saved_review=str(uuid4()), progress_period='release-probe-' + name,
                          sentinel={'synthetic_release_probe': name})
            with db.session() as session:
                session.add(SavedReviewRow(
                    id=record['saved_review'], owner=state['owner']['profile']['uid'],
                    module='reading', attempt_id=record['reading'].rsplit('/', 1)[1],
                    question_id='synthetic-storage-only', input_hash='0' * 64,
                    response=record['sentinel'], generation={'fixture': True},
                    created_at=datetime.now(UTC)))
                session.add(ProgressAnalyticsRow(
                    learner_id=state['owner']['profile']['uid'], period_key=record['progress_period'],
                    generated_at=datetime.now(UTC), payload=record['sentinel']))
            state['records'].append(record)
        for endpoint in ['/api/v1/practice/history', '/api/v1/progress']:
            assert client.get(endpoint, headers=h).status_code == 200
        with db.engine.connect() as connection:
            revision = connection.execute(text('SELECT version_num FROM alembic_version')).scalar()
            assert revision == ('20261207_0016' if name == 'current' else '20261222_0017')
            if name != 'current':
                assert connection.execute(text('SELECT count(*) FROM writing_assessment_runs')).scalar() == 1
        state_path.write_text(json.dumps(state))
        state_path.chmod(0o600)
    db.engine.dispose()
    print(json.dumps({'phase': name, 'revision': revision, 'attempt_sets': len(state['records']),
                      'external_provider_calls': 0, 'owner_isolation': 'pass', 'saved_reviews_and_progress': 'preserved'}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous-backend', type=Path, required=True)
    parser.add_argument('--phase', choices=['current', 'candidate', 'return'])
    parser.add_argument('--state', type=Path)
    args = parser.parse_args()
    previous = args.previous_backend.resolve()
    assert (previous / 'alembic/versions/20261207_0016_ai_budget_unreleased_index.py').is_file()
    assert not list((previous / 'alembic/versions').glob('*0017*'))
    if args.phase:
        if not os.environ.get('DATABASE_URL', '').startswith('postgresql+psycopg://alua_test@/postgres?host=/tmp/alua-pg-'):
            raise SystemExit('Rehearsal phases require the disposable socket-only fixture')
        phase(args.phase, ROOT / 'backend' if args.phase == 'candidate' else previous, args.state)
        return
    sys.path.insert(0, str(ROOT / 'backend/tests'))
    from test_household_bootstrap import postgres_url
    cluster = postgres_url.__wrapped__()
    url = next(cluster)
    try:
        with tempfile.TemporaryDirectory(prefix='alua-rollback-') as temp:
            state = Path(temp) / 'synthetic.json'
            env = {k: v for k, v in os.environ.items() if not any(
                token in k for token in ['API_KEY', 'GATEWAY_', 'FIREBASE_', 'DATABASE_URL'])}
            env.update(DATABASE_URL=url, APP_ENV='local', PYTHONDONTWRITEBYTECODE='1',
                       WRITING_BRIDGE_SECRET='w' * 64, OPENAI_API_KEY='',
                       OPENAI_EXERCISE_GENERATION_ENABLED='false',
                       OPENAI_PROGRESS_ANALYSIS_ENABLED='false')
            for name in ['current', 'candidate', 'return']:
                subprocess.run([sys.executable, '-B', __file__, '--previous-backend', str(previous),
                                '--phase', name, '--state', str(state)], env=env,
                               cwd=ROOT / 'backend', check=True, timeout=180)
    finally:
        cluster.close()


if __name__ == '__main__':
    main()
