# STAGE 2 — Writing Reliability

22 декабря 2026. Ветка `fix/writing-reliability`, baseline `90a1ba2b987463e26f237d5ed2eb9c50cfa6fcbb`.
**STAGE 2 COMPLETE WITH LIMITATIONS** — локальная реализация, без rollout.
Commit реализации: `71e37eb3b105a0e42f25e0966bd7434854e68d55` (17 файлов). Отчёт сохранён отдельным локальным коммитом.

## Причины и исправления

- **WR-001:** GET возвращал `pending` независимо от срока lease. Теперь API рассчитывает фактическую доступность восстановления: lease действует 180 секунд; истёкший или отсутствующий timestamp означает recoverable `transport_error`. Results опрашивает сохранённое состояние, не запускает AI. Новый claim меняет lease; expired/stale completion отклоняется. Сохранённый успешный результат нельзя перезаписать поздней ошибкой.
- **WR-002:** `ai_calls >= 3` был пожизненным запретом, а часовой лимит ошибочно складывал накопительные счётчики. Старые значения сохранены как диагностика. Новый отдельный журнал Writing резервирует максимум два вызова на claim, затем учитывает фактическое число. Бюджет — шесть зарезервированных вызовов на владельца в скользящем часовом окне; cooldown после ошибки минимум 30 секунд, provider Retry-After до 24 часов. При аварии резерв консервативно удерживается час. На одно immutable эссе сохраняется одна успешная оценка; повторное открытие возвращает её.
- **WR-003:** воспроизведены отсутствие ограничений Band в provider schema, неоднозначность повторяющегося фрагмента и отсутствие evidence candidates для предложений длиннее 1 200 символов. Schema перечисляет допустимые Band 0–9 с шагом 0.5. Повторяющийся фрагмент требует явный occurrence index; offsets вычисляет приложение, цитаты строго совпадают с UTF-16 исходником. Длинные предложения разбиваются на точные ограниченные фрагменты без разрыва surrogate pair. Необязательные nullable limitation/improvement могут отсутствовать; оценки, descriptor fit и evidence обязательны. Выдуманные цитаты, неправильные Band, пересечения и лишние поля отклоняются. Default Band отсутствует.
- Truncated output (`finish_reason=length`) отклоняется даже при парсируемом JSON. Только Writing получает бюджет 5 000 токенов и предел ответа 28k символов. Разрешена одна format-repair генерация на основной модели, только при зарезервированном backend protocol 2. Автоматического повторения timeout/429 нет. Общий временной бюджет route — 100 секунд с резервом на persistence/reconciliation; один provider call — до 35 секунд; клиентский POST timeout — 110 секунд. Диагностика содержит только request ID и разрешённые коды причин, без текста эссе/ответа модели.
- **WR-004:** после Firebase 401 обновляется токен и выполняется GET reconciliation; assessment POST повторяется только без результата/активного lease. Save/submit сверяют текст, version и immutable status перед ограниченным replay. Потерянный ответ и storage 503 сверяются с сохранённым состоянием. Сессия и текст не удаляются. Временный cooldown сохраняется при refresh; старый permanent lock из sessionStorage игнорируется новой recovery-логикой.
- **WR-006:** в prompt передаются `essay_type`, `task_requirements`, конкретное задание и эссе; явно запрашивается анализ пропущенных требований/off-topic содержания. Сохранены четыре IELTS-критерия, feedback, цитаты и серверное округление. Текст короче 250 слов остаётся сохранённым draft с понятным предупреждением, без фиктивной оценки. NFC-нормализация согласует word count для decomposed accents и не меняет сохранённый текст.

Все 22 исторических `invalid_response` нельзя достоверно приписать одной причине: исходные ответы моделей недоступны. Fixtures доказывают конкретные дефекты, а не их частоту в production.

## Старые работы и совместимость

Миграция `20261222_0017` добавляет nullable `ai_retry_at` и `writing_assessment_runs` — только идентификаторы, timestamp и число вызовов. Она нужна для корректного учёта новых попыток без выдумывания исторических timestamps и сброса счётчиков. Проверены fresh install, upgrade реконструированной 0016 с сохранённым эссе и downgrade/re-upgrade. Downgrade сохраняет additive schema/журнал и данные. Production migration не выполнялась.

После будущего согласованного rollout backend/frontend старые submitted `idle`, `invalid_response`, `rate_limited`, `provider_unavailable`, exhausted-counter и stale/missing-time pending доступны для индивидуального Retry из Results. Массовых AI-вызовов, backfill и пересчёта завершённых работ нет. Новая история расходов начинается с rollout; точные старые timestamps восстановить нельзя. Старый Worker совместим, но резерв расходуется консервативно; новый Worker включает repair только с backend protocol 2. Откат к старому backend может вернуть его старое ограничение, несмотря на совместимость схемы.

