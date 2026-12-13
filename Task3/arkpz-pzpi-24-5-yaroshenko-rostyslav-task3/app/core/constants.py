from decimal import Decimal
from http import HTTPStatus
from typing import Final

from app.core.enums import IntakeStatus, Locale


class FieldLength:
    EMAIL: Final = 255
    PASSWORD_HASH: Final = 255
    PERSON_NAME: Final = 120
    SHORT_NAME: Final = 80
    TITLE: Final = 200
    TIMEZONE: Final = 64
    ENUM: Final = 20
    LOCALE: Final = 5
    TOKEN_HASH: Final = 64
    BARCODE: Final = 13
    REGISTRATION_NUMBER: Final = 50
    DOSAGE_FORM: Final = 100
    STRENGTH: Final = 100
    COUNTRY: Final = 100
    URL: Final = 500
    NOTE: Final = 500
    TAG: Final = 50
    UNIT: Final = 20
    SERIAL_NUMBER: Final = 32
    FIRMWARE_VERSION: Final = 20
    ALERT_MESSAGE: Final = 300
    NOTIFICATION_KIND: Final = 50
    AUDIT_ACTION: Final = 100
    AUDIT_ENTITY: Final = 50
    ENTITY_ID: Final = 64
    IP_ADDRESS: Final = 45
    SETTING_KEY: Final = 100


class Validation:
    PASSWORD_MIN_LENGTH: Final = 8
    PASSWORD_MAX_LENGTH: Final = 128
    WEIGHT_MAX_KG: Final = 500
    TEMPERATURE_MIN_C: Final = -50
    TEMPERATURE_MAX_C: Final = 80
    PERCENT_MIN: Final = 0
    PERCENT_MAX: Final = 100
    LIGHT_MAX_LUX: Final = 200_000
    MEASURE_INTERVAL_MIN_S: Final = 10
    MEASURE_INTERVAL_MAX_S: Final = 3600
    DEFAULT_MEASURE_INTERVAL_S: Final = 60
    TELEMETRY_BATCH_MAX: Final = 500
    INTAKE_TIMES_MAX: Final = 12
    BARCODE_PATTERN: Final = r"^\d{8}$|^\d{13}$"


class Amount:
    QUANTITY_DIGITS: Final = 8
    DOSE_DIGITS: Final = 6
    DECIMAL_PLACES: Final = 2


class Pagination:
    DEFAULT_LIMIT: Final = 20
    MAX_LIMIT: Final = 100
    TELEMETRY_MAX_POINTS: Final = 5000


class ApiDocs:
    ERROR_STATUSES: Final = (
        HTTPStatus.BAD_REQUEST,
        HTTPStatus.UNAUTHORIZED,
        HTTPStatus.FORBIDDEN,
        HTTPStatus.NOT_FOUND,
        HTTPStatus.CONFLICT,
        HTTPStatus.UNPROCESSABLE_ENTITY,
    )


class Search:
    TRIGRAM_SIMILARITY_THRESHOLD: Final = 0.2
    LIKE_ESCAPE: Final = "\\"


class Crypto:
    AES_KEY_BYTES: Final = 32
    GCM_NONCE_BYTES: Final = 12
    SECRET_TOKEN_BYTES: Final = 32
    JWT_SECRET_MIN_LENGTH: Final = 32


class Tokens:
    ACCESS_TYPE: Final = "access"
    BEARER: Final = "bearer"
    DEVICE_HEADER: Final = "X-Device-Token"


class Uploads:
    EXTENSIONS: Final = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    ALLOWED_IMAGE_TYPES: Final = frozenset(EXTENSIONS)
    SIGNATURES: Final[dict[str, tuple[tuple[int, bytes], ...]]] = {
        "image/jpeg": ((0, b"\xff\xd8\xff"),),
        "image/png": ((0, b"\x89PNG\r\n\x1a\n"),),
        "image/webp": ((0, b"RIFF"), (8, b"WEBP")),
    }
    BYTES_IN_MB: Final = 1024 * 1024


class RecognitionRules:
    EXACT_MATCH_CONFIDENCE: Final = Decimal("1.000")


class IntakeRules:
    FINAL_STATUSES: Final = frozenset({IntakeStatus.TAKEN, IntakeStatus.MISSED})
    USER_SETTABLE_STATUSES: Final = frozenset({IntakeStatus.TAKEN, IntakeStatus.SNOOZED, IntakeStatus.MISSED})


class Defaults:
    TIMEZONE: Final = "Europe/Kyiv"
    LOCALE: Final = Locale.UK


class AuditAction:
    REGISTER: Final = "auth.register"
    LOGIN: Final = "auth.login"
    LOGOUT: Final = "auth.logout"
    USER_UPDATE: Final = "admin.user_update"
    USER_DELETE: Final = "admin.user_delete"
    DRUG_CREATE: Final = "admin.drug_create"
    DRUG_UPDATE: Final = "admin.drug_update"
    DRUG_DELETE: Final = "admin.drug_delete"
    INSTRUCTION_CREATE: Final = "admin.instruction_create"
    DEVICE_REGISTER: Final = "device.register"
    DEVICE_TOKEN_ROTATE: Final = "device.token_rotate"
