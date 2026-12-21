# ALUA SPEAKING V1 — PILOT FINAL REPORT

**Дата заморозки пилота:** 2026-12-08  
**Основание:** `data/speaking_v1/pilot_content_review.md` (`NEEDS REVISION BEFORE SCALING`)  
**Область:** пилотный датасет (2 файла, 28 вопросов), 2 JSON Schema, CLI-валидатор и набор автотестов.

---

## 1. Какие вопросы исправлены

Все 28 идентификаторов сохранены без переименования; остальные 23 вопроса оставлены без изменений. Все 28 вопросов сохраняют `status: "draft"` и `tts_audio_key: null`.

| ID | Файл | Что было | Что стало | Причина изменения |
|---|---|---|---|---|
| `intro_fork_01` | `00_intro_work_study_hometown.json` | `text`: *"Before we dive in, tell me a little about yourself — are you working at the moment, or are you studying?"* | `text`: *"To get started, are you working at the moment, or are you studying?"* (`gentle_probe` сохранён без изменений) | Убрано вводное *"tell me a little about yourself"*, провоцировавшее рассказ обо всём сразу (работа + город + хобби). |
| `intro_work_01` | `00_intro_work_study_hometown.json` | `text`: *"What kind of work do you do, and what does a typical day look like for you?"*<br>`gentle_probe`: *"What are one or two main tasks you usually handle?"* | `text`: *"What kind of work do you do at the moment?"*<br>`gentle_probe`: *"What does a typical day look like for you — for example, one or two main tasks you usually handle?"* | Убран double-barrelled вопрос: основной ход спрашивает только о профессии/сфере, описание дня и задач перенесено в `gentle_probe`. |
| `intro_study_01` | `00_intro_work_study_hometown.json` | `text`: *"What are you studying right now, and what drew you to that subject?"*<br>`gentle_probe`: *"Was it something you were always curious about, or did you discover it later?"* | `text`: *"What are you studying right now?"*<br>`gentle_probe`: *"What first drew you to that subject — was it something you were always curious about?"* | Убран double-barrelled вопрос: основной ход спрашивает только о текущем обучении, мотивация выбора перенесена в `gentle_probe`. |
| `free_time_q03` | `01_free_time_and_lifestyle.json` | `gentle_probe`: *"What first caught your attention about it, or is there something you've been wanting to try?"* | `text` сохранён.<br>`gentle_probe`: *"And if not, is there a hobby you've been wanting to try — or if you did, what sparked your interest?"* | Исправлена асимметрия: раньше первая часть `gentle_probe` звучала нелогично после отрицательного ответа (*"Not really"*). |
| `free_time_q13` | `01_free_time_and_lifestyle.json` | `text`: *"Should cities invest more public money in parks and community spaces, or are there more urgent priorities for improving residents' quality of life?"*<br>`gentle_probe`: *"How might better public spaces affect people who can't afford private clubs or gyms?"* | `text`: *"Should employers and governments actively protect people's leisure time with stricter limits on working hours, or should that balance be left to individuals?"*<br>`gentle_probe`: *"How might formal limits affect people in demanding jobs compared to those who prefer flexible extra income?"* | Устранено наложение с `intro_hometown_04` и будущей лестницей `03_cities_and_transport` при сохранении `task_type: abstract_argument`, `cognitive_fn: evaluate` и всех `elicitable_skills`. |

---

## 2. Что изменилось в маршрутизации и переходах

1. **Добавлен декларативный блок `routing_rules.skip_if_already_answered`** в `data/speaking_v1/00_intro_work_study_hometown.json` (без реализации runtime-контроллера):
   - `early_handoff_allowed: true` — если слоты уже закрыты, Intro может завершиться за 3–5 ходов без искусственного добора до `min_turns: 5`.
   - Заданы 4 обязательных слота и точные `skip_question_ids`:
     - `occupation_status` → пропуск `intro_fork_01` (переход сразу в нужную ветку по `fork_outcomes`);
     - `job_or_major_title` → пропуск `intro_work_01` или `intro_study_01` (переход к уточняющим вопросам `02`/`03`);
     - `location_city` → пропуск `intro_hometown_01` (вход в `hometown_home` с `02`/`03`/`04`);
     - `free_time_activity` → передача сигнала на пропуск `free_time_q01` при переходе в `01_free_time_and_lifestyle`.
   - Правила ветвления для `work`, `study`, `both`, `neither` и `ambiguous` полностью сохранены.
2. **Обновлён `routing_rules.handoff_rule`** с учётом раннего выхода по `skip_if_already_answered` и открытия лестницы через её `entry_bridge`.
3. **Добавлен нейтральный переходный мостик `entry_bridge`** на верхнем уровне `data/speaking_v1/01_free_time_and_lifestyle.json`:
   > `"Thanks for sharing that! Shifting gears a little to your everyday life and free time —"`
   Он снимает резкий стык `hometown_home → free_time_q01` без отдельного AI-вызова.

---

## 3. Какие JSON Schema и связанные файлы обновлены