Истёкшая историческая строка может физически оставаться `pending` до следующего claim, но API/UI возвращают восстановимый статус. Мониторинг должен считать активные lease отдельно от исторических строк. Фоновой регенерации нет.

## Модели и качество

Основная модель — **Groq `openai/gpt-oss-120b`**. Резервные Writing-модели остаются выключенными существующим quality gate. Routing/cache других модулей не менялись. Набор v4 содержит 24 **synthetic** записи: 14 development / 10 holdout; manifest прямо исключает examiner calibration, anomalies фиксируют underlength и несовпадающие цитаты. Подтверждённого качественного fallback benchmark нет.

План калибровки: независимо оценённые экзаменаторами обезличенные/разрешённые Task 2 scripts разных Band и типов; blind holdout; сравнение overall/criterion errors, over-/under-scoring, доказательности цитат и исправлений, invalid rate и стабильности повторных запусков. До рассмотрения результатов и утверждения порогов acceptance quality gate не менять. Платных и других реальных inference-вызовов на этом этапе не было.

## Проверки

- **Machine verified:** 70 targeted backend pytest на временной PostgreSQL; 26 новых Writing route/client/contract тестов; 135 существующих AI-контрактов; TypeScript `tsc --noEmit`, полный frontend ESLint и targeted Ruff — PASS.
- **Browser verified:** Chromium desktop 1440×900 / WebKit mobile 390×844, disposable frontend, реальная изолированная PostgreSQL и mock provider. Save, reload, submit, failure/cooldown/retry, результаты, review, сравнение/история, повторное открытие и cached assessment; pending → recovery и две вкладки без inference. Последний E2E: **1 passed, 70 deselected**, оба browser-сценария PASS; refresh сохраняет временный cooldown и снимает старый permanent lock. Console errors и горизонтального overflow не обнаружено; пять mock model calls, ноль live calls.
- **Source verified:** существующий аудит и текущие Writing contracts/state machine, catalogue metadata, manifest синтетической calibration-выборки.
- **Not verified:** лингвистическое качество реальной модели/fallback, production success rate/latency и поведение под production-нагрузкой. Mock success не является production KPI.

Повторяемые команды из этого worktree (PostgreSQL 17 должен быть в PATH):

```sh
cd backend
PATH=/opt/homebrew/opt/postgresql@17/bin:$PATH PYTHONPATH=. .venv/bin/python -m pytest tests/test_writing.py -q
# Mock E2E: добавить ALUA_WRITING_BROWSER=1, PLAYWRIGHT_BROWSERS_PATH
# и изолированный ALUA_WRITING_QA_OUTPUT. ALUA_WRITING_LIVE не включать.
cd ../web
node node_modules/@playwright/test/cli.js test --config=playwright.writing.config.ts
node node_modules/@playwright/test/cli.js test --config=playwright.ai.config.ts
node node_modules/typescript/bin/tsc --noEmit
node node_modules/eslint/bin/eslint.js . --max-warnings=0
cd ..
backend/.venv/bin/python -m ruff check backend/app/modules/writing backend/tests/test_writing.py backend/alembic/versions/20261222_0017_writing_recovery.py
```

Backend fixture создаёт и удаляет собственную socket-only БД, игнорируя configured persistent DB. E2E использует только loopback 3439/3339; auth заменён в disposable frontend. Использовалось изолированное Stage 0 environment без AI/Firebase credentials.

## Дизайн, файлы и ограничения

CSS/layout/header/navigation/shared components/assets не менялись. Recovery использует существующие notice/buttons. Editor/Results сравнивались с четырьмя Writing screenshots в `docs/design-baseline/`: оформление сохранено. Разные задания, V3/V4 feedback, viewport и browser исключают достоверный exact-pixel verdict; это ограничение визуальной проверки. Синтетические screenshots и JSON результатов: `/tmp/alua-stage2-browser-final/` (12 PNG; временные артефакты, команды воспроизводимы).

Изменены: backend Writing `contract.py`, `models.py`, `router.py`, migration 0017, `tests/test_writing.py`; frontend Writing `api.ts`, `contract.ts`, `pages.tsx`, `prompt.ts`, `schema.ts`, assess route; Writing-specific Groq branch/task budget; `scripts/test-writing.mjs`, Writing expectations в AI tests, новые `tests/writing-reliability.spec.ts`, `playwright.writing.config.ts`; этот отчёт.

Production, пользовательские данные, исходный проект, другие worktrees, Reading, Listening, Speaking, shared AI cache, deployment/infrastructure и общий журнал не изменены. Push/deployment/restart/production migrations не выполнялись. Stage 3 не начат.

KPI после будущего согласованного rollout остаются неизмеренными: ≥95% новых submissions с оценкой за 2 минуты, отсутствие effectively indefinite pending/permanent technical lock, 100% сохранность эссе, отсутствие повторной генерации завершённых assessments.
