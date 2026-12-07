# Режим «MS Test N»: сессия по вопросам из practice assessment Microsoft

## Context
Пользователь сохранил скриншоты вопросов и ответов из practice assessment Microsoft
(`sample/data/msexam01/`: 32 пары `AZ700_PA01_QNN_{question,answer}.png`, номера Q01–Q50
с пропусками, 7,9 МБ). Нужна кнопка «MS Test 1», которая запускает обычный тест только по
этому набору. Набор должен лежать в Docker-образе. Позже появятся «MS Test 2», «MS Test 3»:
каждый со своей кнопкой, добавление — просто новый каталог, без правки кода.

Решения пользователя (2026-12-07):
- Один запуск: обычная сессия из всех вопросов набора в случайном порядке, с отметкой
  «на потом», обзором, «Завершить», итогом и баллом.
- Ответы входят в общий итог и в журнал ответов, сессии видны в списке результатов.
- Публикация скриншотов в публичном репозитории и образе GHCR допустима.
- Пока есть незавершённая сессия, кнопка скрыта, как у быстрого вопроса; `POST` во время
  активной сессии возвращает к ней.

Почему нельзя «просто положить картинки»:
- `sample*/` в `.gitignore`, поэтому CI их не видит. Значит, переносим.
- Все таблицы (`session_answers`, `session_questions`, `broken_questions`, `ai_answers`)
  ключуются голым `question_id`, а номера MS (1..50) пересекаются с основным банком
  (1..369). Значит, нужны отдельные id.
- `/img/{name}` принимает только `qNNNN_*.png` из тома с данными.

## Решения по реализации
- **Расположение:** `mstests/msexam01/` в корне репозитория (переместить из
  `sample/data/msexam01/`, имена файлов сохранить). Dockerfile: `COPY mstests ./mstests`.
  `shared.MSTESTS_DIR = PROJECT_ROOT / "mstests"` с переопределением через
  `AZ700_MSTESTS_DIR`, по образцу остальных путей в `api/modules/shared/api.py`.
- **Набор = каталог `msexamNN`** → название «MS Test N» (N = int(NN)). Пары находятся по
  шаблону `^(.+)_Q(\d+)_(question|answer)\.png$`. Вопрос без пары пропускается с WARNING.
- **Id вопросов:** `MS_ID_BASE * N + номер`, где `MS_ID_BASE = 10_000`
  (MS Test 1 Q01 → 10001). Не пересекается с основным банком (< 10000), коллизий нет во
  всех таблицах, AI-проверка и флаг «некорректный» работают без изменений. Подпись
  вопроса для UI — чистая функция `questionbank.question_label(id)`: `№123` для основного
  банка и `MS1 · Q01` для MS. Подключается фильтром Jinja вместо `№{{ id }}` в шаблонах.
- **Каталог:** миграция `questionbank` **v3**: `questions.collection TEXT NOT NULL DEFAULT
  'main'`. При старте (`_lifespan` в `web/main.py`, после миграций)
  `questionbank.sync_ms_tests(conn, shared.MSTESTS_DIR)` делает идемпотентный upsert строк
  из файлов: `collection = 'msexam01'`, `question_image = "msexam01/<file>"` (путь
  относительно `MSTESTS_DIR`), `has_answer = 1`, `source_file` = имя каталога. Строки,
  файлы которых исчезли, не удаляются (ответы на них остаются в истории).
- **Доступность:** `available_ids`, `count_available`, `sample`, `count` и
  `list_unanswered` получают параметр `collection: str | None = "main"`. Все текущие
  вызовы по умолчанию остаются на основном банке: обычная сессия, быстрый вопрос, счётчики
  меню и админки не меняются. `None` = все коллекции.
- **Зачёт ответов (общий итог):** `_available_set` в `examsession/services.py` берёт
  `collection=None`, поэтому ответы MS засчитываются в `list_sessions`,
  `get_session_detail` и `get_overview`. Флаг «некорректный» на MS-вопросе исключает его,
  как и сейчас.
- **Путь к файлу картинки:** `questionbank.image_path(question, which) -> Path`
  (`main` → `DATA_DIR`, иначе → `MSTESTS_DIR`). Использовать в `web/routes/ai.py`
  (`_question_picture` и список `/ai`) вместо `shared.DATA_DIR / question.question_image`.
