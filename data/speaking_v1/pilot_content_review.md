# ALUA SPEAKING V1 — PILOT CONTENT QUALITY REVIEW

**Дата ревью:** 2026-12-08  
**Проверенные артефакты (read-only):**
- `data/speaking_v1/00_intro_work_study_hometown.json` (`14` вопросов, `version: 1.0.0`, `status: draft`)
- `data/speaking_v1/01_free_time_and_lifestyle.json` (`14` вопросов, `version: 1.0.0`, `status: draft`)
- `data/speaking_v1/schemas/intro_scenario.schema.json`
- `data/speaking_v1/schemas/topic_ladder.schema.json`
- База сравнения: `web/src/features/speaking/content.json` (`517` готовых редакционных вопросов) и `data/speaking_v1/audit_speaking_existing.md`

**Режим:** только анализ и отчёт. Ни один JSON-файл, схема, скрипт или production-компонент не модифицировался.

---

## 1. Полная выгрузка всех 28 пилотных вопросов (без сокращений)

### Таблица 1A. Intro Scenario — `00_intro_work_study_hometown.json` (14 вопросов)

> Примечание: в схеме `intro_scenario.schema.json` поля `cognitive_fn` и `elicitable_skills` не предусмотрены (отмечены как `—`).

| ID | `branch` | `cognitive_fn` | `text` (полный текст) | `gentle_probe` (полный текст) | `elicitable_skills` |
|---|---|---|---|---|---|
| `intro_greeting_01` | `greeting` | `—` | Hi there, I'm Lua! It's really nice to meet you — how has your day been going so far? | Even just a quick word is fine — has it been a busy day or a fairly relaxed one? | `—` |
| `intro_fork_01` | `fork` | `—` | Before we dive in, tell me a little about yourself — are you working at the moment, or are you studying? | And if you're doing both, or taking a break right now, feel free to tell me about that too. | `—` |
| `intro_work_01` | `work` | `—` | What kind of work do you do, and what does a typical day look like for you? | What are one or two main tasks you usually handle? | `—` |
| `intro_work_02` | `work` | `—` | What do you enjoy most about your job? | Is it the work itself, the people around you, or something else? | `—` |
| `intro_work_03` | `work` | `—` | What part of your work tends to be the most challenging? | How do you usually deal with that when it comes up? | `—` |
| `intro_work_04` | `work` | `—` | Do you see yourself staying in this field for the next few years, or would you like to try something different? | What appeals to you about that direction? | `—` |
| `intro_study_01` | `study` | `—` | What are you studying right now, and what drew you to that subject? | Was it something you were always curious about, or did you discover it later? | `—` |
| `intro_study_02` | `study` | `—` | Which part of your classes or coursework do you find most engaging? | Could you give me an example of a topic or project you liked? | `—` |
| `intro_study_03` | `study` | `—` | What do you find most demanding about being a student at the moment? | Is it managing deadlines, exams, or something else? | `—` |
| `intro_study_04` | `study` | `—` | What kind of path are you hoping to follow once you finish your studies? | Do you already have a specific role or goal in mind? | `—` |
| `intro_hometown_01` | `hometown_home` | `—` | Let's talk a bit about where you live — how would you describe your hometown or current city to someone who has never been there? | Is it more of a lively place or quite calm and quiet? | `—` |
| `intro_hometown_02` | `hometown_home` | `—` | What do you like best about the neighbourhood or area you live in right now? | Are there any local spots or conveniences you really appreciate? | `—` |
| `intro_hometown_03` | `hometown_home` | `—` | Has the place where you live changed much over the last few years? | For example, have you noticed new buildings, cafés, or changes in traffic? | `—` |
| `intro_hometown_04` | `hometown_home` | `—` | If you could improve one thing about your home or local area, what would it be? | How would that make daily life better for you? | `—` |

### Таблица 1B. Topic Ladder — `01_free_time_and_lifestyle.json` (14 вопросов)

| ID | `task_type` | `cognitive_fn` | `text` (полный текст) | `gentle_probe` (полный текст) | `elicitable_skills` |
|---|---|---|---|---|---|
| `free_time_q01` | `personal_brief` | `describe` | When you finish everything you have to do for the day, how do you usually like to unwind? | Do you tend to do something quiet at home, or head out for a bit? | `habitual_present`, `everyday_lexis`, `personal_preference` |
| `free_time_q02` | `personal_brief` | `describe` | What does a good weekend usually look like for you? | Do you like keeping it planned out, or just seeing how you feel? | `habitual_present`, `everyday_lexis`, `basic_cohesion` |
| `free_time_q03` | `personal_brief` | `narrate` | Have you picked up any new hobby or interest over the past year? | What first caught your attention about it, or is there something you've been wanting to try? | `past_narration`, `everyday_lexis`, `basic_cohesion` |
| `free_time_q04` | `personal_explain` | `compare` | Do you usually recharge better by spending time on your own or being around other people? | What is it about that setting that helps you feel rested? | `personal_preference`, `giving_reasons`, `contrasting_perspectives` |
| `free_time_q05` | `personal_explain` | `reason` | What makes it hard for you to protect your personal time during a busy week? | Is there one habit or obligation that tends to eat into your evenings? | `giving_reasons`, `cause_and_effect`, `basic_cohesion` |
| `free_time_q06` | `personal_explain` | `compare` | How have your favourite ways to relax changed compared to when you were younger? | What used to excite you back then that feels different now? | `past_present_comparison`, `past_narration`, `descriptive_detail` |
| `free_time_q07` | `personal_explain` | `evaluate` | Do you feel that screens and phones help you switch off, or do they actually make it harder to rest? | Can you think of a moment when stepping away from your phone felt good? | `reflective_evaluation`, `giving_reasons`, `everyday_lexis` |
| `free_time_q08` | `personal_explain` | `speculate` | If you suddenly had an extra free afternoon every week, how would you use it? | Would you put it toward a personal project, health, or pure rest? | `conditional_hypothetical`, `future_speculation`, `personal_preference` |
| `free_time_q09` | `extended_monologue` | `narrate` | I'd love to hear a longer story from you now — take a few seconds to think if you need to. Could you tell me about a day off or a short break that left you feeling genuinely recharged? You could share where you were, what you spent your time doing, and why it stood out from an ordinary day. | No rush at all — start with where you were and what made that day feel different. | `sustained_discourse`, `story_structure`, `past_narration`, `descriptive_detail`, `reflective_evaluation` |
| `free_time_q10` | `extended_monologue` | `describe` | Whenever you're ready — feel free to pause and gather your thoughts — tell me about an activity or regular habit that plays an important role in your lifestyle. You might describe how you got into it, what it looks like in practice, and how it affects your mood or energy. | Take your time — even a simple daily ritual like walking, cooking, or reading works great. | `sustained_discourse`, `descriptive_detail`, `giving_reasons`, `reflective_evaluation` |
| `free_time_q11` | `abstract_argument` | `compare` | Looking beyond your own routine, how do you think the way people spend their downtime today differs from twenty or thirty years ago? | Has convenience made leisure richer, or more passive? | `contrasting_perspectives`, `past_present_comparison`, `abstract_lexis` |
| `free_time_q12` | `abstract_argument` | `reason` | Why do so many adults feel guilty about doing nothing, even when they genuinely need rest? | Do you think workplace culture or social expectations play a bigger role? | `cause_and_effect`, `abstract_lexis`, `hedging_and_nuance` |
| `free_time_q13` | `abstract_argument` | `evaluate` | Should cities invest more public money in parks and community spaces, or are there more urgent priorities for improving residents' quality of life? | How might better public spaces affect people who can't afford private clubs or gyms? | `societal_evaluation`, `contrasting_perspectives`, `hedging_and_nuance`, `abstract_lexis` |
| `free_time_q14` | `abstract_argument` | `speculate` | As automation and flexible schedules become more common, how might people's relationship with work and leisure evolve over the next decade? | Do you imagine people actually having more free time, or filling it with new kinds of busyness? | `future_speculation`, `cause_and_effect`, `hedging_and_nuance`, `abstract_lexis` |

---

## 2. Составные (double-barrelled) вопросы и предложения по разделению

### 2.1. Явные double-barrelled вопросы (требуют разделения)

