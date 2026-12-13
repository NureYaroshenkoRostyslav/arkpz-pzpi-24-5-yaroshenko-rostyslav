from collections.abc import Mapping
from contextvars import ContextVar

from app.core.constants import Defaults
from app.core.enums import Locale

DEFAULT_LOCALE = Defaults.LOCALE
_current_locale: ContextVar[Locale] = ContextVar("current_locale", default=DEFAULT_LOCALE)

MESSAGES: dict[Locale, dict[str, str]] = {
    Locale.UK: {
        "internal_error": "Внутрішня помилка сервера",
        "validation_error": "Помилка перевірки даних запиту",
        "not_found": "{entity} не знайдено",
        "email_taken": "Користувач з такою електронною поштою вже існує",
        "invalid_credentials": "Неправильна електронна пошта або пароль",
        "user_inactive": "Обліковий запис заблоковано",
        "invalid_token": "Недійсний або прострочений токен",
        "not_authenticated": "Потрібна автентифікація",
        "forbidden": "Недостатньо прав для виконання операції",
        "invalid_device_token": "Недійсний токен пристрою",
        "device_inactive": "Пристрій вимкнено",
        "serial_taken": "Пристрій з таким серійним номером уже зареєстровано",
        "barcode_taken": "Препарат з таким штрихкодом уже існує",
        "location_name_taken": "Місце зберігання з такою назвою вже існує",
        "drug_in_use": "Препарат використовується в аптечках користувачів",
        "invalid_temperature_range": "Мінімальна температура перевищує максимальну",
        "invalid_date_range": "Дата завершення раніша за дату початку",
        "intake_already_final": "Прийом уже має остаточний статус",
        "unsupported_file": "Непідтримуваний тип файлу",
        "file_too_large": "Файл перевищує допустимий розмір {limit} МБ",
        "cannot_change_self": "Не можна змінити роль або заблокувати власний обліковий запис",
        "invalid_timezone": "Невідомий часовий пояс",
        "manufacturer_taken": "Виробник з такою назвою вже існує",
        "substance_taken": "Діюча речовина з такою назвою вже існує",
        "invalid_intake_status": "Недопустимий новий статус прийому",
        "conflict": "Конфлікт даних",
    },
    Locale.EN: {
        "internal_error": "Internal server error",
        "validation_error": "Request validation failed",
        "not_found": "{entity} not found",
        "email_taken": "A user with this email already exists",
        "invalid_credentials": "Invalid email or password",
        "user_inactive": "The account is blocked",
        "invalid_token": "Invalid or expired token",
        "not_authenticated": "Authentication required",
        "forbidden": "Insufficient permissions for this operation",
        "invalid_device_token": "Invalid device token",
        "device_inactive": "The device is disabled",
        "serial_taken": "A device with this serial number is already registered",
        "barcode_taken": "A drug with this barcode already exists",
        "location_name_taken": "A storage location with this name already exists",
        "drug_in_use": "The drug is used in users' medicine cabinets",
        "invalid_temperature_range": "Minimum temperature exceeds maximum temperature",
        "invalid_date_range": "End date is earlier than start date",
        "intake_already_final": "The intake already has a final status",
        "unsupported_file": "Unsupported file type",
        "file_too_large": "File exceeds the allowed size of {limit} MB",
        "cannot_change_self": "You cannot change the role of or block your own account",
        "invalid_timezone": "Unknown time zone",
        "manufacturer_taken": "A manufacturer with this name already exists",
        "substance_taken": "An active substance with this name already exists",
        "invalid_intake_status": "Invalid new intake status",
        "conflict": "Data conflict",
    },
}

ENTITY_NAMES: dict[Locale, dict[str, str]] = {
    Locale.UK: {
        "active_substance": "Діючу речовину",
        "alert": "Сповіщення про інцидент",
        "cabinet_item": "Препарат в аптечці",
        "device": "Пристрій",
        "drug": "Препарат",
        "health_profile": "Профіль здоров'я",
        "instruction": "Інструкцію",
        "intake": "Прийом",
        "manufacturer": "Виробника",
        "notification": "Сповіщення",
        "recognition": "Розпізнавання",
        "schedule": "Розклад",
        "storage_location": "Місце зберігання",
        "user": "Користувача",
    },
    Locale.EN: {
        "active_substance": "Active substance",
        "alert": "Alert",
        "cabinet_item": "Cabinet item",
        "device": "Device",
        "drug": "Drug",
        "health_profile": "Health profile",
        "instruction": "Instruction",
        "intake": "Intake",
        "manufacturer": "Manufacturer",
        "notification": "Notification",
        "recognition": "Recognition",
        "schedule": "Schedule",
        "storage_location": "Storage location",
        "user": "User",
    },
}


def parse_accept_language(header: str | None) -> Locale:
    if not header:
        return DEFAULT_LOCALE
    supported = {locale.value for locale in Locale}
    candidates = [_parse_language_range(part) for part in header.split(",")]
    acceptable = [(weight, lang) for weight, lang in candidates if weight > 0 and lang in supported]
    if not acceptable:
        return DEFAULT_LOCALE
    return Locale(max(acceptable, key=lambda candidate: candidate[0])[1])


def _parse_language_range(part: str) -> tuple[float, str]:
    lang, *params = (token.strip() for token in part.split(";"))
    weight = 1.0
    for param in params:
        name, _, value = param.partition("=")
        if name.strip().lower() == "q":
            try:
                weight = float(value)
            except ValueError:
                weight = 0.0
    return weight, lang.split("-")[0].lower()


def set_locale(locale: Locale) -> None:
    _current_locale.set(locale)


def get_locale() -> Locale:
    return _current_locale.get()


def translate(key: str, params: Mapping[str, object] | None = None, locale: Locale | None = None) -> str:
    active = locale or get_locale()
    template = MESSAGES[active].get(key) or MESSAGES[DEFAULT_LOCALE].get(key, key)
    values = dict(params or {})
    entity = values.get("entity")
    if isinstance(entity, str):
        values["entity"] = ENTITY_NAMES[active].get(entity, entity)
    return template.format(**values)
