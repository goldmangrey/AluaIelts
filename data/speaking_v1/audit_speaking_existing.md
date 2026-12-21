# Аудит существующего Speaking в репозитории Alua

**Дата аудита:** 2026-12-08  
**Область:** `data/speaking/`, `scripts/speaking/`, `web/src/features/speaking/`, `backend/app/modules/practice/`, `frontend/Alua/`, `docs/`  
**Цель:** зафиксировать фактическое состояние текущей реализации Speaking (`speaking-practice-v2`) перед запуском нового пилотного датасета `ALUA SPEAKING V1` для функции **One-Touch Adaptive IELTS Speaking with Lua**.  
**Ограничение:** существующие файлы Speaking не изменялись.

---

## 1. Точные объёмы (подтверждено по исходным файлам)

| Метрика | Фактическое значение | Источник |
|---|---:|---|
| Уникальных тем в архиве | **95** (11 `main_category`) | `data/speaking/archive/topics.json`, `web/src/features/speaking/content.json` |
| Тем с хотя бы 1 готовым вопросом | **94 / 95** (`identification` — 0 готовых) | `web/src/features/speaking/content.json`, `docs/SPEAKING_PRODUCTION_DEPLOY_RESULT.md` |
| Канонических записей в архиве | **571** (Part 1: **299**, Part 2: **48**, Part 3: **224**) | `data/speaking/validation.json`, `scripts/speaking/build.py` |
| Готовых редакционных вопросов (`READY_EDITORIAL`) | **517** (Part 1: **254**, Part 2: **48**, Part 3: **215**) | `data/speaking/practice-v2-master.json`, `web/src/features/speaking/content.json` |
| Исключённых записей (`NEEDS_CONTENT_REVIEW`) | **54** (Part 1: **45**, Part 3: **9**) | `data/speaking/practice-v2-master.json`, `data/speaking/validation.json` |
| Происхождение `reported_topics` | **559** (готовых: 510, `NEEDS_CONTENT_REVIEW`: 49) | `data/speaking/practice-v2-master.json` |
| Происхождение `official_sample` | **12** (готовых: 7, `NEEDS_CONTENT_REVIEW`: 5) | `data/speaking/practice-v2-master.json` |
| Наборов практики (`sets`) | **41** (37 `AUTHENTIC_REPORTED_SET`, 1 `OFFICIAL_SAMPLE_SET`, 3 `CURATED_FROM_REAL_QUESTIONS`) | `data/speaking/archive/authentic-test-sets.json`, `curated-practice-sets.json` |
| Полных / частичных наборов в UI | **6 полных / 35 частичных** | `data/speaking/validation.json` |
| Подтверждённых связей Part 2 → Part 3 | **209** | `data/speaking/validation.json` |
| Записей об источниках (`sources.json`) | **48** (46 уникальных URL; 4 издателя: IELTS-Blog — 40, Reddit /r/IELTS — 5, IELTS Liz — 2, IELTS — 1) | `data/speaking/archive/coverage.json`, `DATASET_REPORT.md` |
| Записей провенанса (`provenance.json`) | **635** | `data/speaking/archive/provenance.json` |
| Отклонённых/неподтверждённых источников | **5** | `data/speaking/archive/rejected-unverified.json` |
| Дословно верифицированных живых экзаменов | **0** | `data/speaking/archive/DATASET_REPORT.md` |

> **Политика авторских прав (подтверждено в `DATASET_REPORT.md` и `data/speaking/README.md`):** все исходные `question_text` и `main_prompt` в `archive/` намеренно равны `null`. Опубликованные 517 текстов в `editorial/*.tsv` и `content.json` являются независимыми оффлайн-адаптациями практики и **не** выдаются за дословные официальные вопросы экзамена.

---

## 2. Местоположение файлов и текущая архитектура загрузки