1. **`intro_work_01`**
   - **Сейчас (`text`):** *"What kind of work do you do, and what does a typical day look like for you?"*
   - **Сейчас (`gentle_probe`):** *"What are one or two main tasks you usually handle?"*
   - **Проблема:** в одном голосовом ходе задаются две отдельные речевые задачи — назвать сферу/профессию и описать рутину рабочего дня. Слабый ученик часто отвечает только на первую часть («I work in bank») и забывает вторую, либо путается от длины вопроса.
   - **Предложение по исправлению:**
     - `text`: `"What kind of work do you do at the moment?"`
     - `gentle_probe`: `"What does a typical day look like for you — for example, one or two main tasks you usually handle?"`

2. **`intro_study_01`**
   - **Сейчас (`text`):** *"What are you studying right now, and what drew you to that subject?"*
   - **Сейчас (`gentle_probe`):** *"Was it something you were always curious about, or did you discover it later?"*
   - **Проблема:** аналогичное склеивание двух разных задач — фактического ответа (специальность/предмет) и объяснения мотивации в прошлом (*what drew you to that subject*).
   - **Предложение по исправлению:**
     - `text`: `"What are you studying right now?"`
     - `gentle_probe`: `"What first drew you to that subject — was it something you were always curious about?"`

### 2.2. Пограничные и скрыто-составные формулировки (желательно доработать)

3. **`intro_fork_01`**
   - **Сейчас (`text`):** *"Before we dive in, tell me a little about yourself — are you working at the moment, or are you studying?"*
   - **Проблема:** вводная фраза *"tell me a little about yourself"* звучит как приглашение к свободной самопрезентации (где ученик легко рассказывает сразу о работе, городе и увлечениях), после чего узкий вопрос *"are you working or studying?"* звучит неестественно, а дальнейшие вопросы Intro рискуют повторяться.
   - **Предложение по исправлению:**
     - `text`: `"To get started, are you working at the moment, or are you studying?"` (оставив текущий `gentle_probe` без изменений).

4. **`free_time_q03`** *(асимметрия в `gentle_probe`)*
   - **Сейчас (`text`):** *"Have you picked up any new hobby or interest over the past year?"*
   - **Сейчас (`gentle_probe`):** *"What first caught your attention about it, or is there something you've been wanting to try?"*
   - **Проблема:** сам `text` — закрытый вопрос «да/нет». Если ученик отвечает *"No, not really"*, то первая половина `gentle_probe` (*"What first caught your attention about it..."*) отсылает к несуществующему хобби и звучит нелогично при озвучивании.
   - **Предложение по исправлению:**
     - Вариант А (чистый универсальный probe): `"If not, is there something you've been wanting to try — or if you did, what caught your attention about it?"`
     - Вариант Б (ещё естественнее для голоса): переформулировать сам `text` в открытый/гибридный без `Yes/No`-ловушки: `"Have you tried anything new in your free time over the past year, or is there a hobby you've been meaning to pick up?"`, а `gentle_probe` сделать коротким: `"Even something small like cooking a new recipe or learning a few words of a language counts — what appeals to you about it?"`

### 2.3. Проверено и НЕ является проблемным double-barrelled
- **Альтернативы выбора «A или B»** (`intro_work_04`, `free_time_q04`, `free_time_q07`, `free_time_q13`): задают одну цельную задачу сравнения/оценки.
- **`intro_greeting_01`** (*"Hi there, I'm Lua! It's really nice to meet you — how has your day been going so far?"*): содержит одно приветствие и один вопрос.
- **`free_time_q09` и `free_time_q10`** (`extended_monologue`): содержат по 3 встроенных речевых ориентира (*where / what / why* и *how you got into it / what it looks like / how it affects you*), что требуется форматом монолога.

---

## 3. Проверка маршрутизации Intro и правило пропуска (`skip_if_already_answered`)

### 3.1. Выявленный пробел в текущих `routing_rules`
В `00_intro_work_study_hometown.json` описаны переходы `greeting → fork → (work | study | both | neither | ambiguous) → hometown_home → topic_ladder`, но **полностью отсутствует механизм пропуска уже раскрытых фактов**.

Если на `intro_greeting_01` (или на `intro_fork_01` с формулировкой *"tell me a little about yourself"*) ученик ответит развёрнуто:
> *"Hi Lua! Today was pretty hectic — I'm a QA engineer here in Almaty, we had a release all morning, so right now I just want to hit the gym and relax."*

то по буквальным правилам текущего JSON Lua всё равно пойдёт в `intro_fork_01` («работаете или учитесь?»), затем в `intro_work_01` («какая у вас работа?»), а позже в `intro_hometown_01` («опишите город») и `free_time_q01` («как отдыхаете после дня»). Для пользователя это выглядит так, будто собеседник его не слушал.

### 3.2. Декларативное правило `skip_if_already_answered` (спецификация для будущего контроллера)

Добавить в `routing_rules` декларативный блок `skip_if_already_answered` с перечнем извлечённых слотов контекста (`covered_slots`) и действием пропуска:

1. **`occupation_status` уже раскрыт в `greeting`** *(ученик ясно назвал, что работает / учится / делает и то и другое / в перерыве)*:
   - **Действие:** пропустить `intro_fork_01` и сразу перейти в соответствующую ветку (`work`, `study`, `both` или `hometown_home` для `neither`), дав короткое устное подтверждение (*"Sounds like a busy day in QA — ... "*).
2. **`job_or_major_title` / базовый контекст уже раскрыты** *(ученик назвал профессию/сферу или специальность/факультет)*:
   - **Действие:** пропустить вводный `intro_work_01` (или `intro_study_01`) и сразу задать уточняющий вопрос следующего слоя (`intro_work_02` о том, что нравится, или `intro_work_03` о сложностях; аналогично `intro_study_02`/`03`).
   - *Примечание:* при разделении `intro_work_01` (см. п. 2.1) пропуск срабатывает ещё чище — сам факт работы уже понятен, а про типичный день можно спросить только если ученик его не описал.
3. **`location_city` + описание места уже раскрыты** *(ученик назвал город и кратко его охарактеризовал)*:
   - **Действие:** пропустить `intro_hometown_01` и начать ветку `hometown_home` с `intro_hometown_02` (что нравится в районе), `intro_hometown_03` (изменения) или `intro_hometown_04` (что улучшить).
4. **`free_time_activity` уже подробно раскрыт во время Intro** *(например, ученик подробно рассказал о вечерних тренировках или чтении)*:
   - **Действие:** зафиксировать тег/слот перед переходом в `01_free_time_and_lifestyle`; при входе в лестницу **пропустить `free_time_q01`** и стартовать с `free_time_q02` (выходные), `free_time_q04` (один или с людьми) или `free_time_q05` (защита личного времени).
5. **Корректировка бюджета реплик:**
   - В `target_turn_budget` (`min_turns: 5, max_turns: 7`) зафиксировать, что пропуски по `skip_if_already_answered` **не обязаны** добирать до `min_turns: 5` лишними вопросами: если ключевые слоты уже закрыты за 3–4 хода, Lua переходит в `topic_ladder` раньше.

---

## 4. Связность и естественность переходов (внутри `01` и на стыке `00 → 01`)

### 4.1. Внутри `01_free_time_and_lifestyle.json`

В целом лестница выстроена логично: есть плавная эскалация от `personal_brief` (`q01–q03`) к `personal_explain` (`q04–q08`), два `extended_monologue` (`q09–q10`) и `abstract_argument` (`q11–q14`). Но обнаружены **4 скрытых смысловых пересечения / риска**:

1. **Кластер «отдых и перезагрузка» (`free_time_q01`, `q04`, `q06`, `q07`):**
   - `q01`: *how do you usually like to unwind?*
   - `q04`: *recharge better by spending time on your own or being around other people?*
   - `q06`: *favourite ways to relax changed compared to when you were younger?*
   - `q07`: *screens and phones help you switch off, or make it harder to rest?*
   - **Риск:** все 4 вопроса вращаются вокруг слова «как вы отдыхаете/перезагружаетесь». Когнитивные функции различаются (`describe / compare / evaluate`), но если контроллер выберет 3 из них подряд (например, `q01 → q04 → q06`), у ученика появится ощущение, что он повторяет одни и те же хобби по кругу.
   - **Рекомендация:** чередовать с вопросами про выходные (`q02`), новое увлечение (`q03`), дефицит времени (`q05`) и гипотетический свободный день (`q08`), ограничивая выбор до 1–2 вопросов из кластера «отдых».
