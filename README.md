# Кампус Помощь

Учебное веб-приложение для поддержки студентов. Бот подсказывает, где найти материалы курса, как отправить домашнее задание, восстановить доступ к учебной платформе или скачать сертификат. Интерфейс позволяет создать несколько диалогов и вернуться к истории каждого из них.

Кампус в примерах вымышленный. Бот выдаёт инструкции по заданным правилам и работает локально. Учётная запись в этом приложении нужна для доступа к чатам.

## Быстрый запуск

Нужен Python 3.12. Команды выполняются из распакованной папки `campus-help`, где лежит `run.py`.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Если Python 3.12 доступен как `python`, первую команду можно выполнить как `python -m venv .venv`. Активация окружения не требуется.

### macOS и Linux

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Откройте [веб-приложение](http://127.0.0.1:8000). Для первого входа зарегистрируйтесь. Логин содержит от 3 до 32 символов, начинается с латинской буквы или цифры и может включать точки, дефисы и подчёркивания. Длина пароля от 8 до 128 символов.

`run.py` выполняет `alembic upgrade head`, затем запускает Uvicorn на `127.0.0.1:8000`. Повторный запуск сохраняет аккаунты и историю. Для остановки нажмите **Ctrl+C**. После установки зависимостей сервис и Swagger UI работают без интернета.

## Ручной запуск и миграции

Из активированного виртуального окружения:

```bash
python -m alembic upgrade head
python -m alembic current
python -m alembic check
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

В Windows без активации замените `python` на `.\.venv\Scripts\python.exe`. По умолчанию Alembic пишет версию схемы и таблицы в `campus.sqlite3`. Если порт занят, укажите другой через `--port` и откройте соответствующий адрес.

| Параметр | Применение |
| --- | --- |
| `CHAT_DATABASE_URL` | Необязательный SQLAlchemy URL. Для отдельной локальной БД подойдёт `sqlite+aiosqlite:///./demo.sqlite3`. Укажите его до миграции и запуска. |
| `CHAT_JWT_SECRET` | Необязательный секрет подписи, минимум 32 байта. При локальном запуске приложение создаёт случайный ключ в `.jwt_key` и читает его при следующих запусках. |

Храните локальный ключ и файл базы у себя. Смена ключа делает ранее выданные токены недействительными. Токен действует 60 минут, браузер хранит его в `sessionStorage` в пределах вкладки. Выход удаляет токен из браузера. Для нового входа используйте логин и пароль.

## API

Swagger UI доступен по адресу [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). Для проверки в Swagger выполните `POST /auth/register`, затем `POST /auth/login`. Скопируйте `access_token` и вставьте его в **Authorize** без префикса `Bearer`. Swagger подставит префикс сам. После этого создайте диалог, укажите полученный `id` в поле `session_id` и отправьте сообщение.

| Метод и маршрут | Действие | Успех |
| --- | --- | --- |
| `POST /auth/register` | Зарегистрировать пользователя | `201` |
| `POST /auth/login` | Проверить пароль, вернуть JWT и профиль | `200` |
| `GET /auth/me` | Вернуть профиль владельца JWT | `200` |
| `POST /chat/session` | Создать диалог | `201` |
| `GET /chat/sessions` | Получить список своих диалогов | `200` |
| `POST /chat/message` | Записать вопрос и ответ, вернуть оба сообщения и карточку диалога | `201` |
| `GET /chat/history/{session_id}` | Получить сообщения своего диалога по порядку добавления | `200` |

`/auth/me` и все маршруты `/chat/` требуют заголовок `Authorization: Bearer <JWT>`. В теле отправки сообщения `session_id` передаётся целым JSON-числом, а текст после удаления крайних пробелов должен содержать от 1 до 1000 символов. Пустой диалог имеет `title: null`. При первой отправке его название формируется из текста вопроса.

| Статус | Когда возвращается |
| --- | --- |
| `401` | Ошибка входа, отсутствующий, недействительный или просроченный JWT |
| `404` | Диалог не существует или принадлежит другому пользователю |
| `409` | Логин уже занят |
| `422` | Некорректный ID, пустой текст или другая ошибка входных данных |
| `500` | Ошибка на сервере. Подробности попадают в журнал сервера |

### Примеры API в PowerShell

```powershell
$base = "http://127.0.0.1:8000"
$body = @{ username = "student"; password = "demo-pass-2026" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$base/auth/register" -ContentType "application/json" -Body $body
$login = Invoke-RestMethod -Method Post -Uri "$base/auth/login" -ContentType "application/json" -Body $body
$auth = @{ Authorization = "Bearer $($login.access_token)" }
Invoke-RestMethod -Uri "$base/auth/me" -Headers $auth
$chat = Invoke-RestMethod -Method Post -Uri "$base/chat/session" -Headers $auth
$message = @{ session_id = $chat.id; text = "Как отправить домашнее задание?" } | ConvertTo-Json
$utf8 = [System.Text.Encoding]::UTF8.GetBytes($message)
Invoke-RestMethod -Method Post -Uri "$base/chat/message" -Headers $auth -ContentType "application/json; charset=utf-8" -Body $utf8
Invoke-RestMethod -Uri "$base/chat/history/$($chat.id)" -Headers $auth
Invoke-RestMethod -Uri "$base/chat/sessions" -Headers $auth
```

Если логин `student` уже существует, задайте другой или выполните запрос входа с исходным паролем.

## Структура кода

| Путь | Ответственность |
| --- | --- |
| `run.py`, `app/config.py` | Запуск миграции, адрес базы, срок JWT и локальный секрет |
| `app/main.py` | Сборка FastAPI, статика, Swagger, русские ошибки валидации и логирование |
| `app/database.py` | Асинхронное подключение, SQLite foreign keys, выдача сессии SQLAlchemy на запрос |
| `app/models.py`, `migrations/` | Три связанные таблицы и версионирование их схемы |
| `app/schemas.py` | Правила для JSON запросов и структура JSON ответов |
| `app/security.py`, `app/routers/auth.py` | Argon2id, JWT, регистрация и вход |
| `app/routers/chat.py` | Список, создание диалога, проверка владельца, отправка и чтение истории |
| `app/services/bot.py` | Поиск тем по шаблонам и запасной ответ |
| `frontend/` | HTML, CSS и JavaScript. Обращается к серверу через `fetch` |
| `tests/` | Проверки через API с отдельной временной БД в каждом тесте |

FastAPI отдаёт интерфейс и API с одного origin, поэтому отдельная настройка CORS не нужна. Сервер логирует метод, шаблон пути, HTTP-статус и время обработки. Пароль, токен и содержимое сообщений в журнал запросов не записываются. Для Swagger UI используется локальная копия `swagger-ui-dist` версии 5.31.0. Лицензия и уведомления находятся рядом с файлами пакета.

## Тестирование

Из активированного виртуального окружения:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Фикстуры готовят новую SQLite через Alembic для каждого теста. Проверяются создание диалога, запись обоих сообщений, порядок истории, доступ владельца, плохой ID, пустой и слишком длинный текст, ответ по умолчанию, вход и откат всей пары при ошибке записи ответа.

