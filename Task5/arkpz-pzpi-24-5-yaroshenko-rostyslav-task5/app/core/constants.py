from datetime import timedelta
from decimal import Decimal
from http import HTTPStatus
from typing import Final

from app.core.enums import InstructionSection, IntakeStatus, JobName, Locale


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
    DEDUPE_KEY: Final = 150
    HOST_NAME: Final = 63
    JOB_NAME: Final = 50
    FINGERPRINT: Final = 64
    CERTIFICATE_SERIAL: Final = 40


class Validation:
    SERIAL_NUMBER_PATTERN: Final = r"^[A-Za-z0-9_-]+$"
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
    HOST_NAME_PATTERN: Final = r"^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$"
    AGE_MAX_YEARS: Final = 130
    ROOM_TEMPERATURE_HOURS_MAX: Final = 8760
    CLOCK_SKEW: Final = timedelta(minutes=5)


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


class DeviceMessaging:
    TOPIC_ROOT: Final = "likolens/v1/devices"
    TELEMETRY: Final = "telemetry"
    STATUS: Final = "status"
    CONFIG: Final = "config"
    SEPARATOR: Final = "\n"
    SIGNATURE_HEX_LENGTH: Final = 64
    MAX_CLOCK_SKEW: Final = timedelta(minutes=5)
    QOS: Final = 1
    KEEPALIVE_S: Final = 60
    PUBLISH_TIMEOUT_S: Final = 10
    RECONNECT_MIN_S: Final = 1
    RECONNECT_MAX_S: Final = 120
    PAYLOAD_MAX_BYTES: Final = 65536
    ALARM_MAX_LENGTH: Final = 16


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
    CONFIDENCE_STEP: Final = Decimal("0.001")
    NAME_WEIGHT: Final = 0.5
    STRENGTH_WEIGHT: Final = 0.2
    FORM_WEIGHT: Final = 0.15
    MANUFACTURER_WEIGHT: Final = 0.15
    UNIT_MISMATCH_SCORE: Final = 0.5
    CONFIDENT_SCORE: Final = 0.85
    CANDIDATE_SCORE: Final = 0.6
    MAX_CANDIDATES: Final = 3
    PREFILTER_SIMILARITY: Final = 0.3
    PREFILTER_LIMIT: Final = 200
    WINDOW_TOLERANCE: Final = 1


class ImageRules:
    MAX_SIDE_PX: Final = 1800
    MAX_PIXELS: Final = 50_000_000
    CONTRAST_CLIP_LIMIT: Final = 2.0
    CONTRAST_GRID: Final = (8, 8)
    MAX_SKEW_DEGREES: Final = 15.0
    MIN_SKEW_DEGREES: Final = 0.5
    OCR_LANGUAGES: Final = "ukr+eng"
    OCR_CONFIG: Final = "--psm 11"
    OCR_TIMEOUT_S: Final = 30


class IntakeRules:
    FINAL_STATUSES: Final = frozenset({IntakeStatus.TAKEN, IntakeStatus.MISSED})
    USER_SETTABLE_STATUSES: Final = frozenset({IntakeStatus.TAKEN, IntakeStatus.SNOOZED, IntakeStatus.MISSED})
    SNOOZE_MINUTES: Final = 10
    MAX_SNOOZES: Final = 3
    MISSED_AFTER_MINUTES: Final = 60
    LOW_STOCK_DAYS: Final = 3
    ADHERENCE_PERIOD_DAYS: Final = 30
    PERCENT_STEP: Final = Decimal("0.1")


class ExpiryRules:
    NOTICE_DAYS: Final = (30, 7)


class MonitoringRules:
    CONSECUTIVE_READINGS: Final = 3
    CRITICAL_DEVIATION_C: Final = Decimal(2)
    CRITICAL_DURATION: Final = timedelta(minutes=30)
    FREEZING_POINT_C: Final = Decimal(0)
    COLD_CHAIN_MAX_C: Final = Decimal(8)
    LIGHT_LIMIT_LUX: Final = 200
    OFFLINE_AFTER_MINUTES: Final = 10
    OFFLINE_MISSED_INTERVALS: Final = 2
    LOW_BATTERY_PERCENT: Final = 15