2. **Близость `free_time_q01` ↔ `free_time_q02`:**
   - Оба имеют `personal_brief / describe`. Для среднего и сильного ученика достаточно задать **один** из них (`q01` для будних вечеров или `q02` для выходных).
3. **Вертикальные пары `q06 ↔ q11` и `q05 ↔ q12`:**
   - `q06` (как изменился ваш личный отдых с детства) и `q11` (как изменился досуг людей за 20–30 лет) имеют одну и ту же когнитивную функцию `compare` (прошлое vs настоящее).
   - `q05` (почему трудно защитить личное время) и `q12` (почему взрослые чувствуют вину за отдых) обе исследуют `reason` и тему перегруженности.
   - **Рекомендация:** это хорошая эскалация с личного уровня на абстрактный, но их нельзя ставить вплотную друг к другу — между ними должен быть монолог (`q09`/`q10`) или вопрос с другой осью (`q07`/`q08`/`q13`).
4. **Недостающая связка для `q09` vs `q10`:**
   - `q09` (разовый запоминающийся выходной/короткий отдых) и `q10` (регулярная привычка/ритуал в образе жизни) отлично дополняют друг друга как два разных варианта `extended_monologue`: `q09` лучше ложится на `narrate`, `q10` — на `describe` (доступнее для слабого ученика).

### 4.2. Переход `00_intro_work_study_hometown.json` → `01_free_time_and_lifestyle.json`

1. **Отсутствие входной связки (bridge) в `free_time_q01` / `free_time_q02`:**
   - Внутри Intro переходы смягчены словами *"Before we dive in..."* (`intro_fork_01`) и *"Let's talk a bit about where you live — ..."* (`intro_hometown_01`).
   - В `01_free_time_and_lifestyle.json` `free_time_q01` начинается сразу: *"When you finish everything you have to do for the day, how do you usually like to unwind?"* После `intro_hometown_04` (*"If you could improve one thing about your home or local area..."*) резкий скачок к вечернему отдыху звучит механически, если контроллер не добавляет короткую переходную реплику (*"That makes total sense. Shifting gears a little to your free time — ..."*).
2. **Скрытая коллизия `intro_hometown_04` ↔ `free_time_q13` (и будущей `03_cities_and_transport`):**
   - `free_time_q13`: *"Should cities invest more public money in parks and community spaces, or are there more urgent priorities for improving residents' quality of life?"*
   - Если в `intro_hometown_04` ученик только что предложил добавить в свой район больше парков или мест для отдыха, то `free_time_q13` через пару минут фактически спрашивает о том же самом, только в масштабе города.
   - Кроме того, этот вопрос пересекается с будущей лестницей `03_cities_and_transport` (городская среда, парки, качество жизни горожан), а в `anti_collision_tags` файла `01_free_time_and_lifestyle.json` сейчас нет тегов `urban_spaces`, `parks` или `city_planning`.

---

## 5. Три симуляции диалога строго на реальных ID

> **Допущение:** поскольку runtime-контроллер ещё не реализован (и не должен реализовываться на этом этапе), симуляции моделируют живое поведение Lua по описанным правилам `routing_rules` и адаптивной логике отбора по `task_type` / `cognitive_fn` / `gentle_probe`. Все ID и тексты Lua взяты **дословно** из двух пилотных JSON-файлов.

---

### Симуляция А — Ученик А (слабый уровень: короткие фразы с ошибками, паузы)

1. **Ход 1 — `intro_greeting_01` (`branch: greeting`)**
   - **Вопрос Lua:** *"Hi there, I'm Lua! It's really nice to meet you — how has your day been going so far?"*
   - **Ответ ученика:** *(пауза 2 сек)* *"Good. A little tired."*
   - **Почему выбран следующий шаг:** ученик ответил минимально, но контакт установлен (`greeting` выполнен); дополнительный `gentle_probe` не обязателен, чтобы не затягивать приветствие; переходим к `intro_fork_01`.
   - **Естественность перехода:** естественно.
   - **Проверенные задачи:** `greeting` (базовый контакт).

2. **Ход 2 — `intro_fork_01` (`branch: fork`)**
   - **Вопрос Lua:** *"Before we dive in, tell me a little about yourself — are you working at the moment, or are you studying?"*
   - **Ответ ученика:** *"I work."*
   - **Почему выбран следующий шаг:** ответ однозначно указывает на ветку `work`, поэтому `gentle_probe` не нужен; Lua переходит в `intro_work_01`.
   - **Естественность перехода:** естественно (но односложный ответ подтверждает, что вступление *"tell me a little about yourself"* для слабого ученика избыточно).
   - **Проверенные задачи:** `greeting`, `fork` (классификация `work`).

3. **Ход 3 — `intro_work_01` (`branch: work`) + срабатывание `gentle_probe`**
   - **Вопрос Lua:** *"What kind of work do you do, and what does a typical day look like for you?"*
   - **Ответ ученика:** *"I work in shop. Sell clothes."* *(молчит, не отвечает про типичный день)*
   - **Сработал `gentle_probe` (`intro_work_01`):** *"What are one or two main tasks you usually handle?"*
   - **Ответ ученика на probe:** *"I help people find size... and work on cash machine, um, cashier."*
   - **Почему выбран следующий шаг:** double-barrelled формулировка заставила ученика ответить только на первую часть; `gentle_probe` помог вытянуть `habitual_present` и простую бытовую лексику. Далее выбираем простой личный `intro_work_02` (минуя более абстрактный `intro_work_04`).
   - **Естественность перехода:** **шероховатость** — в `intro_work_01` сразу два вопроса, и после *"I work in shop"* ученик теряется, отвечая лишь наполовину.
   - **Проверенные задачи:** `greeting`, `fork`, `work` (описание роли и рутинных действий).

4. **Ход 4 — `intro_work_02` (`branch: work`)**
   - **Вопрос Lua:** *"What do you enjoy most about your job?"*
   - **Ответ ученика:** *"I like talk with people. My team is very friendly."*
   - **Почему выбран следующий шаг:** ученик уверенно дал 2 коротких предложения; достаточно 2 вопросов в ветке `work`, чтобы не перегружать Intro (`intro_work_03` и `04` пропускаем), и переходим в `hometown_home` (`intro_hometown_01`).
   - **Естественность перехода:** естественно.
   - **Проверенные задачи:** `greeting`, `fork`, `work` (выражение предпочтения).

5. **Ход 5 — `intro_hometown_01` (`branch: hometown_home`)**
   - **Вопрос Lua:** *"Let's talk a bit about where you live — how would you describe your hometown or current city to someone who has never been there?"*
   - **Ответ ученика:** *"I live in Shymkent. It is big city and very warm weather."*
   - **Почему выбран следующий шаг:** ответ понятный, но короткий; для закрепления `hometown_home` (минимум 2 вопроса по `handoff_rule`) выбираем конкретный и простой `intro_hometown_02` (пропускаем более сложный временной `intro_hometown_03` и условный `intro_hometown_04`).
   - **Естественность перехода:** естественно.
   - **Проверенные задачи:** `greeting`, `fork`, `work`, `hometown_home` (базовое описание места).

6. **Ход 6 — `intro_hometown_02` (`branch: hometown_home`)**
   - **Вопрос Lua:** *"What do you like best about the neighbourhood or area you live in right now?"*
   - **Ответ ученика:** *"Near my house there is park and many food shop. Very comfortable."*
   - **Почему выбран следующий шаг:** пройдены 6 ходов Intro (в рамках `target_turn_budget: 5–7`), ученик разогрелся; пора переходить в тематическую лестницу `01_free_time_and_lifestyle`, начиная со стартового `personal_brief` (`free_time_q01`).
   - **Естественность перехода:** естественно внутри Intro.
   - **Проверенные задачи:** `greeting`, `fork`, `work`, `hometown_home` (описание района).

7. **Ход 7 (стык Intro → Ladder) — `free_time_q01` (`personal_brief | describe`) + `gentle_probe`**
   - **Вопрос Lua:** *"When you finish everything you have to do for the day, how do you usually like to unwind?"*
   - **Ответ ученика:** *(пауза)* *"Sorry, what mean unwind?"* или *"I just sleep."*
   - **Сработал `gentle_probe` (`free_time_q01`):** *"Do you tend to do something quiet at home, or head out for a bit?"*
   - **Ответ ученика на probe:** *"Stay at home. Watch YouTube and drink tea."*
   - **Почему выбран следующий шаг:** слово *unwind* и отсутствие переходной фразы после вопроса про район сбили слабого ученика; `gentle_probe` сразу дал понятную опору. Чтобы закрепить базовый `personal_brief`, даём следующий конкретный вопрос `free_time_q02` (про выходные).
   - **Естественность перехода:** **шероховатость** — во-первых, резкий переход от района проживания к вечернему досугу без фразы-мостика; во-вторых, глагол *unwind* для уровня A2/B1 может требовать моментальной подсказки (что отчасти спасает `gentle_probe`).
   - **Проверенные задачи:** Intro завершён + `personal_brief / describe` (`habitual_present`, `everyday_lexis`, `personal_preference`).