1. **`data/speaking_v1/schemas/intro_scenario.schema.json`:**
   - Единый `status` enum (и на уровне документа, и в каждом вопросе): `["draft", "ai_checked", "expert_approved", "archived"]`.
   - `tts_audio_key`: `{"type": ["string", "null"], "minLength": 1}` (запрещает пустую строку `""`).
   - В `routing_rules` добавлен обязательный объект `skip_if_already_answered` (`policy`, `early_handoff_allowed`, 4 обязательных слота в `slots` через `$defs/skipSlotRule`).
2. **`data/speaking_v1/schemas/topic_ladder.schema.json`:**
   - Единый `status` enum (root + question): `["draft", "ai_checked", "expert_approved", "archived"]`.
   - `tts_audio_key`: `{"type": ["string", "null"], "minLength": 1}`.
   - Добавлено обязательное поле верхнего уровня `entry_bridge` (`string`, `minLength: 10`).
3. **`data/speaking_v1/audit_speaking_existing.md`:**
   - Синхронизирован список статусов (`draft | ai_checked | expert_approved | archived`) в разделе 5 и добавлено описание `skip_if_already_answered` + `entry_bridge` в разделе 7.
4. **`scripts/speaking/validate_speaking_v1.py`:**
   - Добавлена проверка `skip_if_already_answered` (наличие всех 4 слотов, непустые `skip_question_ids` и `rule`, проверка существования `intro_*` ID и кросс-файловая проверка ID лестниц вроде `free_time_q01`).
   - Добавлена проверка обязательного `entry_bridge` в тематических лестницах.
   - Исключение `status == "archived"` из расчёта активного покрытия `task_type` / `cognitive_fn`.
   - Добавлено предупреждение `[WARN] [double_barrelled]` для не-монологических вопросов.
   - Синхронизирована проверка `status_enum` с новым enum.
5. **`scripts/speaking/test_validate_speaking_v1.py`** (новый файл автотестов на 9 сценариев, совместимый с `pytest` и `unittest`).

---

## 4. Результаты валидатора и негативных тестов

### 4.1. Запуск CLI-валидатора

**Команда (основная, `jsonschema` 4.26.0 из `backend/.venv`):**
```bash
/Users/yeskendir/Projects/Alua/backend/.venv/bin/python /Users/yeskendir/Projects/Alua/scripts/speaking/validate_speaking_v1.py
```
*(Дополнительно проверен запуск на системном `python3` в режиме `stdlib-fallback` — вывод идентичен.)*

**Фактический вывод:**
```text
Alua Speaking V1 Validator [jsonschema (Draft 2020-12)]
Checked 2 file(s), 28 question(s).

ERRORS (0): none
WARNINGS (1):
  [WARN]  [semantic_duplicate] 00_intro_work_study_hometown.json: potential semantic overlap (00_intro_work_study_hometown.json:intro_work_01 <-> 00_intro_work_study_hometown.json:intro_work_02; tok_jaccard=1.00, overlap=1.00, char4=0.11, shared=['work']): 'What kind of work do you do at the moment?'  <-->  'What do you enjoy most about your job?'

Result: PASS (0 error(s), 1 warning(s))
```

**Честное объяснение оставшегося предупреждения:**
- После разделения `intro_work_01` до *"What kind of work do you do at the moment?"* и приведении `job → work` в словаре синонимов оба вопроса — `intro_work_01` (*какой работой вы занимаетесь*) и `intro_work_02` (*что вам больше всего нравится в вашей работе*) — после удаления стоп-слов (`kind`, `moment`, `enjoy`, `most`, `what`, `do`, `you`) свелись к одному корневому токену `['work']`.
- По смыслу вопросы **не** являются дубликатами (`char4 = 0.11`), это ожидаемое ложное срабатывание лёгкой локальной эвристики. Порог и стоп-слова намеренно не подкручивались, чтобы не ослабить выявление реальных смысловых повторов в будущих лестницах.

### 4.2. Результаты автотестов (`scripts/speaking/test_validate_speaking_v1.py`)

- `/Users/yeskendir/Projects/Alua/backend/.venv/bin/pytest -v /Users/yeskendir/Projects/Alua/scripts/speaking/test_validate_speaking_v1.py` → **9 passed in 0.35s**
- `PYTHONPATH=/Users/yeskendir/Projects/Alua/scripts/speaking python3 -m unittest -v test_validate_speaking_v1` → **Ran 9 tests in 0.260s — OK**

