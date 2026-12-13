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
        "plan_limit_exceeded": "Вичерпано ліміт тарифного плану: {limit}",
        "snooze_limit_reached": "Прийом можна відкласти не більше ніж {limit} рази",
        "cabinet_item_not_usable": "Препарат прострочений або вже не використовується",
        "image_too_large": "Зображення має завелику роздільність",
        "reading_from_future": "Час вимірювання випереджає час сервера",
        "admin_self_delete": "Адміністратор не може видалити власний обліковий запис",
        "job_already_running": "Завдання вже виконується",
        "backup_schema_mismatch": "Резервну копію створено для іншої версії схеми бази даних",
        "backup_corrupted": "Резервну копію пошкоджено",
        "restore_busy": "База даних зайнята, повторіть відновлення пізніше",
        "certificate_subject_required": "Вкажіть пристрій або ім'я сервера",
        "authority_not_revocable": "Кореневий сертифікат не можна відкликати",
        "authority_key_missing": "Закритий ключ центру сертифікації недоступний",
        "too_many_rows": "Файл містить понад {limit} рядків",
        "invalid_import_file": "Файл імпорту має неправильний формат",
        "storage_conflict": "{first} і {second} потребують різної температури. Зберігайте їх у різних місцях",
        "storage_risk_no_data": "Недостатньо даних для оцінки",
        "storage_risk_safe": "Умови зберігання не порушено",
        "storage_risk_reduced_efficacy": "Препарат може мати знижену ефективність. Зверніться до фармацевта",
        "storage_risk_exposure_exhausted": "Вичерпано допустимий час поза холодильником. "
        "Не використовуйте препарат без консультації фармацевта",
        "severity_warning": "попередження",
        "severity_critical": "критичний",
        "incident_temperature": "Відхилення температури до {deviation}",
        "incident_humidity": "Перевищення вологості до {deviation}",
        "incident_light": "Перевищення освітленості до {deviation}",
        "section_indications": "Для чого застосовують",
        "section_dosage": "Як приймати",
        "section_contraindications": "Коли не можна приймати",
        "section_side_effects": "Можливі побічні реакції",
        "section_interactions": "Взаємодія з іншими ліками",
        "section_storage": "Як зберігати",
        "warning_pregnancy": "У профілі зазначено вагітність: є обмеження щодо застосування",
        "warning_children_under": "Препарат протипоказаний дітям до {detail} р.",
        "warning_substance_allergy": "Можлива алергія на діючу речовину: {detail}",
        "warning_alcohol": "Протипоказано при вживанні алкоголю",
        "warning_bleeding_disorder": "Протипоказано при схильності до кровотеч",
        "warning_heart_failure": "Протипоказано при серцевій недостатності",
        "warning_hypoglycemia": "Протипоказано при гіпоглікемії",
        "warning_kidney_failure": "Протипоказано при нирковій недостатності",
        "warning_kidney_stones": "Протипоказано при сечокам'яній хворобі",
        "warning_liver_failure": "Протипоказано при захворюваннях печінки",
        "warning_penicillin_allergy": "Протипоказано при алергії на пеніциліни",
        "warning_peptic_ulcer": "Протипоказано при виразковій хворобі",
        "warning_thrombosis": "Протипоказано при схильності до тромбозів",
        "warning_lactation": "Не рекомендовано під час годування груддю",
        "warning_diabetes": "Потрібна обережність при цукровому діабеті",
        "warning_asthma": "Потрібна обережність при астмі",
        "warning_epilepsy": "Потрібна обережність при епілепсії",
        "warning_glaucoma": "Протипоказано при глаукомі",
        "intake_reminder_title": "Час прийняти {drug}",
        "intake_reminder_body": "Доза: {dose}. Заплановано на {moment}",
        "intake_missed_title": "Пропущено прийом: {drug}",
        "intake_missed_body": "Прийом {dose}, запланований на {moment}, не підтверджено",
        "caregiver_intake_missed_title": "{patient}: пропущено прийом ліків",
        "caregiver_intake_missed_body": "Не підтверджено прийом {drug}, {dose}, запланований на {moment}",
        "low_stock_title": "Закінчується {drug}",
        "low_stock_body": "Залишилося {quantity}. Поповніть запас",
        "expiry_soon_title": "Спливає термін придатності: {drug}",
        "expiry_soon_body": "Придатний до {date}, залишилося днів: {days}",
        "expired_title": "Прострочено: {drug}",
        "expired_body": "Термін придатності минув {date}. Не приймайте препарат і здайте його на утилізацію",
        "incident_opened_title": "{location}: порушено умови зберігання",
        "incident_opened_body": "{description}. Рівень: {severity}. Початок: {started}",
        "incident_closed_title": "{location}: умови зберігання відновлено",
        "incident_closed_body": "{description}. Рівень: {severity}. Тривалість: {minutes} хв",
        "storage_risk_title": "Перевірте препарат {drug}",
        "storage_risk_body": "Середня кінетична температура: {mkt}. {advice}",
        "device_offline_title": "{device}: немає зв'язку",
        "device_offline_body": "Останні дані отримано {moment}",
        "low_battery_title": "{device}: низький заряд",
        "low_battery_body": "Заряд акумулятора: {level} %",
        "certificate_expiring_title": "Спливає строк дії сертифіката {name}",
        "certificate_expiring_body": "Сертифікат дійсний до {moment}. Випустіть новий",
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
        "plan_limit_exceeded": "The plan limit has been reached: {limit}",
        "snooze_limit_reached": "An intake can be snoozed at most {limit} times",
        "cabinet_item_not_usable": "The medicine has expired or is no longer in use",
        "image_too_large": "The image resolution is too high",
        "reading_from_future": "The measurement time is ahead of the server time",
        "admin_self_delete": "An administrator cannot delete their own account",
        "job_already_running": "The job is already running",
        "backup_schema_mismatch": "The backup was created for another database schema version",
        "backup_corrupted": "The backup is corrupted",
        "restore_busy": "The database is busy, try to restore later",
        "certificate_subject_required": "Specify a device or a host name",
        "authority_not_revocable": "The root certificate cannot be revoked",
        "authority_key_missing": "The certificate authority private key is unavailable",
        "too_many_rows": "The file contains more than {limit} rows",
        "invalid_import_file": "The import file has an invalid format",
        "storage_conflict": "{first} and {second} require different temperatures. Store them separately",
        "storage_risk_no_data": "Not enough data to assess the risk",
        "storage_risk_safe": "Storage conditions have been met",
        "storage_risk_reduced_efficacy": "The medicine may be less effective. Consult a pharmacist",
        "storage_risk_exposure_exhausted": "The allowed time outside the fridge is exhausted. "
        "Do not use the medicine without consulting a pharmacist",
        "severity_warning": "warning",
        "severity_critical": "critical",
        "incident_temperature": "Temperature deviation up to {deviation}",
        "incident_humidity": "Humidity exceeded by up to {deviation}",
        "incident_light": "Light exceeded by up to {deviation}",
        "section_indications": "What it is for",
        "section_dosage": "How to take it",
        "section_contraindications": "When not to take it",
        "section_side_effects": "Possible side effects",
        "section_interactions": "Interaction with other medicines",
        "section_storage": "How to store it",
        "warning_pregnancy": "The profile indicates pregnancy: the use is restricted",
        "warning_children_under": "Contraindicated for children under {detail}",
        "warning_substance_allergy": "Possible allergy to the active substance: {detail}",
        "warning_alcohol": "Contraindicated with alcohol use",
        "warning_bleeding_disorder": "Contraindicated with bleeding disorders",
        "warning_heart_failure": "Contraindicated with heart failure",
        "warning_hypoglycemia": "Contraindicated with hypoglycaemia",
        "warning_kidney_failure": "Contraindicated with kidney failure",
        "warning_kidney_stones": "Contraindicated with kidney stones",
        "warning_liver_failure": "Contraindicated with liver disease",
        "warning_penicillin_allergy": "Contraindicated with penicillin allergy",
        "warning_peptic_ulcer": "Contraindicated with peptic ulcer",
        "warning_thrombosis": "Contraindicated with a tendency to thrombosis",
        "warning_lactation": "Not recommended while breastfeeding",
        "warning_diabetes": "Use with caution in diabetes",
        "warning_asthma": "Use with caution in asthma",
        "warning_epilepsy": "Use with caution in epilepsy",
        "warning_glaucoma": "Contraindicated with glaucoma",
        "intake_reminder_title": "Time to take {drug}",
        "intake_reminder_body": "Dose: {dose}. Planned for {moment}",
        "intake_missed_title": "Missed intake: {drug}",
        "intake_missed_body": "The intake of {dose} planned for {moment} was not confirmed",
        "caregiver_intake_missed_title": "{patient}: missed medicine intake",
        "caregiver_intake_missed_body": "The intake of {drug}, {dose}, planned for {moment} is unconfirmed",
        "low_stock_title": "{drug} is running out",
        "low_stock_body": "{quantity} left. Restock it",
        "expiry_soon_title": "{drug} expires soon",
        "expiry_soon_body": "Best before {date}, days left: {days}",
        "expired_title": "{drug} has expired",
        "expired_body": "The medicine expired on {date}. Do not take it and hand it over for disposal",
        "incident_opened_title": "{location}: storage conditions violated",
        "incident_opened_body": "{description}. Severity: {severity}. Started: {started}",
        "incident_closed_title": "{location}: storage conditions restored",
        "incident_closed_body": "{description}. Severity: {severity}. Duration: {minutes} min",
        "storage_risk_title": "Check the medicine {drug}",
        "storage_risk_body": "Mean kinetic temperature: {mkt}. {advice}",
        "device_offline_title": "{device}: no connection",
        "device_offline_body": "The last data was received on {moment}",
        "low_battery_title": "{device}: low battery",
        "low_battery_body": "Battery level: {level} %",
        "certificate_expiring_title": "The certificate {name} expires soon",
        "certificate_expiring_body": "The certificate is valid until {moment}. Issue a new one",
    },
}

ENTITY_NAMES: dict[Locale, dict[str, str]] = {
    Locale.UK: {
        "active_substance": "Діючу речовину",
        "alert": "Сповіщення про інцидент",
        "backup": "Резервну копію",
        "cabinet_item": "Препарат в аптечці",
        "caregiver": "Опікуна",
        "certificate": "Сертифікат",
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
        "backup": "Backup",
        "cabinet_item": "Cabinet item",
        "caregiver": "Caregiver",
        "certificate": "Certificate",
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
