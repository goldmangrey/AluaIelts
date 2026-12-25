# STAGE 1 — Reading & Listening Quality

**Вердикт: STAGE 1 COMPLETE WITH LIMITATIONS.** Production не изменён.
Дата: 2026-12-22, Asia/Almaty.
Worktree: `/Users/yeskendir/Projects/Alua-worktrees/antigravity`.
Branch: `fix/reading-listening-quality`.
Baseline: `90a1ba2b987463e26f237d5ed2eb9c50cfa6fcbb`.
Implementation commit: `efec24336dd7d4789e569a2d3ec42245eaef53e1`.

## Результат

| Область | Выполнено | Ограничения |
|---|---|---|
| Reading | Устранены все 73 отмеченных audit reachability/scoring failures. Исправлены данные 25 групп; 22 ключа изменены. Весь блок C11 T4 Q19–26 перепроверен: 7 значений изменены, Q20 уже был правильным. RD-008 исправлен общим grader | Открыты 69/72, все 69 дают 40/40 через реальные frontend controls и API. Новых открытых экзаменов: 0 |
| Listening | LS-001: 16 вопросов, 8 unordered-пар; LS-002: 3 вопроса; LS-003: 3 вопроса. Всего 22 известных дефектных позиции, 10 явных составных правил/групп. Поддержаны частичные баллы, перестановки и защита от двойного зачёта | 72/72 дают 40/40 и Band 9.0. Это техническая проверка существующих ключей, не полная издательская сертификация |
| Assets | 801 изображение проверено, включая 68 private QA assets. Все 61 Reading PNG попиксельно совпадают с PDF crops; хеши источников 495 Listening provenance records подтверждены | Новых/заменённых изображений: 0. C14 T3 P1 остаётся неподтверждённым secondary asset с Voxcel watermark |
| Audio | Повторно весь корпус не скачивался. Два оригинала MP3/M4A, 5,150,792 байта, сверены с SHA-256 аудиоаудита; Chromium decode/seek/switch/resume и Range прошли | Достоверное выравнивание question→timestamp для реального корпуса отсутствует; Play/Loop для правильных ответов остаются закрыты provenance gates |

Исправлены RD-001–RD-008: текстовые поля вместо ложного A; TFNG/YES-NO;
смещённые ключи; полные sentence endings; roman headings (включая закрытый C07 T2);
reuse; отдельные D/E; unordered_parts. В нескольких image-backed MC banks устранены
дублирующиеся OCR controls: варианты берутся из уникальных разрешённых labels,
а их исходный текст остаётся на оригинальной картинке.

Детерминированный scorer не использует LLM/fuzzy matching. Official variants
получают приоритет только при точном совпадении с перечисленными формами.
Нормализованы apostrophes, типографские дефисы, корректные thousands separators,
пробел после валюты, case/whitespace. Date forms проверяются по английскому месяцу
и допустимому ordinal/day; numeric dates не угадываются. Time colon/dot equivalence
ограничена позициями с подтверждённым time context: цена `1.50` не становится `1:50`.
Лишние числовые компоненты не принимаются как произвольный «единый номер телефона».

Listening получил один token refresh/replay только для idempotent event mutations;
повторяется тот же body/event_id. Flush дожидается новых правок после активного flight,
Retry-After учитывается, draft saves после серии transient failures переходят на cooldown.
Reading refresh сначала отправляет dirty changes; серверный deadline не ослаблен.

## Проверки и границы доказательства

- **Machine verified:** 144 экзамена, 5,760 позиций; numbering/types/options/reachability,
  правильные 40/40, неправильные/пустые 0/40, частичное заполнение 20/40;
  все перечисленные Listening alternatives, unordered reverse/duplicate/partial cases;
  unordered_parts Reading; все 41 Raw→Band boundary для обоих модулей.
  Reachability failures **0**, scoring failures **0**. Private key fields отсутствуют
  в public projections всех 144 экзаменов.
- **Browser verified:** Chromium, все **141 открытый экзамен / 5,640 позиций**, реальные
  React QuestionGroup/WorkspaceQuestions: fill/check/click, доступность controls,
  reuse, итоговые введённые значения, отсутствие page errors/битых изображений.
  Это rendering contract harness, а не 141 полный production UI session.
- **API verified:** те же browser-entered answers прошли реальные create→sync→reload→submit→
  result→review/replay endpoints для всех 141 экзамена в временном PostgreSQL с synthetic media.
- **Backend tests:** финальный единый запуск — **71 passed**, 36 существующих warnings.
  Старый Reading-only migration test ограничен его Reading migration: переприсвоение
  revision 0004 поверх современной полной схемы иначе ошибочно повторяло AI Gateway DDL.
  Production migrations не изменены.
- **Review browser tests:** **74 сценария прошли по совокупности проверенных запусков**, 4
  viewport-specific skips; Chromium/WebKit, desktop/mobile. Старые assertions для названий
  кнопок/modal URLs и ожидаемой LS-002 ошибки обновлены по существующему UI.
  Реальные LLM-вызовы заменены fixtures. Play Moment/Loop Moment, EOF loops,
  возврат к исходной позиции и unavailable-evidence gates проверены на synthetic verified clips.
- **Visual regressions:** 5 representative screenshots (оба catalogs desktop/mobile,
  Listening Review mobile) **pixel-identical** Stage 0 baseline. Три Reading contact sheets
  просмотрены для геометрии/обрезки; это не построчная proofreading всех вопросов.