class KineticModel:
    ACTIVATION_ENERGY_J_MOL: Final = 83_144.0
    GAS_CONSTANT_J_MOL_K: Final = 8.3144
    KELVIN_OFFSET: Final = 273.15
    SHORT_WINDOW: Final = timedelta(hours=24)
    LONG_WINDOW: Final = timedelta(days=30)
    MAX_READING_GAP: Final = timedelta(hours=1)
    RISK_REMINDER_DAYS: Final = 7
    TEMPERATURE_STEP: Final = Decimal("0.01")
    HOURS_STEP: Final = Decimal("0.1")


class InstructionRules:
    SHORT_SENTENCES: Final = 2
    LIST_MIN_PARTS: Final = 3
    SHORT_SECTIONS: Final = (
        InstructionSection.INDICATIONS,
        InstructionSection.DOSAGE,
        InstructionSection.CONTRAINDICATIONS,
    )
    CRITICAL_SECTIONS: Final = frozenset(
        {InstructionSection.DOSAGE, InstructionSection.CONTRAINDICATIONS, InstructionSection.STORAGE}
    )
    LIST_SECTIONS: Final = frozenset({InstructionSection.CONTRAINDICATIONS, InstructionSection.SIDE_EFFECTS})
    ALLERGY_STEM_LENGTH: Final = 6
    NON_SPECIFIC_ALLERGENS: Final = frozenset({"кислота"})


class PlanLimitDefaults:
    FREE_RECOGNITIONS_PER_MONTH: Final = 10
    FREE_SCHEDULED_DRUGS: Final = 3
    FREE_DEVICES: Final = 1


class JobSchedule:
    INTERVALS: Final = {
        JobName.INTAKE_LIFECYCLE: timedelta(minutes=1),
        JobName.DEVICE_MONITORING: timedelta(minutes=1),
        JobName.EXPIRY_CONTROL: timedelta(hours=1),
        JobName.STORAGE_RISK: timedelta(hours=1),
        JobName.INTAKE_PLANNING: timedelta(hours=12),
        JobName.CERTIFICATE_EXPIRY: timedelta(hours=24),
        JobName.PHOTO_RETENTION: timedelta(hours=24),
        JobName.DATABASE_BACKUP: timedelta(hours=24),
    }
    RETRY_DELAY: Final = timedelta(minutes=5)
    BATCH_SIZE: Final = 500
    LOCK_NAMESPACE: Final = 4_201


class BackupRules:
    FILE_PREFIX: Final = "likolens_"
    FILE_SUFFIX: Final = ".zip"
    NAME_PATTERN: Final = r"^likolens_\d{8}T\d{12}Z\.zip$"
    TIMESTAMP_FORMAT: Final = "%Y%m%dT%H%M%S%fZ"
    MANIFEST: Final = "manifest.json"
    KEEP_FILES: Final = 14
    LOCK_TIMEOUT_MS: Final = 10_000


class RetentionRules:
    PHOTO_DAYS: Final = 30


class CertificateRules:
    AUTHORITY_NAME: Final = "LikoLens Root CA"
    ORGANIZATION: Final = "LikoLens"
    AUTHORITY_DAYS: Final = 3650
    LEAF_DAYS: Final = 365
    MAX_LEAF_DAYS: Final = 825
    EXPIRY_NOTICE_DAYS: Final = 30
    REVOCATION_LIST_DAYS: Final = 7
    LOCK_KEY: Final = 1


class BrokerSetup:
    AUTHORITY_NAME: Final = "LikoLens MQTT CA"
    ORGANIZATION: Final = "LikoLens"
    AUTHORITY_VALIDITY: Final = timedelta(days=3650)
    SERVER_VALIDITY: Final = timedelta(days=825)
    RENEW_BEFORE: Final = timedelta(days=30)
    AUTHORITY_CERT: Final = "ca.crt"
    AUTHORITY_KEY: Final = "ca.key"
    SERVER_CERT: Final = "server.crt"
    SERVER_KEY: Final = "server.key"
    BRIDGE_CONFIG: Final = "bridge.conf"
    INTERNAL_HOSTS: Final = ("mosquitto", "localhost")
    INTERNAL_ADDRESSES: Final = ("127.0.0.1",)
    PRIVATE_KEY_MODE: Final = 0o600
    PUBLIC_FILE_MODE: Final = 0o644
    SYSTEM_CA_BUNDLE: Final = "/etc/ssl/certs/ca-certificates.crt"
    BRIDGE_NAME: Final = "public-broker"
    BRIDGE_PROTOCOL: Final = "mqttv311"
    INBOUND_KINDS: Final = (DeviceMessaging.TELEMETRY, DeviceMessaging.STATUS)
    OUTBOUND_KINDS: Final = (DeviceMessaging.CONFIG,)
    HOST_PATTERN: Final = r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$"
    CLIENT_ID_PATTERN: Final = r"^[A-Za-z0-9_-]{1,64}$"
    DEFAULT_PUBLIC_HOST: Final = "localhost"
    DEFAULT_BRIDGE_PORT: Final = 8883
    DEFAULT_BRIDGE_CLIENT_ID: Final = "likolens-bridge"


