# LikoLens — сервер і IoT-клієнт (ЛР №4)

REST API та IoT-клієнт програмної системи LikoLens: розпізнавання препаратів за фото, спрощені інструкції, розклад прийому, контроль умов зберігання за даними IoT-модуля та адміністрування.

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
  mqtt_gateway.py  шлюз MQTT: приймає підписані повідомлення IoT-модулів і надсилає їм конфігурацію
  api/           залежності, обробники помилок, роутери /api/v1
alembic/         міграції
scripts/         seed.py (демо-дані), export_openapi.py, simulate_device.py (імітація IoT-модуля)
tests/           модульні та інтеграційні тести
firmware/        прошивка IoT-модуля для ESP32 (PlatformIO, C++17)
docker/          конфігурація брокера Mosquitto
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
Сервіс `migrate` застосовує міграції перед стартом `api`, `worker` і `gateway`; `mosquitto` — локальний MQTT-брокер. API: http://127.0.0.1:8000/docs. Зупинка: `docker compose down` (з `-v` — разом із даними).

## CI
`.github/workflows/ci.yml` у корені репозиторію на кожен push і pull request запускає для ЛР №2–4 ruff, mypy, міграції з `alembic check`, тести на PostgreSQL 17 і збирання Docker-образу.
Для ЛР №4 окремий job виконує модульні тести прошивки (`pio test -e native`) і збирання для ESP32 (`pio run -e esp32`).

## IoT-клієнт (firmware/)
ESP32 DevKit, DHT22 (температура й вологість), фоторезистор, дільник напруги акумулятора, OLED SSD1306, червоний і зелений світлодіоди, зумер і кнопка.
```
firmware/
  lib/likolens_core/  бізнес-логіка без залежності від Arduino: фільтрація вибірок, точка роси,
                      інциденти з гістерезисом, MKT за 24 год, кільцевий буфер у flash з CRC,
                      HMAC-SHA256, JSON-протокол, налаштування та консоль команд
  lib/likolens_hw/    адаптери заліза: датчики, індикація, дисплей, NVS, LittleFS, Wi-Fi/NTP, MQTT, HTTPS
  src/                Application — композиція модулів і головний цикл
  test/               модульні тести Unity (середовище native)
  diagram.json        схема для симулятора Wokwi
```
Протокол MQTT (TLS, QoS 1): модуль публікує `likolens/v1/devices/{serial}/telemetry` і `.../status`, сервер відповідає збереженим (retained) повідомленням `.../config`. Тіло — JSON, за ним через `\n` іде HMAC-SHA256 від `topic + "\n" + body`; ключ — SHA-256 від токена пристрою, тож сам токен у мережу не передається. Сервер відкидає чужі підписи та повідомлення, старші за 5 хв; модуль — застарілу конфігурацію. Резервний канал — HTTPS `POST /api/v1/telemetry`.

Збирання й тести (шлях до проєкту має містити лише ASCII-символи, бо так вимагає тулчейн ESP32):
```powershell
pip install platformio
pio test -e native
pio run -e esp32
```
Налаштування через Serial-консоль (115200): `help`, `show`, `set ssid Wokwi-GUEST`, `set serial LL-0001`, `set token <токен>`, `set t_min 2`, `status`, `measure`, `upload`, `factory-reset yes`. Шлюз на сервері: `python -m app.mqtt_gateway` зі змінними `MQTT_HOST`, `MQTT_PORT`, `MQTT_TLS`.