- **TypeScript:** PASS (`--noEmit --incremental false`). **ESLint:** PASS на изменённых TS/JS.
  Targeted Python Ruff: PASS. CSS/layout/global navigation/header/mascot не изменялись.
- **Source verified:** hash-bound локальные PDF/TXT, точечная проверка страниц и всех
  Reading crop pixels; существующая Listening source provenance сохранена без повышения статусов.
  C11 T4 reproduced PDF key сам сдвинут: использованы task/passage pages и согласующиеся
  [первая](https://ieltsroom.uz/cambridge/cambridge-11-test-4-p2-an-introduction-to-film-sound)
  и [вторая](https://www.nextbandielts.com/ielts-reading-answers/cambridge-11-test-4)
  независимые транскрипции. Это не помечено как новый publisher-verified answer key.
- **Not verified:** полная смысловая/издательская проверка всех 5,760 ключей; большинство
  ранее unverified источников остаются таковыми. У Cambridge 9 отсутствует официальный
  раздел ключей в локальном PDF; преобразование YES/NO подтверждается инструкциями TFNG.
  У 66 Listening экзаменов сохраняется preliminary/editorial-review status.

## Источники, воспроизводимость и старые попытки

Исправления находятся в hash-bound `reading_dataset/quality_repairs.json`, применяются
после существующих overlays; importer Listening и runtime совместимость старой notation
используют единый `listening/key_rules.py`. Question IDs сохранены.
Полная Reading regeneration прошла: 36 source hashes, 144 schema documents, все
**48 repair records** воспроизведены точно; включая один неизменённый, но проверенный Q20.
Для трёх прежних stale repair gates добавлены точные reviewed hashes текущего parser output;
проверки неизвестных изменений и source hashes остаются fail-closed.
Manifest hashes/revisions/corrections обновлены; предшествующие JSON сохранены в history.
Targeted updaters идемпотентны. Listening technical integrity validator: PASS, errors `[]`.
Полный Listening import из исходной prepared collection отдельно не воспроизводился;
общие repair rules подключены в importer, текущие artifacts и schema gate проверены.

Исторические snapshots, сохранённые answers/results/reviews/progress не переписаны.
Completed results не пересчитываются. Legacy Listening notation интерпретируется на копии
snapshot key; тест подтверждает неизменность входного snapshot. Старые Reading snapshots
могут сохранять прежний дефект: новая data revision предназначена для новых attempts.
Безопасное восстановление старых оценок — отдельный dry-run на изолированной копии backup,
сравнение затронутых attempt IDs и явное согласование адресного исправления с сохранением
оригинального результата/ответов. Массовый production rescore в этот этап не входит.

Закрыты и не открывались:

- C07 T2: watermark скрывает необходимый Passage 1; headings i/v и reuse исправлены,
  но это не устраняет дефект источника текста.
- C10 T1: переплёт скрывает буквы Passage 1, несмотря на проверенные ключи.
- C20 T3: task labels A–E/B–F противоречат друг другу; нет достоверного corrected mapping.
- LS-004: 0/288 transcripts имеют `audio_verified=true`; проверенных approvals для реальных
  question moments нет. Manifest/таймкоды с выдуманной verified provenance не создавались.
- LS-007: локальная C14 page 53 при raster rendering не содержит читаемого тела задания;
  замена водяного знака этим PDF уничтожила бы контекст. Нужен качественный первоисточник.

## Повторный запуск

Из корня этого worktree, используя отдельные зависимости Stage 0:

```sh
backend/.venv/bin/python backend/scripts/validate_reading_listening.py --fixtures work/stage1/fixtures.json
node web/scripts/test-reading-listening-quality.mjs
(cd backend && PATH="/opt/homebrew/opt/postgresql@17/bin:$PATH" ALUA_BROWSER_ANSWERS="$PWD/../work/stage1/browser-answers.json" .venv/bin/python -m pytest -q tests/test_reading.py tests/test_listening.py tests/test_exam_reliability.py tests/test_listening_provenance.py tests/test_listening_reconciliation.py tests/test_reading_listening_quality.py)
backend/.venv/bin/python backend/scripts/validate_reading_listening_sources.py --source-root /Users/yeskendir/Projects/Alua
(cd web && ALUA_REVIEW_OUTPUT=../work/stage1/review-browser node scripts/test-listening-review.mjs)
node web/scripts/check-listening-recovery.mjs
```

Full source regeneration (оригиналы читаются, output только локальный):

```sh
ALUA_READING_SOURCE_ROOT=/Users/yeskendir/Projects/Alua backend/.venv/bin/python backend/scripts/reading_dataset/generate.py --output work/stage1/regenerated-reading
backend/.venv/bin/python backend/scripts/reading_dataset/quality_repairs.py --apply-current backend/app/content/reading_v1 --source-root /Users/yeskendir/Projects/Alua
backend/.venv/bin/python backend/scripts/listening_dataset/validator.py --report work/stage1/listening-integrity.json
```

`node web/scripts/check-listening-media.mjs` — дополнительная реальная media-проверка,
требует двух selectively retrieved файлов и `work/stage1/audio-verification.json`.
Основные постоянные tests используют synthetic audio и не требуют production audio/DB.
Логи, browser answers, contact sheets и результаты — `work/stage1/` (исключён из Git).
Все исходные 7,374 file hashes и HEAD оригинального проекта сохранены.
Общий журнал, Writing, Speaking, AI Gateway/providers/shared cache, deployment и auth core
не изменялись. Push/deployment/restart/production writes/платных AI-вызовов не было.
