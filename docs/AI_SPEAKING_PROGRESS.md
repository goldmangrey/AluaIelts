# AI Speaking V1 (Lua) — Stage 1 Checkpoint

**Status:** `AI SPEAKING STAGE 1 CHECKPOINT SAVED — PAUSED`  
**Date:** 2026-12-21  
**Reason for pause:** Waiting for Google Cloud Billing / Cloud Text-to-Speech API activation and local test API keys (`GROQ_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_TTS_API_KEY`).

---

## 1. Зафиксированная архитектура V1 (Architecture Freeze V1)

- **Pipeline:** Browser Audio (`MediaRecorder` + local VAD) → FastAPI (`/api/v1/speaking/*`) → Groq STT (`whisper-large-v3-turbo`) → Deterministic Python Controller + Gemini Flash-Lite (`gemini-2.5-flash-lite`) → Google Cloud TTS (`Chirp 3 HD` / `Neural2` fallback) → Browser Audio Playback → Next Turn.
- **Session state:** In-memory inside single FastAPI process (`SpeakingEngine`), with TTL (`1800s`), turn cap (`25`), audio size cap (`10 MB`), and duplicate/in-flight turn protection. No PostgreSQL tables or Alembic migrations in Stage 1.
- **Routing:** Deterministic `intro_greeting_01` → `intro_fork_01` (`work` / `study` / `both` / `neither` / `ambiguous` with 1 `gentle_probe` retry) → `hometown_home` → `01_free_time_and_lifestyle` (via `entry_bridge`), respecting `skip_if_already_answered` (`occupation_status`, `job_or_major_title`, `location_city`, `free_time_activity`) and never repeating `question_id`s.
- **Fallback:** If Gemini is unconfigured, times out, returns invalid JSON, or returns an unknown `question_id`, the Python controller deterministically selects the top valid candidate.
- **TTS caching:** Local file cache outside git (`/tmp/alua-speaking-tts-cache`) keyed by SHA-256 of `(text, voice_name, audio_encoding, speaking_rate)`. Only static prompts (Mode A: `cached_question`) are cached; dynamic personalized reactions (Mode B: `reaction_plus_question`) are never cached cross-user.

---

## 2. Что реализовано и протестировано

### Реализовано
- **Пилотный датасет (28 вопросов):**
  - `data/speaking_v1/00_intro_work_study_hometown.json` (14 вопросов)
  - `data/speaking_v1/01_free_time_and_lifestyle.json` (14 вопросов + `entry_bridge`)
  - `data/speaking_v1/schemas/intro_scenario.schema.json`, `topic_ladder.schema.json`
  - `data/speaking_v1/audit_speaking_existing.md`, `pilot_content_review.md`, `PILOT_FINAL_REPORT.md`
  - Валидатор и тесты: `scripts/speaking/validate_speaking_v1.py`, `scripts/speaking/test_validate_speaking_v1.py`
- **Backend (`backend/app/modules/speaking/`):**
  - `providers.py`: Groq STT, Gemini Flash-Lite, Google Cloud TTS (API key + ADC с `x-goog-user-project`), 8 пресетов голосов Lua, расчёт стоимости и usage.
  - `engine.py`: загрузка 28 вопросов, маршрутизация, `skip_if_already_answered`, валидация Gemini, детерминированный fallback, TTL/лимиты/блокировки.
  - `router.py`: dev-only endpoints (`POST /sessions`, `POST /sessions/{id}/turn`, `POST /sessions/{id}/finish`, `GET /voices`, `POST /voices/preview`).
  - Конфигурация: `backend/app/core/config.py`, `backend/app/api.py`, `backend/.env.example`.
- **Frontend (`/speaking-lab`):**
  - `web/src/app/speaking-lab/page.tsx`: SVG-аватар Lua, облачко вопроса, индикатор микрофона, `Play`/`Done`/`Repeat`/`Stop`, выбор голоса + preview, переключатель режимов A/B, debug-панель (15 метрик).
  - `web/src/features/speaking-lab/use-speaking.ts`: кросс-браузерный подбор MIME (`webm/opus`, `mp4`, `aac`, `ogg`), VAD (`2.5s` normal, `5s` long answer, `20s` prep allowance, `150s` max), корректный `Stop` с освобождением `MediaStream` и отменой `fetch`.
  - `web/src/app/api/speaking-lab/[...path]/route.ts`: dev-only proxy на `127.0.0.1:8000`.
  - `web/next.config.ts`: `Permissions-Policy: microphone=(self)` только для `/speaking-lab`.