8. **Ход 8 — `free_time_q02` (`personal_brief | describe`)**
   - **Вопрос Lua:** *"What does a good weekend usually look like for you?"*
   - **Ответ ученика:** *"On Saturday I sleep late. Then I meet my friend in cafe, we eat and talk."*
   - **Почему выбран следующий шаг:** ученик успешно выдал связный короткий рассказ в настоящем времени; можно осторожно поднять ступень до `personal_explain` с простым выбором A/B — `free_time_q04` (один или с людьми), избегая сложной лексики `q05`/`q07`.
   - **Естественность перехода:** естественно (идёт продолжение темы отдыха, логично от вечера к выходным, ученик сам упомянул встречу с другом).
   - **Проверенные задачи:** + `basic_cohesion` (`personal_brief / describe`).

9. **Ход 9 — `free_time_q04` (`personal_explain | compare`)**
   - **Вопрос Lua:** *"Do you usually recharge better by spending time on your own or being around other people?"*
   - **Ответ ученика:** *"With friends. Because alone is boring for me, I feel more happy when we talk."*
   - **Почему выбран следующий шаг:** ученик дал причину (*because*), но ответ всё ещё короткий. Вместо абстрактного блока `q11–q14` предлагаем более доступный из двух `extended_monologue` — `free_time_q10` (про привычку/ритуал, который легче описать в настоящем времени, чем прошедший рассказ `q09`), чтобы проверить способность к более длинной речи без давления.
   - **Естественность перехода:** естественно (особенно с учётом предыдущего упоминания друга в кафе).
   - **Проверенные задачи:** + `personal_explain / compare` (`giving_reasons`, `contrasting_perspectives`).

10. **Ход 10 — `free_time_q10` (`extended_monologue | describe`) + `gentle_probe`**
    - **Вопрос Lua:** *"Whenever you're ready — feel free to pause and gather your thoughts — tell me about an activity or regular habit that plays an important role in your lifestyle. You might describe how you got into it, what it looks like in practice, and how it affects your mood or energy."*
    - **Ответ ученика:** *(пауза 4 сек)* *"Um... I don't know... maybe walking?"*
    - **Сработал `gentle_probe` (`free_time_q10`):** *"Take your time — even a simple daily ritual like walking, cooking, or reading works great."*
    - **Ответ ученика на probe:** *"Yes, walking in evening! My friend tell me walk is good for health. After work I walk thirty minute in park near house. It make me feel not so tired and sleep better."*
    - **Почему завершение / следующий шаг:** ученик раскрыл все 3 ориентира простыми средствами; уровень `abstract_argument` (`q11–q14`) в этой сессии не открывается (или завершается мягким прощанием), так как предел связной речи уже подтверждён.
    - **Естественность перехода:** естественно, `gentle_probe` отлично снял страх «большого вопроса».
    - **Проверенные задачи:** + `extended_monologue / describe` (`sustained_discourse`, `descriptive_detail`, `giving_reasons`, `reflective_evaluation`). Не проверены: `narrate`, `speculate`, `abstract_argument`.

---

### Симуляция Б — Ученик Б (средний уровень: B1+/B2-, иногда затрудняется или отвечает уклончиво)

1. **Ход 1 — `intro_greeting_01` (`branch: greeting`)**
   - **Вопрос Lua:** *"Hi there, I'm Lua! It's really nice to meet you — how has your day been going so far?"*
   - **Ответ ученика:** *"Hi! Pretty busy actually, I just got back from a morning lecture and now I'm catching up on some emails."*
   - **Почему выбран следующий шаг:** по текущим правилам Lua обязана задать `intro_fork_01`.
   - **Естественность перехода:** допустимо, но уже видна **шероховатость**: ученик упомянул *lecture* (учёба) и *emails* (возможно, подработка/стажировка), и прямой вопрос «работаете или учитесь?» звучит чуть формально.
   - **Проверенные задачи:** `greeting`.

2. **Ход 2 — `intro_fork_01` (`branch: fork`)**
   - **Вопрос Lua:** *"Before we dive in, tell me a little about yourself — are you working at the moment, or are you studying?"*
   - **Ответ ученика:** *"Well, mainly I'm a third-year student, though I also help out at a small marketing agency a few hours a week, so kind of both."*
   - **Почему выбран следующий шаг:** срабатывает правило `both` (до 3 вопросов суммарно; по факту ученик выделил учёбу как основную — `mainly I'm a third-year student`, но в JSON по умолчанию приоритет `work`, если не учитывать маркер «первой/основной ветки»). Пусть Lua идёт по основной названной ветке `study`: `intro_study_01`.
   - **Естественность перехода:** естественно (используется текущее уточнение).
   - **Проверенные задачи:** `greeting`, `fork` (`both`, основная `study`).

3. **Ход 3 — `intro_study_01` (`branch: study`)**
   - **Вопрос Lua:** *"What are you studying right now, and what drew you to that subject?"*
   - **Ответ ученика:** *"I'm studying business communication. Um, I guess I chose it because I liked media and didn't want too much heavy maths."*
   - **Почему выбран следующий шаг:** ученик ответил на обе части, но довольно коротко. Переходим к сложностям студенческой жизни `intro_study_03` (минуя `02`, чтобы оставить место для 1 комплементарного вопроса о работе по правилу `both`).
   - **Естественность перехода:** **лёгкая шероховатость** — вопрос двойной, ученик на вторую часть отвечает сбивчиво (*"I guess... because..."*), не раскрывая детали.
   - **Проверенные задачи:** `greeting`, `fork`, `study` (предмет и причина выбора).

4. **Ход 4 — `intro_study_03` (`branch: study`) + комплементарный `intro_work_02` (`branch: work`)**
   - **Вопрос Lua (`intro_study_03`):** *"What do you find most demanding about being a student at the moment?"*
   - **Ответ ученика:** *"Probably balancing group projects with my part-time shift — everyone has a different schedule."*
   - **Следующий шаг (`intro_work_02`):** *"What do you enjoy most about your job?"* *(комплементарный вопрос из второй ветки без повтора вопроса о трудностях)*
   - **Ответ ученика:** *"I like seeing real campaigns go live, it feels more practical than textbooks."*
   - **Почему выбран следующий шаг:** лимит `max_branch_questions: 3` для `both` достигнут (`intro_study_01`, `intro_study_03`, `intro_work_02`). Переходим в `hometown_home`: `intro_hometown_01`.
   - **Естественность перехода:** естественно (`intro_work_02` хорошо перекликнулся с упоминанием *part-time shift*).
   - **Проверенные задачи:** `study` + `work` (причина трудностей, сравнение практики и теории).

5. **Ход 5 — `intro_hometown_01` → `intro_hometown_03` (`branch: hometown_home`)**
   - **Вопрос Lua (`intro_hometown_01`):** *"Let's talk a bit about where you live — how would you describe your hometown or current city to someone who has never been there?"*
   - **Ответ ученика:** *"I live in Astana. It's quite modern, very windy in winter, and the streets are really wide."*
   - **Следующий шаг (`intro_hometown_03`):** *"Has the place where you live changed much over the last few years?"*
   - **Ответ ученика:** *"Yes, a lot of new residential blocks appeared, and more coffee shops on every corner."*
   - **Почему выбран следующий шаг:** достигнут бюджет Intro (`7` вопросов); переходим в `01_free_time_and_lifestyle`, начав с `free_time_q01`.
   - **Естественность перехода:** естественно внутри `hometown_home`.
   - **Проверенные задачи:** `hometown_home` (описание + изменения во времени).