- **Отдача картинок:** новый маршрут `GET /img/ms/{collection}/{name}` за логином:
  `collection` по `^msexam\d{2}$`, имя по `^[A-Za-z0-9_]+_(question|answer)\.png$`, файл из
  `MSTESTS_DIR / collection / name`, тот же immutable-кэш. `web/urls.image_url()` для пути
  с префиксом `msexamNN/` строит `/img/ms/<collection>/<file>`, для остальных — как раньше.
- **Сессия:** `examsession.start_ms_test(conn, collection, rng)`: план — все доступные id
  коллекции, перемешанные `rng.shuffle`; `kind = collection` (например `'msexam01'`).
  Новой миграции `examsession` не нужно: `kind` уже TEXT. Домен:
  `is_ms_kind(kind)` / `collection_for_kind(kind)` (`test`/`quick` → `main`).
  `SessionRunner` берёт коллекцию из `session.kind`:
  - `_choose_next` получает параметр `collection`. Замена при флаге берёт из той же
    коллекции; в полном наборе замены нет, и позиция удаляется существующим путём
    `pool_exhausted`.
  - `redraw_upcoming` для MS-сессии ничего не делает: порядок и так случайный, весь набор
    уже в плане.
  `list_sessions`/`get_overview`: MS-сессии считаются обычными сессиями (в списке, в
  счётчиках, порог 70%).
- **Список наборов:** `questionbank.list_ms_tests(conn) -> list[MsTest(collection, title,
  available)]`, по коллекциям в `questions`, кроме `main`.
- **Веб:**
  - `POST /session/ms/{collection}` в `web/routes/session.py`, по образцу
    `POST /session/quick`: активная сессия → редирект на `/exam`; неизвестный набор или
    пустой → редирект на `/`.
  - `menu.html`: по кнопке «MS Test N» на набор (рядом с «⚡ Быстрый вопрос»), скрыты при
    активной сессии.
  - `exam_question.html`: заголовок «MS Test N» для MS-сессии; бейдж алгоритма для неё
    скрыть (порядок всегда случайный).
  - `session_detail.html` / список результатов / `exam_review.html`: подпись режима «MS
    Test N» и `question_label` вместо `№id`.
  - `admin.py` `_source_label`: для MS-строк показать «MS Test N, Q01».
- **Документация:** запись «MS test» в `CONTEXT.md`, кратко. Остальные docs не трогать.

## Обрезка скриншотов (просьба пользователя)
У скриншотов вопросов (2480 px в ширину) справа в основном пустое белое поле: текст и
варианты кончаются примерно на 1150 px, справа только индикатор PROGRESS (~1430 px) и
бледная рамка блока до ~2435 px.
- Обрезать **только справа**, высоту не трогать. Правая граница = самый правый столбец с
  «содержательным» пикселем + отступ 40 px. Содержательный пиксель: хотя бы один канал
  < 200, поэтому бледно-серая рамка и фон не считаются.
- Применить ко всем 64 файлам. Ответы уже узкие (~1350 px), они изменятся мало или никак.
- Инструмент: разовый скрипт на Pillow в scratchpad. Pillow объявлен в
  `requirements-ingest.txt`, но в `.venv` не установлен. Ставить в отдельное временное
  venv в scratchpad, `.venv` проекта не менять. В репозиторий скрипт не попадает.
- Перед перезаписью вывести таблицу «файл: ширина до → после», глазами проверить 3–4
  обрезанных файла (самый широкий результат, самый узкий, один ответ). Исходники остаются в
  `sample/` до конца проверки.
- Результат: сохранить PNG с `optimize=True` (размер, скорее всего, заметно упадёт).

## Шаги
1. Скопировать `sample/data/msexam01/*` → `mstests/msexam01/` с обрезкой (раздел выше),
   проверить результат, затем удалить исходный `sample/data/msexam01`.
   Dockerfile `COPY mstests ./mstests` с комментарием; `shared.MSTESTS_DIR`.
2. `questionbank`: миграция v3, `collection` в `Question`, параметр `collection` в функциях
   доступности, `sync_ms_tests`, `list_ms_tests`, `image_path`, `question_label`, экспорт в
   `api.py`. Тесты в `tests/modules/questionbank/`.
3. `examsession`: `collection` в `_choose_next`/`flag_broken`, отключение `redraw_upcoming`
   для MS, `start_ms_test`, `_available_set` по всем коллекциям, хелперы kind, экспорт.
   Тесты: план = весь набор без повторов; основной банк не попадает в MS и наоборот; ответ
   MS входит в overview; флаг в MS удаляет позицию; resume MS-сессии.