class EnvironmentSetup:
    PLACEHOLDER: Final = "CHANGE_ME"
    SECRET_BYTES: Final = 32
    PASSWORD_BYTES: Final = 18
    CLIENT_SUFFIX_BYTES: Final = 4
    HEX_SECRETS: Final = frozenset({"JWT_SECRET"})
    BASE64_SECRETS: Final = frozenset({"FIELD_ENCRYPTION_KEY"})
    CLIENT_IDS: Final = frozenset({"MQTT_BRIDGE_CLIENT_ID"})
    APPENDED_HEADER: Final = "# Added by scripts/init_env.py"
    COMMENT: Final = "#"
    ASSIGNMENT: Final = "="
    FILE_MODE: Final = 0o600


class Heartbeat:
    WORKER: Final = "worker"
    GATEWAY: Final = "gateway"
    FILE_SUFFIX: Final = ".alive"
    GATEWAY_INTERVAL_S: Final = 15
    MAX_AGE: Final = timedelta(minutes=2)
    MISSED_CYCLES: Final = 3


class DeploymentCheck:
    API_PREFIX: Final = "/api/v1"
    OUT_DIR: Final = ("deploy", "out")
    HTTPS_ROOT: Final = "https-root.crt"
    MQTT_CA: Final = "mqtt-ca.crt"
    DEMO_DEVICE_ENV: Final = "demo-device.env"
    DEFAULT_HOST: Final = "localhost"
    DEFAULT_HTTP_PORT: Final = 80
    DEFAULT_HTTPS_PORT: Final = 443
    DEFAULT_MQTTS_PORT: Final = 8883
    TEMPERATURES: Final = (5.0, 5.2, 5.1)
    EMAIL_DOMAIN: Final = "likolens.app"
    SUFFIX_BYTES: Final = 6
    HTTP_TIMEOUT_S: Final = 15.0
    READING_STEP: Final = timedelta(minutes=1)
    REDIRECT_STATUSES: Final = frozenset(
        {
            HTTPStatus.MOVED_PERMANENTLY,
            HTTPStatus.FOUND,
            HTTPStatus.TEMPORARY_REDIRECT,
            HTTPStatus.PERMANENT_REDIRECT,
        }
    )
    REQUIRED_HEADERS: Final = ("strict-transport-security", "x-content-type-options", "x-frame-options")
    HIDDEN_HEADER: Final = "server"
    ACL_PROBE_WAIT_S: Final = 3.0


class TransferRules:
    MAX_ROWS: Final = 5000
    LIST_SEPARATOR: Final = "|"
    PAIR_SEPARATOR: Final = "="
    CSV_ENCODING: Final = "utf-8-sig"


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
    ACCOUNT_EXPORT: Final = "account.export"
    ACCOUNT_DELETE: Final = "account.delete"
    CAREGIVER_ASSIGN: Final = "account.caregiver_assign"
    SETTINGS_UPDATE: Final = "admin.settings_update"
    CATALOG_IMPORT: Final = "admin.catalog_import"
    CATALOG_EXPORT: Final = "admin.catalog_export"
    BACKUP_CREATE: Final = "admin.backup_create"
    BACKUP_RESTORE: Final = "admin.backup_restore"
    BACKUP_DELETE: Final = "admin.backup_delete"
    CERTIFICATE_ISSUE: Final = "admin.certificate_issue"
    CERTIFICATE_REVOKE: Final = "admin.certificate_revoke"
    JOB_RUN: Final = "admin.job_run"


class Formats:
    DATE: Final = "%d.%m.%Y"
    MOMENT: Final = "%d.%m.%Y %H:%M"
    ELLIPSIS: Final = "…"
    FAHRENHEIT_RATIO: Final = Decimal("1.8")
    FAHRENHEIT_OFFSET: Final = Decimal(32)