6. **Ход 6 (стык Intro → Ladder) — `free_time_q01` (`personal_brief | describe`)**
   - **Вопрос Lua:** *"When you finish everything you have to do for the day, how do you usually like to unwind?"*
   - **Ответ ученика:** *"Honestly, I usually end up scrolling on my phone for an hour, even though I mean to read or stretch."*
   - **Почему выбран следующий шаг:** ученик отвечает уверенно на уровне `personal_brief`; проверим короткую наррацию из `personal_brief` — `free_time_q03` (новое хобби за год), чтобы не дублировать тему выходных (`q02`).
   - **Естественность перехода:** внутри лестницы естественно (на входе в `q01` — стандартная необходимость в короткой фразе-мостике после Astana).
   - **Проверенные задачи:** + `personal_brief / describe` (`habitual_present`, `everyday_lexis`, `personal_preference`).

7. **Ход 7 — `free_time_q03` (`personal_brief | narrate`) + срабатывание `gentle_probe`**
   - **Вопрос Lua:** *"Have you picked up any new hobby or interest over the past year?"*
   - **Ответ ученика:** *"Hmm, not really. Between university and work I barely have time for new stuff."*
   - **Сработал `gentle_probe` (`free_time_q03`):** *"What first caught your attention about it, or is there something you've been wanting to try?"*
   - **Ответ ученика на probe:** *"Oh, well I didn't start anything yet, but I'd like to try pottery or maybe bouldering."*
   - **Почему выбран следующий шаг:** ответ на `q03` был закрытым «нет»; теперь отсылка к скроллингу из хода 6 позволяет очень естественно задать `free_time_q07` (`personal_explain | evaluate` про экраны и телефоны).
   - **Естественность перехода:** **явная шероховатость в `gentle_probe` у `free_time_q03`** — после ответа *"not really"* начало *"What first caught your attention about it..."* звучит так, будто Lua не расслышала отрицание; исправляется перестановкой клауз (см. п. 2.2).
   - **Проверенные задачи:** + попытка `narrate` (сдвинулась в желание на будущее).

8. **Ход 8 — `free_time_q07` (`personal_explain | evaluate`)**
   - **Вопрос Lua:** *"Do you feel that screens and phones help you switch off, or do they actually make it harder to rest?"*
   - **Ответ ученика:** *"Harder to rest, definitely. It feels like relaxing at first, but my brain stays awake because of short videos."*
   - **Почему выбран следующий шаг:** ученик дал хорошую личную оценку с объяснением причины; теперь проверяем связную речь в `extended_monologue` (`free_time_q09` — рассказ об одном восстанавливающем выходном, что также закрывает недопроверенный `past_narration`).
   - **Естественность перехода:** очень естественно (тематически продолжает ответ из хода 6).
   - **Проверенные задачи:** + `personal_explain / evaluate` (`reflective_evaluation`, `giving_reasons`).

9. **Ход 9 — `free_time_q09` (`extended_monologue | narrate`)**
   - **Вопрос Lua:** *"I'd love to hear a longer story from you now — take a few seconds to think if you need to. Could you tell me about a day off or a short break that left you feeling genuinely recharged? You could share where you were, what you spent your time doing, and why it stood out from an ordinary day."*
   - **Ответ ученика:** *"Last month my friends and I went to the mountains for one day without good signal. We walked along a trail, made sandwiches by the river, and just talked. It stood out because nobody checked their messages for six hours, and I slept really well that night."*
   - **Почему выбран следующий шаг:** все 3 ориентира закрыты; время аккуратно проверить вход на уровень `abstract_argument` с более конкретно-наглядного вопроса `free_time_q11` (сравнение прошлого и настоящего).
   - **Естественность перехода:** естественно (тема «отдых без телефона» логично перетекла в монолог).
   - **Проверенные задачи:** + `extended_monologue / narrate` (`sustained_discourse`, `story_structure`, `past_narration`, `descriptive_detail`).

10. **Ход 10 — `free_time_q11` (`abstract_argument | compare`) + `gentle_probe`**
    - **Вопрос Lua:** *"Looking beyond your own routine, how do you think the way people spend their downtime today differs from twenty or thirty years ago?"*
    - **Ответ ученика:** *"Well, before there was no internet, so people went outside more or visited neighbours. Now everything is on TV or phone. That's the main difference I think."*
    - **Сработал `gentle_probe` (`free_time_q11`):** *"Has convenience made leisure richer, or more passive?"*
    - **Ответ ученика на probe:** *"A bit more passive, probably, because you don't need to plan anything — you just click and watch."*
    - **Итог симуляции:** на `abstract_argument` ученику понадобилась подсказка для аналитического обобщения (`gentle_probe`), после чего он дал точную оценочную формулировку; на этом лестницу можно завершать или дать один опциональный `q12`.
    - **Естественность перехода:** естественно.
    - **Проверенные задачи:** + `abstract_argument / compare` (`contrasting_perspectives`, `past_present_comparison`, частично `abstract_lexis`).

---

### Симуляция В — Ученик В (сильный уровень: B2+/C1, развёрнутые структурированные ответы)

1. **Ход 1 — `intro_greeting_01` (`branch: greeting`)**
   - **Вопрос Lua:** *"Hi there, I'm Lua! It's really nice to meet you — how has your day been going so far?"*
   - **Ответ ученика:** *"Hi Lua, it's been productive so far! I'm a product analyst at a fintech company here in Almaty, and we finally wrapped up a huge quarterly review this morning, so I'm actually feeling relieved."*
   - **Почему выбран следующий шаг:**
     - **По текущим `routing_rules` (без `skip_if_already_answered`):** Lua перешла бы на `intro_fork_01` («работаете или учитесь?»), что было бы **грубым повтором**.
     - **С предлагаемым правилом `skip_if_already_answered`:** слоты `occupation_status=work`, `job_or_major_title=product analyst`, `location_city=Almaty` уже заполнены → пропускаем `intro_fork_01` и `intro_work_01` и переходим сразу к глубинному вопросу `intro_work_03` (сложности).
   - **Естественность перехода:** без правила пропуска — **серьёзная шероховатость**; с правилом пропуска — максимально естественно.
   - **Проверенные задачи:** `greeting` + первичная калибровка беглости и лексики.

2. **Ход 2 — `intro_work_03` (`branch: work`)**
   - **Вопрос Lua:** *"What part of your work tends to be the most challenging?"*
   - **Ответ ученика:** *"Translating messy data into a clear recommendation for stakeholders who want simple yes-or-no answers — balancing nuance with speed is always tricky."*
   - **Почему выбран следующий шаг:** высокий уровень аргументации; переходим к прогностическому `intro_work_04` (карьерные планы), пропуская базовый `intro_work_02`.
   - **Естественность перехода:** естественно.
   - **Проверенные задачи:** `work` (анализ трудностей).

3. **Ход 3 — `intro_work_04` (`branch: work`)**
   - **Вопрос Lua:** *"Do you see yourself staying in this field for the next few years, or would you like to try something different?"*
   - **Ответ ученика:** *"I'd like to stay close to analytics, though perhaps move toward strategy or product leadership once I build a bit more domain depth."*
   - **Почему выбран следующий шаг:** слот `location_city` уже назван (Almaty), но без описания района/запроса на оценку; пропускаем вводный `intro_hometown_01` и сразу задаём более содержательный условный вопрос `intro_hometown_04` (что бы улучшили).
   - **Естественность перехода:** естественно.
   - **Проверенные задачи:** `work` (будущие планы и оценка).

4. **Ход 4 — `intro_hometown_04` (`branch: hometown_home`)**
   - **Вопрос Lua:** *"If you could improve one thing about your home or local area, what would it be?"*
   - **Ответ ученика:** *"Definitely air quality and connected green spaces — we have nice foothills, but everyday parks and walkable corridors in the lower city need way more investment."*
   - **Почему выбран следующий шаг:** Intro закрыт емко и без избыточности за 4 хода; переходим к лестнице `01_free_time_and_lifestyle`. Ученик демонстрирует уровень C1, поэтому пропускаем тривиальные `personal_brief` (`q01–q03`) и входим сразу в `personal_explain` с более глубоким вопросом `free_time_q05` (как защищать личное время на фоне напряжённой работы).
   - **Естественность перехода:** естественно (и учитывает тему напряжённого квартального отчёта из хода 1).
   - **Проверенные задачи:** `hometown_home` (условная оценка и аргументация).