Покрытые проверки:
1. `test_real_pilot_dataset_passes_cleanly` — 2 файла, 28 вопросов, `0` ошибок, все `status == "draft"`, все `tts_audio_key is None`, `0` предупреждений по структуре/длине/double-barrelled/статусам.
2. `test_schema_and_structural_errors` — удаление `cognitive_fn`, неверный `ladder_id`, отсутствие `extended_monologue`, отсутствие ветки `work`, дубликат ID, дословный дубликат текста → exit code `1`.
3. `test_status_enum_synchronization` — принимает `draft`, `ai_checked`, `expert_approved`, `archived`; отклоняет прежние `reviewed` и `approved` (`ERROR`, exit code `1`).
4. `test_tts_audio_key_rules` — пустая строка `""` отклоняется схемой (`minLength: 1`) и проверкой `tts_audio_key`; непустой ключ отклоняется в пилоте (`ERROR`, exit code `1`).
5. `test_semantic_duplicate_warning_only` — пара *"What do you do in your free time?"* ↔ *"How do you usually spend your leisure time?"* даёт `WARN [semantic_duplicate]` при exit code `0`.
6. `test_length_naturalness_warning_only` — естественный вопрос на 31 слово даёт `WARN [length_naturalness]` при exit code `0`.
7. `test_skip_if_already_answered_validation` — проверяет отсутствие блока `skip_if_already_answered`, отсутствие слота `free_time_activity`, несуществующий `intro_work_99` и несуществующий кросс-файловый `free_time_q99` (`ERROR`, exit code `1`).
8. `test_entry_bridge_validation` — пустой `entry_bridge` в лестнице даёт `ERROR [schema]` и `ERROR [entry_bridge]` (exit code `1`).
9. `test_double_barrelled_warning` — старая формулировка `intro_work_01` корректно ловится как `WARN [double_barrelled]` (exit code `0`).

---

## 5. Перепроверка трёх сценариев диалога с учётом исправлений

1. **Ученик А (слабый уровень — короткие ответы, ошибки, паузы):**
   - **Исправлено:** `intro_fork_01` без лишнего вступления звучит прямо и доступно; `intro_work_01` задаёт один посильный вопрос (*"What kind of work do you do at the moment?"*), а описание дня и задач уходит в `gentle_probe` только при необходимости; переход `intro_hometown_02 → free_time_q01` теперь предваряется нейтральным `entry_bridge` (*"Thanks for sharing that! Shifting gears a little to your everyday life and free time —"*), поэтому смена темы больше не кажется обрывом.
   - **Наблюдение на будущее:** глагол *unwind* в `free_time_q01` для слабого ученика всё ещё может потребовать `gentle_probe`, что уже штатно покрыто подсказкой про тихий вечер дома или прогулку.
2. **Ученик Б (средний уровень — смешанный статус, иногда уклончивые ответы):**
   - **Исправлено:** в `intro_study_01` больше нет двойного вопроса на старте; если в `intro_greeting_01` ученик уже упомянул лекции или подработку, правило `skip_if_already_answered` позволяет не повторять уже раскрытый статус/направление; при отрицательном ответе на `free_time_q03` (*"Not really"*) обновлённый `gentle_probe` (*"And if not, is there a hobby you've been wanting to try — or if you did, what sparked your interest?"*) звучит естественно и не предполагает положительного ответа.
3. **Ученик В (сильный уровень — развёрнутые ответы на несколько тем сразу):**
   - **Исправлено:** после развёрнутого приветствия с профессией, городом и вечерними планами срабатывает `skip_if_already_answered` (`occupation_status`, `job_or_major_title`, `location_city`, `free_time_activity`) — Lua пропускает `intro_fork_01`, `intro_work_01`, `intro_hometown_01` и `free_time_q01`, сразу переходя к глубинным `intro_work_03`/`04`, `intro_hometown_04` и `free_time_q05`; переход в `free_time_q13` теперь перефокусирован на баланс работы и отдыха (лимиты рабочего времени vs личная ответственность), полностью исключив повтор темы парков после `intro_hometown_04` и конфликт с будущей темой `03_cities_and_transport`.
   - **Ограничение за пределами данных:** порядок отбора внутри `01_free_time_and_lifestyle.json` (чтобы не ставить подряд >2 вопросов из кластера *unwind / recharge / relax / rest* — `q01`/`q04`/`q06`/`q07`) остаётся ответственностью будущего runtime-контроллера.

---

## 6. Что осталось за пределами стартового пилота

- Генерация остальных тематических лестниц (`02_learning_and_skills`, `03_cities_and_transport`, `04_technology_and_media`, `05_food_and_daily_habits` и последующее расширение до 25).
- Реализация runtime-контроллера диалога (слот-трекинг `skip_if_already_answered`, подбор следующей ступени и анти-коллизии между лестницами).
- Экспертное ревью IELTS-преподавателя для перевода вопросов из `draft` в `expert_approved`.
- Генерация TTS-озвучки и заполнение непустых значений `tts_audio_key`.
- STT, AI Assessment, изменения в backend API / PostgreSQL / frontend / iOS и deployment.
- Существующий Speaking V2 (`data/speaking/`, `scripts/speaking/build.py`, `web/src/features/speaking/content.json`, архив из 571 записи) не затронут.

---

## 7. Финальный статус

**`PILOT_TECHNICALLY_READY`**

> Данный статус означает техническую готовность стартового пилотного набора (2 файла, 28 вопросов, синхронизированные JSON Schema, правила маршрутизации/перехода, валидатор и 9 проходящих автотестов), но **не** является экспертным IELTS-одобрением (`status` всех вопросов остаётся `draft`) и **не** является разрешением на production deployment.