### Контент и сборка (`speaking-practice-v2`)
- `data/speaking/archive/` — неизменяемый архив (`topics.json`, `questions-part1.json`, `cue-cards-part2.json`, `questions-part3.json`, `authentic-test-sets.json`, `curated-practice-sets.json`, `sources.json`, `provenance.json`, `coverage.json`, `rejected-unverified.json`, `DATASET_REPORT.md`).
- `data/speaking/archive-sha256.json` — SHA-256 контрольные суммы архива.
- `data/speaking/editorial/{part1,part2,part3}.tsv` и `editorial/by-id.json` — редакционные тексты, индексированные по порядку строк архива.
- `scripts/speaking/build.py` — детерминированный оффлайн-сборщик на стандартной библиотеке Python. Проверяет SHA-256 архива, полноту ссылок, уникальность `prompt` без учёта регистра (`text.casefold()`), структуру Part 2 (ровно 3–4 буллета и `Explain ....`), валидность HTTPS URL и взаимные связи Part 2 ↔ Part 3. Генерирует:
  - `data/speaking/practice-v2-master.json` (полный мастер на 571 запись с `NEEDS_CONTENT_REVIEW`),
  - `data/speaking/validation.json` (сводка счётчиков),
  - `web/src/features/speaking/content.json` (публичный каталог только из 517 готовых записей).

### Web Frontend (`web/`)
- `web/src/app/speaking/page.tsx` — App Router страница `/speaking`.
- `web/src/features/speaking/page.tsx`, `model.ts`, `navigation.ts`, `progress.ts`, `speaking.module.css`, `content.json` — клиентский UI.
- **Способ загрузки:** `content.json` импортируется статически в бандл (`import raw from './content.json'`). Пользователь вручную выбирает тему, часть или сет. Для Part 2 отображаются независимые таймеры (60 сек на подготовку, 120 сек на ответ). Прогресс хранится локально в `localStorage` (`alua:speaking:progress:v2:${uid}`), а при нажатии «Mark as practised» отправляется `POST /practice/speaking/attempts`.
- `web/scripts/test-speaking.mjs` — Playwright QA-скрипт.

### Backend (`backend/`)
- `backend/app/modules/practice/router.py` — эндпоинт `POST /speaking/attempts` (валидирует `task_id` по каталогу, сохраняет `SpeakingAttemptRow` с `task_snapshot` в PostgreSQL).
  - **Важная деталь загрузки:** `router.py` (строки 65–67) сначала ищет `backend/app/content/speaking_v1/catalog.json` — **в текущем репозитории этот каталог и файл отсутствуют**, поэтому бэкенд переходит на fallback `web/src/features/speaking/content.json`.
- `backend/app/modules/practice/models.py`, `service.py`, `learning.py` — хранение завершений (`speaking_attempts`), причём в `learning.py` явно выставлено `speaking_assessment_available=False`. Ни STT, ни TTS, ни AI-оценка речи не реализованы.
- `backend/tests/test_practice.py` — интеграционные тесты сохранения попыток Speaking.

### iOS App (`frontend/`)
- `frontend/Alua/Features/Practice/PracticeView.swift` — `SpeakingView` представляет собой заглушку `PracticePlaceholder(title: "Speaking", symbol: "mic")`.

### Документация продакшен-релиза
- `docs/SPEAKING_PRODUCTION_DEPLOY_RESULT.md` и `docs/speaking-production-20261112/*`.

---

## 3. Найденные проблемы, дубликаты и ошибки формулировок

1. **Дословные дубликаты:** `0` среди 517 готовых вопросов (блокируется в `scripts/speaking/build.py`).
2. **Смысловые дубликаты и сильные пересечения:** в готовом каталоге присутствуют пары/группы с практически идентичной речевой задачей:
   - `sp-p1-032266fc4060` (*«What led you to choose the subject you study?»*) ↔ `sp-p1-ae6c75e37f06` (*«Why did you choose the subjects you are studying?»*)
   - `sp-p1-ad70f69ab4bd` (*«How have your hobbies changed since childhood?»*) ↔ `sp-p1-f2e385dfe6f3` (*«Are your current hobbies different from the ones you had as a child?»*)
   - `sp-p1-06cd3174b541` (*«What changes have you noticed in your hometown over the years?»*) ↔ `sp-p1-c623ad7d2dc3` (*«What is one recent change in your hometown that you have noticed?»*)
   - `sp-p1-1e0887c09f46` (*«What work would you like to do after finishing your studies?»*) ↔ `sp-p1-a6243940e66a` (*«What do you plan to do when your studies are complete?»*)
   - `sp-p2-7cc294489f50` (*«Describe a television programme you enjoy watching.»*) ↔ `sp-p2-d287f152be9e` (*«Describe one of your favourite shows.»*)
   - Близкая тройка про жильё: `sp-p1-7c975de998f5` (*«What sort of accommodation would you like to live in?»*), `sp-p1-f6ad5ec93701` (*«Would you prefer a different type of accommodation from the one you have now?»*), `sp-p1-9daee97fda6f` (*«Would you choose a flat or a house for your next home?»*).
   - Обратная симметрия без нового угла: `sp-p3-3bb561f419df` (*«What can younger generations learn from older people?»*) ↔ `sp-p3-be0d7ea79e94` (*«What can older people learn from younger generations?»*).