5. **Ход 5 — `free_time_q05` (`personal_explain | reason`)**
   - **Вопрос Lua:** *"What makes it hard for you to protect your personal time during a busy week?"*
   - **Ответ ученика:** *"Mainly the boundary blur of remote messaging — even when I close my laptop, Slack notifications make it tempting to check one last chart, which fragments my evening."*
   - **Почему выбран следующий шаг:** ученик сам затронул тему границ и цифровых уведомлений; закрепляем уровень `personal_explain` через гипотетический `free_time_q08` (проверка `conditional_hypothetical` + `speculate`), минуя близкий по экранам `q07` (так как он уже сам раскрыл проблему уведомлений!).
   - **Естественность перехода:** естественно.
   - **Проверенные задачи:** + `personal_explain / reason` (`giving_reasons`, `cause_and_effect`, `basic_cohesion`).

6. **Ход 6 — `free_time_q08` (`personal_explain | speculate`)**
   - **Вопрос Lua:** *"If you suddenly had an extra free afternoon every week, how would you use it?"*
   - **Ответ ученика:** *"I'd probably guard it as an offline block — maybe half of it for swimming or a long hike, and the rest for reading non-work books without rushing."*
   - **Почему выбран следующий шаг:** ученик легко оперирует сослагательным наклонением (`conditional_hypothetical`); подаём `extended_monologue` (`free_time_q09` — нарратив о восстанавливающем отдыхе).
   - **Естественность перехода:** естественно.
   - **Проверенные задачи:** + `personal_explain / speculate` (`conditional_hypothetical`, `future_speculation`, `personal_preference`).

7. **Ход 7 — `free_time_q09` (`extended_monologue | narrate`)**
   - **Вопрос Lua:** *"I'd love to hear a longer story from you now — take a few seconds to think if you need to. Could you tell me about a day off or a short break that left you feeling genuinely recharged? You could share where you were, what you spent your time doing, and why it stood out from an ordinary day."*
   - **Ответ ученика:** *(развёрнутый структурированный монолог на ~90 секунд о поездке на озёра Кольсай осенью: контраст с экранами, утренний подъём, отсутствие срочности, рефлексия о том, почему физическая усталость помогает ментальной перезагрузке)*
   - **Почему выбран следующий шаг:** `gentle_probe` не нужен; поднимаем сложность на `abstract_argument` (`free_time_q12` — вина за отдых, что логично отталкивается от темы рабочей культуры).
   - **Естественность перехода:** естественно.
   - **Проверенные задачи:** + `extended_monologue / narrate` (`sustained_discourse`, `story_structure`, `past_narration`, `descriptive_detail`, `reflective_evaluation`).

8. **Ход 8 — `free_time_q12` (`abstract_argument | reason`)**
   - **Вопрос Lua:** *"Why do so many adults feel guilty about doing nothing, even when they genuinely need rest?"*
   - **Ответ ученика:** *"I think modern productivity culture treats busyness as a proxy for worth, so stillness feels almost irresponsible — especially when social media turns even hobbies into side hustles."*
   - **Почему выбран следующий шаг:** ученик уверенно оперирует `abstract_lexis` и `hedging_and_nuance`; идём на следующий аспект `abstract_argument` — оценочный `free_time_q13` (или прогностический `free_time_q14`).
   - **Естественность перехода:** естественно.
   - **Проверенные задачи:** + `abstract_argument / reason` (`cause_and_effect`, `abstract_lexis`, `hedging_and_nuance`).

9. **Ход 9 — `free_time_q13` (`abstract_argument | evaluate`)**
   - **Вопрос Lua:** *"Should cities invest more public money in parks and community spaces, or are there more urgent priorities for improving residents' quality of life?"*
   - **Ответ ученика:** *"Well, as I mentioned earlier about Almaty, green infrastructure isn't a luxury — it lowers stress and equalises access to health, though obviously transit and healthcare compete for the same budget."*
   - **Почему выбран следующий шаг:** переходим к финальному вопросу-прогнозу `free_time_q14`.
   - **Естественность перехода:** **шероховатость** — ученик сам вынужден напомнить *"as I mentioned earlier"*, потому что парки и городские инвестиции уже звучали в `intro_hometown_04` (ход 4). Кроме того, вопрос заметно смещает фокус с личного/общественного досуга в сторону городского бюджета (`03_cities_and_transport`).
   - **Проверенные задачи:** + `abstract_argument / evaluate` (`societal_evaluation`, `contrasting_perspectives`).

10. **Ход 10 — `free_time_q14` (`abstract_argument | speculate`)**
    - **Вопрос Lua:** *"As automation and flexible schedules become more common, how might people's relationship with work and leisure evolve over the next decade?"*
    - **Ответ ученика:** *"Ideally it frees up time for civic and creative pursuits, yet historically efficiency gains tend to raise output expectations rather than shorten hours, unless regulation and norms shift too."*
    - **Итог симуляции:** проверены все уровни сложности вплоть до C1-обобщений; явная шероховатость проявилась в отсутствии `skip_if_already_answered` на старте и тематическом наложении `intro_hometown_04` ↔ `free_time_q13`.
    - **Проверенные задачи:** + `abstract_argument / speculate` (`future_speculation`, `cause_and_effect`, `hedging_and_nuance`, `abstract_lexis`).

---

## 6. Проверка согласованности полей `status` и `source`

### 6.1. Поле `status` — ЗАФИКСИРОВАНО РАСХОЖДЕНИЕ

| Артефакт | Позиция в файле | Текущий список значений `status` | Совпадение с целевым (`draft \| ai_checked \| expert_approved \| archived`) |
|---|---|---|---|
| `intro_scenario.schema.json` | Root (`status`) + Question (`status`) | `draft \| reviewed \| approved` | **НЕТ** — отсутствуют `ai_checked`, `expert_approved`, `archived`; вместо них `reviewed`, `approved`. |
| `topic_ladder.schema.json` | Root (`status`) + Question (`status`) | `draft \| reviewed \| approved` | **НЕТ** — аналогичное расхождение. |
| `audit_speaking_existing.md` | Раздел 5 («Какие данные отсутствуют») | `draft \| reviewed \| approved` | **НЕТ** — воспроизводит временный enum из схем. |
| `00_intro_work_study_hometown.json` & `01_free_time_and_lifestyle.json` | Root + все 28 вопросов | `"draft"` | Значение `"draft"` входит в оба enum, но схемы должны быть обновлены до масштабирования. |
| `scripts/speaking/validate_speaking_v1.py` | Проверка `status != "draft"` | Предупреждение `[draft_status]`, а схема берётся из JSON Schema | После обновления схем валидатор автоматически примет новые значения; однако в будущем стоит явно исключать вопросы со статусом `archived` из расчётов покрытия `cognitive_fn` / `task_type` (иначе архивация вопроса сломает проверку покрытия). |

### 6.2. Поле `source` — СОГЛАСОВАНО (с замечанием к масштабированию)

- В обеих схемах (`intro_scenario.schema.json` и `topic_ladder.schema.json`) объект `source` полностью идентичен:
  - обязательные поля: `origin_type`, `notes` (`minLength: 10`), `verified_official` (`boolean`);
  - `origin_type` enum: `original_authored | inspired_by_reported_topics | official_sample_verified`;
  - `additionalProperties: false`.
- В обоих пилотных JSON-файлах задано: `origin_type: "original_authored"`, `verified_official: false`, что полностью соответствует `audit_speaking_existing.md` (раздел 4) и проверке `_check_source_provenance` в валидаторе (не допускающей `verified_official: true` без `official_sample_verified`).
- **Замечания перед масштабированием на лестницы `02`–`05`:**
  1. Сейчас `source` хранится только на уровне всего JSON-файла. Если в лестницах `02`–`05` часть вопросов будет написана с нуля (`original_authored`), а часть адаптирована на базе тем `content.json` (`inspired_by_reported_topics`) или официального сэмпла (`official_sample_verified`), потребуется либо **разделить** их на уровне вопроса (опциональный override `source` / `legacy_v2_ids[]`), либо честно ставить на уровне файла единый смешанный статус.
  2. В обеих схемах для `tts_audio_key` указан тип `["string", "null"]` без `minLength: 1`, что технически пропускает пустую строку `""` после появления аудиоключей. Стоит добавить `minLength: 1` (в Draft 2020-12 `minLength` применяется только к `string` и не мешает `null`).

---

## 7. Сопоставление всех 28 пилотных вопросов с 517 вопросами в `web/src/features/speaking/content.json`

