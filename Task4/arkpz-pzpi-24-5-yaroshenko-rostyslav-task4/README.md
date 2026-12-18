# LikoLens API — серверна частина (ЛР №3)

REST API програмної системи LikoLens: розпізнавання препаратів за фото, спрощені інструкції, розклад прийому, контроль умов зберігання за даними IoT-модуля та адміністрування.

## Стек
Python 3.13 · FastAPI · SQLAlchemy 2 (ORM) · Alembic · PostgreSQL 17 (pg_trgm) · Pydantic 2 · JWT · Argon2id · AES-256-GCM · OpenCV · Tesseract OCR · pytest

## Структура
```
app/
  core/          конфігурація, константи, перелічення, безпека, шифрування, i18n, винятки
  db/            Base, міксини, сесія, тип EncryptedText
  models/        ORM-моделі (23 таблиці)
  domain/        математичні методи та правила без доступу до БД
  integrations/  розпізнавання штрихкоду й тексту (OpenCV, Tesseract)
  resources/     словники термінів і хвороб
  repositories/  доступ до даних (запити SQLAlchemy)
  services/      бізнес-логіка та межі транзакцій
  schemas/       Pydantic-схеми запитів і відповідей
  worker.py      виконання фонових завдань за розкладом
  api/           залежності, обробники помилок, роутери /api/v1
alembic/         міграції
scripts/         seed.py (демо-дані), export_openapi.py, simulate_device.py (імітація IoT-модуля)
tests/           модульні та інтеграційні тести
```

## Запуск
```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python scripts\seed.py
.\.venv\Scripts\uvicorn app.main:app --reload
```
Перед запуском заповніть `.env`: рядки підключення до PostgreSQL, `JWT_SECRET` і `FIELD_ENCRYPTION_KEY`. У базі має бути розширення `pg_trgm`.

Фонові завдання (нагадування, терміни придатності, MKT, резервні копії) виконує окремий процес:
```powershell
.\.venv\Scripts\python -m app.worker
```
Для розпізнавання тексту потрібен Tesseract OCR з мовами `ukr` та `eng`; якщо його немає в `PATH`, вкажіть `TESSERACT_CMD` у `.env`. Без Tesseract працює лише розпізнавання за штрихкодом. У Docker-образі Tesseract уже встановлено.

Імітація показників IoT-модуля (остання температура — поточна хвилина):
```powershell
.\.venv\Scripts\python scripts\simulate_device.py 5 9 11 12 --token DEVICE_TOKEN
```

Документація API: http://127.0.0.1:8000/docs (Swagger UI), http://127.0.0.1:8000/redoc.
Експорт специфікації: `python scripts\export_openapi.py` → `docs/openapi.json`.

## Тести
```powershell
.\.venv\Scripts\python -m pytest
```
Тести використовують базу з `TEST_DATABASE_URL`: схема створюється на початку, а після кожного тесту таблиці очищаються.

## Перевірка якості коду
```powershell
.\.venv\Scripts\ruff check .
.\.venv\Scripts\ruff format --check .
.\.venv\Scripts\python -m mypy app scripts tests
```

## Запуск у Docker
Потрібні змінні `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` (і за бажанням `API_PORT`) у `.env`; пароль має складатися з літер і цифр, бо він підставляється в рядок підключення.
```powershell
docker compose up -d --build
docker compose run --rm api python scripts/seed.py
```
Сервіс `migrate` застосовує міграції перед стартом `api` і `worker`. API: http://127.0.0.1:8000/docs. Зупинка: `docker compose down` (з `-v` — разом із даними).

## CI
`.github/workflows/ci.yml` у корені репозиторію на кожен push і pull request запускає для ЛР №2 і №3 ruff, mypy, міграції з `alembic check`, тести на PostgreSQL 17 і збирання Docker-образу.