3. **Загрязнение тематических тегов (Cross-topic tag pollution):**
   - В теме `hometown` **21 из 23** готовых вопросов содержат посторонние `topic_ids` вроде `accessories`, `photography`, `relationships` (например, `sp-p1-2c4a7026b935`: *«Which part of your town would you show to a visitor?»* помечен как `['hometown', 'accessories', 'photography']`).
   - В тему `accommodation` (33 вопроса) попало более 18 вопросов про `hometown` и даже `sp-p1-0d79cb894727` про зеркало в комнате.
   - В теме `sports` (3 вопроса) находится вопрос про общественный транспорт: `sp-p1-3e3b36ce17bb` (*«How easy is it to reach places by public transport from your home?»*).
   - Причина: вероятно, теги из multi-topic Part 1 блоков наследовались на отдельные вопросы без фильтрации.
4. **Сборные формулировки «work or study» (8 вопросов):**
   - `sp-p1-5edd32b67b31`, `sp-p1-657968f672f4`, `sp-p1-6ca29593f83c`, `sp-p1-73df68cc2887`, `sp-p1-7f9131ea65da`, `sp-p1-0de6f9351c49`, `sp-p1-1ccf7ea50d67`, `sp-p1-236508a7550a`.
   - Формулировки вида *«What is the most interesting part of your job or studies?»* неуместны в адаптивном диалоге с Lua после того, как ученик уже ответил, работает он или учится.
5. **Составные вопросы с `? ... Why?` (9 вопросов):**
   - Например: `sp-p1-bfbc0f610e3b` (*«Which age group is your hometown most suitable for? Why?»*), `sp-p1-7b1d606fac5e`, `sp-p3-10ff29b17726`.
   - В голосовом диалоге «double-barrelled» хвост `Why?` ломает естественный ритм и должен переноситься в `gentle_probe`.
6. **Отсутствие вертикальных тематических лестниц для пилота:**
   - В теме `hobbies` — 9 вопросов Part 1, **0** Part 2, **0** Part 3.
   - В теме `routine` — 5 вопросов Part 1, **0** Part 2, **0** Part 3.
   - В теме `hometown` — 23 вопроса Part 1, **0** Part 2, **0** Part 3.
   - Существующий каталог не даёт связной прогрессии от `personal_brief` к `extended_monologue` и `abstract_argument` в рамках одной темы (за исключением отдельных тем с сетами вроде `memorable-events`, `dream-home`).
7. **Административная тема `identification` полностью пуста (0/7):** все 7 записей про имя/ID в `NEEDS_CONTENT_REVIEW` — для живого диалога с Lua они непригодны и должны заменяться естественным приветствием.

---

## 4. Классификация контента для Speaking V1

### Можно переиспользовать (как идейную/тематическую базу с доработкой метаданных)
- Однофокусные естественные вопросы по `work`, `education`, `hometown`, `hobbies` и `memorable-events`:
  - Работа: `sp-p1-4a85bd845067`, `sp-p1-4b0236017889`, `sp-p1-d5655509c52d`, `sp-p1-aa9553b26a9c`
  - Учёба: `sp-p1-0e03f604e8df`, `sp-p1-a1aa925b6225`, `sp-p1-1e0887c09f46`, `sp-p1-a90a1c953a3e`
  - Родной город/жильё: `sp-p1-1fd36c4633c2`, `sp-p1-4ce5def60efa`, `sp-p1-ecaf943f1402`, `sp-p1-fc8fdb4e02bc`
  - Свободное время и досуг: `sp-p1-139b059c421d`, `sp-p1-36eac32767f2`, `sp-p1-5190d3a97b3c`, `sp-p3-35b37e309275`, `sp-p3-1bf53ba4baee`