| # | Pilot ID | Тип совпадения | Точные ID в `content.json` | Формулировки в `content.json` и комментарий |
|---:|---|---|---|---|
| 1 | `intro_greeting_01` | **Новое для V1** | `—` | В `content.json` тема `identification` пуста (`0` готовых, `7` `NEEDS_CONTENT_REVIEW` про имя/паспорт). |
| 2 | `intro_fork_01` | **Прямое совпадение** | `sp-p1-064195423b78`, `sp-p1-5edd32b67b31` | *«Are you currently studying, working, or doing both?»*; *«How would you describe your current work or study situation?»*. |
| 3 | `intro_work_01` | **Прямое совпадение** | `sp-p1-13f2b725fb22`, `sp-p1-4a85bd845067`, `sp-p1-657968f672f4` | *«What kind of work do you do at the moment?»* (`13f2b725fb22` в старом каталоге ошибочно тегирован как `meals-with-friends`!), *«What are your main responsibilities at work?»*, *«What does your current course or job involve?»*. |
| 4 | `intro_work_02` | **Прямое совпадение** | `sp-p1-4b0236017889`, `sp-p1-6ca29593f83c`, `sp-p1-7f9131ea65da` | *«Which aspect of your job do you enjoy most?»*; композитные *«What is the most interesting part of your job or studies?»* и *«What do you like most about your work or study routine?»*. |
| 5 | `intro_work_03` | **Прямое совпадение** | `sp-p1-73df68cc2887` | *«What is challenging about your work or studies?»* (в V1 разделено на чистую ветку `work`). |
| 6 | `intro_work_04` | **Новое для V1** | `—` *(косв. `sp-p1-aa9553b26a9c`, `sp-p1-7ee53fda6636`)* | В `content.json` есть вопросы о прошлой смене работы и будущих курсах, но нет вопроса о планах остаться в сфере или сменить направление. |
| 7 | `intro_study_01` | **Прямое совпадение** | `sp-p1-0e03f604e8df`, `sp-p1-a52a92fdd439`, `sp-p1-032266fc4060`, `sp-p1-ae6c75e37f06` | Склеивает два старых вопроса: *«What are you studying at present?»* + *«What led you to choose the subject you study?»* / *«Why did you choose the subjects you are studying?»*. |
| 8 | `intro_study_02` | **Прямое совпадение** | `sp-p1-a1aa925b6225`, `sp-p1-6ca29593f83c`, `sp-p1-fef3b7bb2f0d` | *«Which topic in your studies do you find most enjoyable?»*; *«What makes a subject interesting for you to study?»*. |
| 9 | `intro_study_03` | **Прямое совпадение** | `sp-p1-73df68cc2887` | *«What is challenging about your work or studies?»* (в V1 разделено на чистую ветку `study`). |
| 10 | `intro_study_04` | **Прямое совпадение** | `sp-p1-1e0887c09f46`, `sp-p1-a6243940e66a` | *«What work would you like to do after finishing your studies?»*; *«What do you plan to do when your studies are complete?»*. |
| 11 | `intro_hometown_01` | **Прямое совпадение** | `sp-p1-1fd36c4633c2`, `sp-p1-4ce5def60efa` | *«How would you describe your hometown to a visitor?»*; *«What is distinctive about the place where you grew up?»*. |
| 12 | `intro_hometown_02` | **Прямое совпадение** | `sp-p1-c0002e8adcb9`, `sp-p1-ecaf943f1402`, `sp-p1-5029c42b705d` | *«What do you like about the city or town where you live?»* (`c0002e8adcb9` ошибочно помечен только `accessories`!), *«What is enjoyable about living where you do now?»*, *«What do you like about living in your house or apartment?»*. |
| 13 | `intro_hometown_03` | **Прямое совпадение** | `sp-p1-06cd3174b541`, `sp-p1-c623ad7d2dc3`, `sp-p1-58429c5d6340` | *«What changes have you noticed in your hometown over the years?»*; *«What is one recent change in your hometown that you have noticed?»*; *«How has your neighbourhood changed since you moved there?»*. |
| 14 | `intro_hometown_04` | **Прямое совпадение** | `sp-p1-fc8fdb4e02bc`, `sp-p1-9223c8599760` | *«If you could change one thing about your hometown, what would it be?»*; *«What would make your present accommodation more comfortable?»* (`official_sample`). |
| 15 | `free_time_q01` | **Прямое совпадение** | `sp-p1-36eac32767f2` *(косв. `sp-p1-09fd9f37c4ce`)* | *«What do you like doing when you have some free time?»*; про вечернее расслабление сформулировано естественнее. |
| 16 | `free_time_q02` | **Прямое совпадение** | `sp-p1-139b059c421d` | *«How do you usually spend your weekends?»*. |
| 17 | `free_time_q03` | **Новое для V1** | `—` | В `content.json` нет вопроса про новое хобби за последний год. |
| 18 | `free_time_q04` | **Частичное пересечение** | `sp-p1-5190d3a97b3c`, `sp-p1-24ad4e2a4c9b` | *«How much of your free time do you spend with friends?»*; *«Would you rather meet friends at home or go out with them?»* (нет дилеммы «наедине vs с людьми» для перезагрузки). |
| 19 | `free_time_q05` | **Новое для V1** | `—` *(косв. `sp-p3-40c3b64ae920`, `sp-p3-a73d35a0448a`)* | В `content.json` тайм-менеджмент есть только в абстрактном Part 3, но нет личного вопроса о защите свободного времени. |
| 20 | `free_time_q06` | **Прямое совпадение** | `sp-p1-ad70f69ab4bd`, `sp-p1-f2e385dfe6f3` | *«How have your hobbies changed since childhood?»*; *«Are your current hobbies different from the ones you had as a child?»*. |
| 21 | `free_time_q07` | **Новое для V1** | `—` | В `content.json` нет вопроса про влияние телефонов/экранов на качество отдыха. |
| 22 | `free_time_q08` | **Новое для V1** | `—` | В `content.json` нет гипотетического вопроса про дополнительный свободный вечер/полдня. |
| 23 | `free_time_q09` | **Частичное (слабое)** | `sp-p2-5b5a639ba1bf`, `sp-p2-7ae40ddb5284` | В `content.json` есть общие Part 2 про событие/счастливый момент, но нет монолога про восстанавливающий выходной или перерыв. |
| 24 | `free_time_q10` | **Частичное (слабое)** | `sp-p2-ac84cc8a5c25` | *«Describe an interesting activity that regularly takes place in your town or city.»* (про городское событие, а не про личную привычку/ритуал). |
| 25 | `free_time_q11` | **Частичное пересечение** | `sp-p1-3772614890b6` | *«How do people in your country usually spend their free time?»* (нет исторического сравнения с ситуацией 20–30 лет назад). |
| 26 | `free_time_q12` | **Новое для V1** | `—` | В `content.json` тема чувства вины за бездействие/отдых отсутствует. |
| 27 | `free_time_q13` | **Частичное пересечение** | `sp-p3-012ef7aa4d9f`, `sp-p3-35b37e309275` | *«What could make city life more comfortable for residents?»*; *«What facilities could help young people use their free time well?»*. |
| 28 | `free_time_q14` | **Новое для V1** | `—` | В `content.json` нет вопроса про автоматизацию, гибкий график и будущее соотношение работы и досуга. |

**Сводка по 28 вопросам:** прямые аналоги в `content.json` — **15** (12 из 14 в Intro + 3 из 14 в Ladder); частичные пересечения — **5** (все в Ladder); полностью новые для V1 — **8** (2 в Intro + 6 в Ladder).

---

## 8. Сводка покрытия остальных 4 пилотных тем в существующих 517 вопросах

Подсчёт выполнен по уникальным ID в `web/src/features/speaking/content.json` (без дублирования вопросов, попавших в несколько смежных тегов). В колонке «Чистых по смыслу» исключены вопросы, попавшие в тему из-за загрязнения тегов, и вопросы, уже уходящие в Intro (`work`/`study`/`hometown`).