### Протестировано
- `backend/tests/test_speaking_v1_prototype.py`: **15 passed** (на mocks: загрузка 28 вопросов, intro routing, `work/study/both/neither`, `skip_if_already_answered`, no repeated questions, invalid Gemini JSON, unknown `question_id`, empty transcript, provider timeouts, duplicate turn protection, stop/finish, session expiration).
- `scripts/speaking/test_validate_speaking_v1.py`: **9 passed** (валидатор пилотного датасета).
- Статические проверки: `ruff check`, `mypy`, `tsc --noEmit`, `eslint --max-warnings=0` — **0 ошибок**.
- Локальная HTTP-проверка: `GET /speaking-lab` (`200`), `GET /api/speaking-lab/voices` (`200`), `POST /api/speaking-lab/sessions` (`200`, без TTS-аудио из-за отключённого Cloud TTS API).

---

## 3. Что ещё не проверено на реальных API

- **Groq STT (`whisper-large-v3-turbo`):** реальная транскрипция, timestamps, latency и usage.
- **Gemini (`gemini-2.5-flash-lite`):** реальный `generateContent` JSON-выбор `next_question_id`, реакции, токены и latency (без fallback).
- **Google Cloud TTS (`Chirp 3 HD`):** синтез речи, сравнение ≥4 женских голосов (`en-GB` / `en-US`), проверка кэша, реальная задержка.
- **Сквозной голосовой прогон:** 5+5 ходов в режимах A и B, Playwright с имитацией микрофона, ручной тест на Mac Chrome и iPhone Safari (через локальный HTTPS-туннель).

---

## 4. Необходимые credentials (значения не хранятся в Git)

В `backend/.env` (не коммитится) требуются:
- `GROQ_API_KEY`
- `GEMINI_API_KEY`
- `GOOGLE_TTS_API_KEY` *(или активный Google Cloud Billing + включённый `texttospeech.googleapis.com` для ADC с `GOOGLE_TTS_USE_ADC=true`)*

---

## 5. Команды локального запуска

```bash
# Backend (port 8000)
cd backend && PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend (port 3000)
cd web && ./node_modules/.bin/next dev -p 3000 -H 0.0.0.0

# Tests & static checks
cd backend && PYTHONPATH=. .venv/bin/pytest -q tests/test_speaking_v1_prototype.py
cd backend && .venv/bin/pytest -q ../scripts/speaking/test_validate_speaking_v1.py
cd backend && .venv/bin/ruff check app/modules/speaking tests/test_speaking_v1_prototype.py
cd backend && .venv/bin/mypy app/modules/speaking tests/test_speaking_v1_prototype.py --ignore-missing-imports
cd web && ./node_modules/.bin/tsc --noEmit && ./node_modules/.bin/eslint src/app/speaking-lab/page.tsx src/features/speaking-lab/use-speaking.ts src/app/api/speaking-lab/\[...path\]/route.ts next.config.ts --max-warnings=0
```

Открыть в браузере: `http://localhost:3000/speaking-lab`

---

## 6. С какого шага продолжать разработку

1. Подключить Google Cloud Billing и включить `texttospeech.googleapis.com` (или добавить `GOOGLE_TTS_API_KEY`), а также добавить тестовые `GROQ_API_KEY` и `GEMINI_API_KEY` в `backend/.env`.
2. Выполнить smoke-тесты Groq, Gemini и Google TTS (сравнить голоса `en-GB-Chirp3-HD-*` / `en-US-Chirp3-HD-*` и проверить локальный кэш).
3. Провести сквозной прогон (5+5 ходов в режимах A и B) и Playwright-тест с имитацией микрофона.
4. Провести ручной голосовой тест на Mac и iPhone Safari (через HTTPS-туннель) и зафиксировать реальные задержки/стоимость.

---

## 7. Оставшийся roadmap до production

- **Stage 1 (текущий):** реальные API smoke-тесты, сравнение голосов, ручной диалог и настройка VAD.
- **Stage 2:** расширение датасета тематических лестниц, предгенерация статического TTS-кэша (R2/CDN).
- **Stage 3:** персистентность сессий, Learning Profile, IELTS Assessment / Band estimation, интеграция с auth, биллингом и AI Gateway.