4. Веб: `sync_ms_tests` в `_lifespan`, маршрут картинок, `image_url`, `POST /session/ms/...`,
   шаблоны, фильтр `question_label`, AI-пути, admin. В `tests/web/conftest.py` подменять
   `shared.MSTESTS_DIR` на временный каталог с крошечными PNG. Тесты: кнопка в меню,
   старт, отдача картинки, 404 на кривые имена и чужой каталог, скрытие кнопки при активной
   сессии.
5. `CONTEXT.md`, `CONTINUITY.md`.

## Проверка
- `pytest -q` из корня: всё зелёное, сейчас 364 passed, 29 skipped.
- Локальный uvicorn на копии реальной БД (`AZ700_DATA_DIR` = копия в scratchpad): миграция
  v3 и sync добавляют 32 строки; меню показывает прежние 297/369 и кнопку «MS Test 1»;
  проходится сессия из 32 вопросов с картинками; общий итог растёт; на 390 px нет
  горизонтального скролла. Проверить в Edge (headless/CDP), как в прошлые разы.
- `actionlint` не нужен: workflow не меняется. Сборку образа проверит CI после push
  пользователя: локального Docker нет.

## Риски / заметки
- Миграция v3 — однократный `ALTER TABLE ADD COLUMN` с DEFAULT, на живой БД безопасна.
  Откат образа на старый код с новой колонкой работает: старый код её не читает, но MS-строки
  тогда попадут в старый `available_ids`. Поэтому при откате нужно удалить строки
  `collection != 'main'`.
- Образ вырастет примерно на 8 МБ.
- Если на каком-то скриншоте справа окажется значимое содержимое (схема, таблица), правило
  «самый правый тёмный пиксель» его сохранит. Оно режет только поле правее всего тёмного.

## Чек-лист
- [x] 1. Перенос с обрезкой, проверка, Dockerfile, `MSTESTS_DIR`
- [x] 2. questionbank + тесты (1: обрезка, Dockerfile, MSTESTS_DIR сделаны; удалить
  `sample/data/msexam01` в конце)
- [x] 3. examsession + тесты
- [x] 4. Веб + тесты
- [x] 5. CONTEXT.md, CONTINUITY.md, ручная проверка в браузере

---

# Дополнение (2026-12-07): выбор количества вопросов для MS Test

## Context
Пользователь просит перед стартом MS Test выбирать количество вопросов, как на экране
«Новая сессия» (пресеты, «все N», «другое количество»).

## Решения
- Кнопка «📝 MS Test N» в меню → ссылка на `GET /session/ms/{collection}`: тот же шаблон
  `new_session.html` с параметрами (заголовок, адрес формы, число доступных вопросов набора).
  Пресеты — те же `PRESETS`, не больше доступных (для 32: 10, 20, 30, «все 32»).
- По умолчанию отмечено «все N» (как было). Выбор для MS не сохраняется: настройка
  `default_question_count` относится к обычным сессиям.
- `POST /session/ms/{collection}` с `count`/`custom_count`, ограничение 1..N, как у обычной
  сессии → `start_ms_test(conn, collection, rng, size=None)`. Без `size` берётся весь набор,
  иначе `rng.sample(ids, size)`: случайные вопросы без повторов, в случайном порядке.
- Замена при «Вопрос некорректный» в неполной MS-сессии берётся из того же набора и всегда
  случайно (`SELECTION_RANDOM`), независимо от настройки. `redraw_upcoming` для MS — no-op.
- `GET`/`POST` при активной сессии → `/exam`; неизвестный или пустой набор → `/`.

## Изменения
- `web/routes/session.py`: обобщить `_render_form` (title/action/available/default), общий
  разбор количества, новый GET и POST с формой.
- `web/templates/new_session.html`: `{{ title }}`, `action`, подзаголовок для MS.
- `web/templates/menu.html`: форма → ссылка.
- `api/modules/examsession/services.py`: `size` в `start_ms_test`, случайная замена для MS.
- Тесты (модуль и веб), `CONTEXT.md`, `CONTINUITY.md`.

## Проверка
`pytest -q`; uvicorn на копии БД + headless Edge: меню → форма (отмечено «все 32») →
10 вопросов → «Вопрос 1 из 10»; 390 px без горизонтального скролла; «Новая сессия» как раньше.

## Чек-лист
- [x] examsession: `size`, случайная замена + тесты
- [x] web: GET/POST, шаблон, меню + тесты
- [x] Проверка в браузере, CONTEXT.md, CONTINUITY.md