| Следующая пилотная тема | Релевантные `topic_ids` в `content.json` | Сырое покрытие (уникальные: P1 / P2 / P3) | Чистых по смыслу для лестницы (ориентир: P1 / P2 / P3) | Загрязнение тегов и основные пробелы |
|---|---|---:|---:|---|
| `02_learning_and_skills` | `education`, `skills`, `teachers`, `teaching-others`, `repair`, `repair-and-practical-skills`, `talents`, `teamwork` | **71** (40 / 4 / 27) | **~56** (~27 / 4 / 25) | Около **13** P1-вопросов дублируют ветку `study`/`work` из Intro; **2–3** P3 уходят в семейное воспитание и буллинг (`sp-p3-f7d003b1cf00`, `sp-p3-fb1418afe034`, `sp-p3-cc371924d5e2`). Есть посторонние теги (`photography`, `history`, `science`). **Лучшая база** из 4 тем, особенно по P2 (4 карточки: teamwork, teaching, talent, repair) и P3. |
| `03_cities_and_transport` | `cities`, `transport`, `travel-and-delays`, `navigation-and-getting-lost`, `neighbourhood`, `architecture`, `walking`, `local-activities` *(без `hometown`)* | **50** (30 / 4 / 16) | **~35–41** (~16–22 / 3 / 16) | Зафиксированы мусорные попадания: `sp-p1-c98e8479c1bb` (*«What made you laugh most recently?»* в `travel-and-delays`), `sp-p1-d8ef8bc4bb89` (*«What sort of bag do you usually carry...»* в `transport`), `sp-p1-36d79c58c397` (цветы), `sp-p1-c566eb2b664a` (рыбалка). Из 4 P2-карточек `sp-p2-47a89ba7df98` относится к жилью, а не городу/транспорту. Очень мало чистых P1 про городской транспорт (**~4–5**). |
| `04_technology_and_media` | `technology`, `technology-and-inventions`, `difficult-technology`, `internet`, `media`, `television-and-streaming`, `news`, `news-media`, `misinformation`, `advertising`, `interesting-videos`, `movies`, `funny-movies` | **82** (17 / 12 / 53) | **~76** (~15 / 11 / 50) | Богатая база P2/P3, но среди P1 много устаревших или узких тем (клавиатура, настольные компьютеры, космос) и **0 вопросов про смартфоны и личное использование соцсетей**. Мусор: `sp-p1-d6f67782be67` (любимый спорт в теге `media`), `sp-p2-0f2048fe8527` (личные хорошие новости в `news`), 3 близкие TV-карточки (`sp-p2-7cc294489f50`, `d287f152be9e`, `f41971790a92`). |
| `05_food_and_daily_habits` | `food`, `food-and-restaurants`, `foreign-food`, `meals-with-friends`, `sweet-foods`, `routine`, `sleep`, `health`, `time-and-appointments` | **55** (24 / 5 / 26) | **~48** (~20 / 5 / 23) | **Сильное загрязнение тегов (не менее 7 чужих вопросов):** `sp-p1-13f2b725fb22` (*«What kind of work do you do...»* в `meals-with-friends`!), `sp-p1-88655100ad84` (дождь в `food`!), `sp-p1-e52974d96a3c` (малый бизнес в `time-and-appointments`), `sp-p1-bb8d875cea8b` (сумка в `routine`), `sp-p3-143e3f96b543` (подарки в `foreign-food`), `sp-p3-174278b8407b` (международная торговля), `sp-p3-e143cf039b48` (семейные отношения в `health`). Из ~20 P1 около половины посвящены только шоколаду и мороженому; **0 P1 про готовку, питание, кофе/чай и привычки дня**. |

---

## 9. Список найденных проблем, предлагаемых правок и технический статус

### 9.1. Сводный план исправлений (без автоматического изменения файлов)

| Приоритет | Объект / ID | Выявленная проблема | Конкретное предлагаемое исправление |
|---|---|---|---|
| **P1 (обязательно)** | `intro_scenario.schema.json`, `topic_ladder.schema.json`, `audit_speaking_existing.md` | Расхождение `status` enum: сейчас `draft \| reviewed \| approved`, целевой — `draft \| ai_checked \| expert_approved \| archived`. | Заменить enum на `["draft", "ai_checked", "expert_approved", "archived"]` в обеих схемах и синхронизировать `audit_speaking_existing.md`; в валидаторе пропускать `archived` при проверке покрытия. |
| **P1 (обязательно)** | `00_intro_work_study_hometown.json` (`routing_rules`) | Отсутствует правило пропуска уже отвеченных тем (`skip_if_already_answered`), из-за чего Lua переспросит работу, город или хобби после развёрнутого ответа в `greeting`. | Добавить декларативный объект `skip_if_already_answered` (слоты `occupation_status`, `job_or_major_title`, `location_city`, `free_time_activity`) и уточнить, что при раннем закрытии слотов Intro завершается раньше `min_turns: 5`. |
| **P1 (обязательно)** | `intro_work_01` | Double-barrelled: в одном вопросе соединены род деятельности и описание типичного дня. | `text` → `"What kind of work do you do at the moment?"`; `gentle_probe` → `"What does a typical day look like for you — for example, one or two main tasks you usually handle?"`. |
| **P1 (обязательно)** | `intro_study_01` | Double-barrelled: в одном вопросе соединены предмет обучения и мотивация выбора. | `text` → `"What are you studying right now?"`; `gentle_probe` → `"What first drew you to that subject — was it something you were always curious about?"`. |
| **P1 (обязательно)** | `free_time_q03` | Нелогичный `gentle_probe` после ответа «нет» (*"What first caught your attention about it..."* предполагает положительный ответ). | Сделать формулировку нейтральной при любом ответе (перенести *«or something you've been wanting to try»* в начало `gentle_probe`, либо сделать сам `text` гибридным: *"Have you tried anything new in your free time over the past year, or is there a hobby you've been meaning to pick up?"*). |
| **P2 (желательно)** | `intro_fork_01` | Фраза *"tell me a little about yourself"* провоцирует ответ сразу обо всём. | Упростить до `"To get started, are you working at the moment, or are you studying?"`. |
| **P2 (желательно)** | `free_time_q13` | Коллизия с `intro_hometown_04` (если ученик уже говорил о парках) и заход на тему будущей лестницы `03_cities_and_transport`. | Перефокусировать ближе к политике/культуре досуга (например, сокращённая рабочая неделя / инвестиции в общедоступные пространства отдыха и спорта) **и/или** добавить `"public_spaces"`, `"urban_parks"` в `anti_collision_tags` файла `01_free_time_and_lifestyle.json`. |
| **P2 (желательно)** | `free_time_q01` (+ `q04`, `q06`, `q07`) | Резкий вход из Intro без фразы-мостика; плотный кластер однотипных формулировок про «отдых/перезагрузку». | Зафиксировать в правилах лестницы, что контроллер добавляет короткий переход (или сделать мягкую подводку у стартовых вопросов), и избегать выбора >2 вопросов из кластера `q01/q04/q06/q07` в одной сессии. |
| **P2 (подготовка к масштабированию)** | `intro_scenario.schema.json`, `topic_ladder.schema.json` | 1) `tts_audio_key` допускает `""`; 2) `source` только на уровне файла, без опциональной привязки вопроса к `legacy_v2_ids`. | 1) Добавить `minLength: 1` для строкового `tts_audio_key`; 2) рассмотреть опциональные `source_override` / `legacy_v2_ids` для лестниц `02`–`05`, если они будут переиспользовать темы `content.json`. |

---

### 9.2. Предварительный технический статус и список ID на правку

- **Предварительный технический статус:** **`NEEDS REVISION BEFORE SCALING`**  
  *(Схемы, валидатор и общая структура лестницы работают корректно, грубых дубликатов и ошибок валидации нет, поэтому проект не `BLOCKED`; однако перед масштабированием на лестницы `02`–`05` необходимо выровнять `status` enum, добавить `skip_if_already_answered` и поправить 5 конкретных вопросов.)*

- **Точный список ID и файлов, требующих правок перед масштабированием:**
  1. `intro_work_01` (`00_intro_work_study_hometown.json`)
  2. `intro_study_01` (`00_intro_work_study_hometown.json`)
  3. `intro_fork_01` (`00_intro_work_study_hometown.json`)
  4. `free_time_q03` (`01_free_time_and_lifestyle.json`)
  5. `free_time_q13` (`01_free_time_and_lifestyle.json`)
  6. `free_time_q01` (`01_free_time_and_lifestyle.json` — опционально: конвенция переходного мостика)
  7. `routing_rules` (`00_intro_work_study_hometown.json` — добавление `skip_if_already_answered`)
  8. `intro_scenario.schema.json` и `topic_ladder.schema.json` (enum `status`, `minLength: 1` у `tts_audio_key`, опциональные поля провенанса на уровне вопроса)
  9. `audit_speaking_existing.md` (синхронизация описания enum `status`)