- **Примечание для V1:** ни один вопрос из `content.json` не переносится в V1 «как есть» без обогащения полями `task_type`, `cognitive_fn`, `elicitable_skills`, `gentle_probe`, `anti_collision_tags` и проверки устной естественности. Для двух пилотных файлов V1 написаны оригинальные голосовые формулировки с честным указанием `source.origin_type = "original_authored"`.

### Необходимо переформулировать (при возможном переносе в будущие лестницы)
- **8 вопросов `"work or study"`** → расщепить на отдельные версии для ветки `work` и ветки `study`.
- **9 вопросов с `? Why?`** → оставить основной вопрос в `text`, вынести `Why?` в `gentle_probe`.
- **Все 48 Part 2 Cue Cards** → текстовая карточка со списком буллетов и строкой `Explain ...` не подходит для чисто голосового формата One-Touch; их нужно переводить в устный `extended_monologue` с 2–3 встроенными речевыми ориентирами и без жёсткого таймера.
- **Избыточно книжные / анкетные формулировки** (например, *«What would make your present accommodation more comfortable?»*, *«What was your favourite pastime during childhood?»*, *«What does your current course or job involve?»*) → смягчить до живой разговорной речи.

### Следует исключить
- **54 записи `NEEDS_CONTENT_REVIEW`** (включая все 7 записей `identification` — *«What is your full name?»*, *«Can I see your identification?»*).
- **Вторые экземпляры смысловых дубликатов** (см. список в п. 3.2), чтобы Lua не задавала один и тот же вопрос дважды.
- **Узкие/абсурдные или неверно тегированные вопросы** вроде `sp-p1-0d79cb894727` (про зеркало в комнате), `sp-p1-ba9bf059d9a0` (*«Is it easy to cross the roads in your hometown?»*), `sp-p1-bb8d875cea8b` (*«Do you use the same bag every day?»*).

---

## 5. Какие данные отсутствуют для One-Touch Adaptive Speaking with Lua

В существующем Speaking V2 полностью отсутствуют:
1. **Ветвление вступительного сценария:** `branch` (`greeting | fork | work | study | hometown_home`) и явные правила переходов по ответу пользователя.
2. **Адаптивная таксономия вопросов:** `task_type` (`personal_brief | personal_explain | extended_monologue | abstract_argument`), `cognitive_fn` (`describe | reason | compare | narrate | speculate | evaluate`), `elicitable_skills[]`.
3. **Поддержка слабых/коротких ответов:** `gentle_probe` (мягкий наводящий подвопрос без давления).
4. **Анти-коллизионные метаданные:** `anti_collision_tags` для предотвращения тематических повторов между лестницами.
5. **Управление жизненным циклом и озвучкой:** `version`, `status` (`draft | ai_checked | expert_approved | archived`), `tts_audio_key`.

---

## 6. Подтверждено по коду vs Остаётся неизвестным

| Подтверждено по исходному коду | Остаётся неизвестным |
|---|---|
| Точный состав и счётчики 571 записи архива, 517 готовых адаптаций и 54 `NEEDS_CONTENT_REVIEW`. | Реальное число и распределение записей `speaking_attempts` в production PostgreSQL. |
| Детерминированная сборка `scripts/speaking/build.py` и статический импорт `web/src/features/speaking/content.json`. | Существует ли на сервере отдельный процесс генерации `backend/app/content/speaking_v1/catalog.json` (в git файла нет). |
| Наличие таблицы `speaking_attempts`, эндпоинта `POST /practice/speaking/attempts` и флага `speaking_assessment_available=False`. | Выбранный формат URL/ключей объектного хранилища для будущего `tts_audio_key` и TTS-провайдер. |
| Заглушка `SpeakingView` в iOS (`PracticeView.swift`) и отсутствие микрофона/STT/AI в веб-клиенте. | Архитектура будущего runtime-контроллера диалога, параметры VAD/пауз и критерии AI-оценивания. |

