# LikoLens — розгортання програмної системи (ЛР №5)

REST API та IoT-клієнт програмної системи LikoLens: розпізнавання препаратів за фото, спрощені інструкції, розклад прийому, контроль умов зберігання за даними IoT-модуля та адміністрування. ЛР №5 додає розгортання всієї системи однією командою: HTTPS-проксі, MQTT-брокер з TLS і контролем доступу, генерацію секретів і сертифікатів, перевірку стану сервісів і наскрізний тест розгорнутої системи.

## Стек
Python 3.13 · FastAPI · SQLAlchemy 2 (ORM) · Alembic · PostgreSQL 17 (pg_trgm) · Pydantic 2 · JWT · Argon2id · AES-256-GCM · OpenCV · Tesseract OCR · pytest

## Структура
```
app/
  core/          конфігурація, константи, перелічення, безпека, шифрування, i18n, винятки
  db/            Base, міксини, сесія, тип EncryptedText
  models/        ORM-моделі (23 таблиці)
  domain/        математичні методи та правила без доступу до БД
  integrations/  розпізнавання штрихкоду й тексту (OpenCV, Tesseract), клієнт MQTT
  deployment/    генерація .env із секретами, сертифікати брокера, конфігурація мосту MQTT
  simulation/    імітація IoT-модуля через MQTT TLS з підписаними повідомленнями
  resources/     словники термінів і хвороб
  repositories/  доступ до даних (запити SQLAlchemy)
  services/      бізнес-логіка та межі транзакцій
  schemas/       Pydantic-схеми запитів і відповідей
  worker.py      виконання фонових завдань за розкладом
  mqtt_gateway.py  шлюз MQTT: приймає підписані повідомлення IoT-модулів і надсилає їм конфігурацію
  healthcheck.py перевірка пульсу фонових процесів для Docker
  api/           залежності, обробники помилок, роутери /api/v1
alembic/         міграції
scripts/         seed.py (демо-дані), export_openapi.py, simulate_device.py (HTTPS), simulate_mqtt_device.py (MQTT),
                 init_env.py, prepare_broker.py, smoke_test.py (наскрізна перевірка розгортання)
tests/           модульні та інтеграційні тести
firmware/        прошивка IoT-модуля для ESP32 (PlatformIO, C++17)
deploy/          deploy.ps1 / deploy.sh, Caddyfile, конфігурація й ACL брокера Mosquitto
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

## Розгортання
Потрібні Docker Engine 25+ з Compose v2 і вільні порти 80, 443, 8883 (змінюються в `.env`). Windows:
```powershell
.\deploy\deploy.ps1 -Seed -Check
```
Linux-сервер:
```sh
./deploy/deploy.sh --seed --check
```
Скрипт збирає образ, створює `.env` з `.env.example` (кожен `CHANGE_ME` замінюється випадковим секретом, наявні значення не змінюються), запускає сервіси й чекає, доки всі стануть healthy, за `-Seed` завантажує демо-дані, експортує в `deploy/out/` кореневі сертифікати HTTPS і MQTT та облікові дані демо-модуля, за `-Check` запускає `scripts/smoke_test.py`.

| Сервіс | Призначення |
|---|---|
| `proxy` (Caddy) | HTTPS на 443 з перенаправленням з 80, заголовки безпеки; для `localhost` і IP — власний CA, для домену — сертифікат Let's Encrypt |
| `api` | FastAPI (uvicorn), доступний лише через проксі |
| `worker` | фонові завдання за розкладом |
| `gateway` | шлюз MQTT → сервіси телеметрії |
| `mosquitto` | MQTT 1883 у внутрішній мережі (шлюз з паролем), 8883 з TLS для модулів |
| `broker-setup`, `broker-auth` | одноразово: CA і сертифікат брокера, міст, файл паролів, ACL |
| `migrate` | одноразово: міграції Alembic |
| `db` | PostgreSQL 17, доступна лише всередині мережі Compose |

Модуль може публікувати тільки у свої теми: у ACL `likolens/v1/devices/%c/...`, де `%c` — ідентифікатор клієнта, що дорівнює серійному номеру. Шлюз підключається як `likolens-gateway` з паролем `MQTT_GATEWAY_PASSWORD`. За замовчуванням міст вимкнено. Для демонстрації з симулятором Wokwi, який не бачить локальну мережу, задайте `MQTT_BRIDGE_HOST=broker.emqx.io`: брокер пересилатиме телеметрію й стан модулів з публічного брокера, а конфігурацію — назад. Через публічний брокер проходять серійні номери й межі зберігання всіх модулів, тому на робочому сервері міст має бути вимкнено. Обмеження: модулі підключаються до брокера без власного сертифіката, тож клієнт, який знає серійний номер, може перехопити сесію модуля; підробити дані не дає підпис HMAC. Наступний крок — mTLS із сертифікатами пристроїв, які вже видає API адміністрування.

`PUBLIC_HOST` — ім'я, за яким клієнти звертаються до сервера: `localhost`, IP-адреса в локальній мережі або домен. Сертифікат брокера містить це ім'я, тому після його зміни достатньо повторити розгортання. Для локальної розробки поза Docker додайте в `.env` `DATABASE_URL` і `TEST_DATABASE_URL`.

Перевірка і супровід:
```powershell
docker compose ps
docker compose logs -f gateway
.\.venv\Scripts\python -m scripts.smoke_test
.\.venv\Scripts\python -m scripts.simulate_mqtt_device 5 9 11 12 --humidity 50
docker compose down
```
`simulate_mqtt_device.py` бере серійний номер і токен з `deploy/out/demo-device.env`. Резервні копії, сертифікати пристроїв, імпорт і експорт довідника, статистика й журнал аудиту — у розділі `admin` Swagger UI (`https://localhost/docs`). Щоб браузер довіряв сертифікату, імпортуйте `deploy/out/https-root.crt` у довірені кореневі сертифікати.

## CI
`.github/workflows/ci.yml` у корені репозиторію на кожен push і pull request запускає для ЛР №2–5 ruff, mypy, міграції з `alembic check`, тести на PostgreSQL 17 і збирання Docker-образу.
Для ЛР №4–5 окремий job виконує модульні тести прошивки (`pio test -e native`) і збирання для ESP32 (`pio run -e esp32`). Для ЛР №5 job `deploy` розгортає всю систему скриптом `deploy.sh` і запускає наскрізну перевірку.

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
Налаштування через Serial-консоль (115200): `help`, `show`, `set ssid Wokwi-GUEST`, `set serial LL-0001`, `set token <токен>`, `set t_min 2`, `status`, `measure`, `upload`, `factory-reset yes`. Шлюз на сервері: `python -m app.mqtt_gateway` зі змінними `MQTT_HOST`, `MQTT_PORT`, `MQTT_TLS`. Модуль у Wokwi підключається до `broker.emqx.io:8883`, а розгорнутий сервер отримує його повідомлення через міст брокера.