---

## 7. Правила маршрутизации для Intro Scenario (`00_intro_work_study_hometown.json`)

Вступительный сценарий служит тёплым входом в разговор (целевой бюджет: **5–7 реплик** до плавного перехода к первой тематической лестнице). Поля `branch` недостаточно без явных правил переходов после `fork`.

### Граф базовых переходов

1. **Старт (`greeting` → `fork`):**
   - Lua всегда начинает с `intro_greeting_01` (`branch: "greeting"`).
   - Получив короткую реакцию на приветствие, переходит к `intro_fork_01` (`branch: "fork"`): вопрос о том, работает ли пользователь или учится.
2. **Обработка ответа на `fork` (`intro_fork_01`):**
   - **Случай A — только работа (`work`)** *(например: «I work as an accountant», «I'm in IT»)*:
     - Переход в ветку `work`: `intro_work_01` → затем 1–2 адаптивных вопроса (`intro_work_02` при коротком ответе / `intro_work_03` или `intro_work_04` при уверенном ответе; максимум **3** вопроса в ветке).
     - Далее переход в `hometown_home`.
   - **Случай B — только учёба (`study`)** *(например: «I'm a student», «I'm doing a master's in biology»)*:
     - Переход в ветку `study`: `intro_study_01` → затем 1–2 адаптивных вопроса (`intro_study_02` / `intro_study_03` / `intro_study_04`; максимум **3** вопроса в ветке).
     - Далее переход в `hometown_home`.
   - **Случай C — и работа, и учёба (`both`)** *(например: «I study at university and work part-time»)*:
     - Переход в основную (первую упомянутую или ведущую) ветку на **1–2 вопроса** (по умолчанию `work`: `intro_work_01`, опционально `intro_work_02`), затем **1 комплементарный вопрос** из второй ветки (`intro_study_01` или `intro_study_02`).
     - Ограничение: суммарно не более **3** вопросов по `work + study`, без дублирования одного и того же угла (например, не задавать подряд `intro_work_03` и `intro_study_03` о трудностях).
     - Далее переход в `hometown_home` (2 вопроса).
   - **Случай D — ни то ни другое (`neither`)** *(например: «I'm looking for a job right now», «I'm on maternity leave / retired / taking a gap year»)*:
     - Lua тепло принимает ответ, **пропускает** ветки `work` и `study` целиком и сразу переходит в `hometown_home` (**2–3 вопроса**), чтобы не создавать неловкости.
   - **Случай E — неоднозначный, неразборчивый или слишком короткий ответ (`ambiguous`)** *(например: «Yes», «Maybe», «Not really»)*:
     - Lua использует **1** мягкое уточнение (`gentle_probe` к `intro_fork_01`).
     - Если после 1 уточнения статус понятен → маршрутизация по случаям A–D.
     - Если ответ снова неясен или уклончив → ветки `work` и `study` **пропускаются**, Lua переходит в нейтральную ветку `hometown_home` (**2–3 вопроса**).
3. **Завершение `hometown_home` и выход из Intro (`handoff_rule`):**
   - В ветке `hometown_home` Lua задаёт 2–3 вопроса (начиная с `intro_hometown_01`, затем `intro_hometown_02` и при необходимости `intro_hometown_03` или `intro_hometown_04`).
   - Как только пройдены `hometown_home` и достигнут бюджет **5–7 реплик** (либо собрано достаточно первичного контекста и разогрет темп речи), Lua завершает Intro и открывает первую тематическую лестницу через её нейтральный `entry_bridge` (в пилоте — `01_free_time_and_lifestyle`).
4. **Пропуск уже отвеченных тем (`skip_if_already_answered`):**
   - Если в предыдущих репликах ученик уже явно раскрыл один из слотов (`occupation_status`, `job_or_major_title`, `location_city`, `free_time_activity`), Lua кратко подтверждает услышанное и пропускает соответствующие вопросы (`intro_fork_01`, `intro_work_01`/`intro_study_01`, `intro_hometown_01`, `free_time_q01`). При раннем закрытии слотов допускается переход к лестнице за 3–5 ходов без искусственного дотягивания до 5–7.
