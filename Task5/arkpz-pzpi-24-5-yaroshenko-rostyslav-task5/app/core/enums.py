from enum import StrEnum


class UserRole(StrEnum):
    USER = "user"
    CAREGIVER = "caregiver"
    ORGANIZATION = "organization"
    ADMIN = "admin"


class Locale(StrEnum):
    UK = "uk"
    EN = "en"


class UnitSystem(StrEnum):
    METRIC = "metric"
    IMPERIAL = "imperial"


class SubscriptionPlan(StrEnum):
    FREE = "free"
    PREMIUM = "premium"


class Sex(StrEnum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"


class InstructionLevel(StrEnum):
    SHORT = "short"
    DETAILED = "detailed"


class RecognitionStatus(StrEnum):
    PENDING = "pending"
    DONE = "done"
    AMBIGUOUS = "ambiguous"
    FAILED = "failed"


class LocationKind(StrEnum):
    CABINET = "cabinet"
    FRIDGE = "fridge"
    BAG = "bag"
    OTHER = "other"


class CabinetItemStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    FINISHED = "finished"


class IntakeStatus(StrEnum):
    PLANNED = "planned"
    REMINDED = "reminded"
    TAKEN = "taken"
    SNOOZED = "snoozed"
    MISSED = "missed"


class DeviceStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class AlertParameter(StrEnum):
    TEMPERATURE = "temperature"
    HUMIDITY = "humidity"
    LIGHT = "light"


class AlertSeverity(StrEnum):
    WARNING = "warning"
    CRITICAL = "critical"


class AlertStatus(StrEnum):
    ACTIVE = "active"
    CLOSED = "closed"


class ConnectionStatus(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"


class StorageRisk(StrEnum):
    NO_DATA = "no_data"
    SAFE = "safe"
    REDUCED_EFFICACY = "reduced_efficacy"
    EXPOSURE_EXHAUSTED = "exposure_exhausted"


class InstructionSection(StrEnum):
    INDICATIONS = "indications"
    DOSAGE = "dosage"
    CONTRAINDICATIONS = "contraindications"
    SIDE_EFFECTS = "side_effects"
    INTERACTIONS = "interactions"
    STORAGE = "storage"


class NotificationKind(StrEnum):
    INTAKE_REMINDER = "intake_reminder"
    INTAKE_MISSED = "intake_missed"
    CAREGIVER_INTAKE_MISSED = "caregiver_intake_missed"
    LOW_STOCK = "low_stock"
    EXPIRY_SOON = "expiry_soon"
    EXPIRED = "expired"
    INCIDENT_OPENED = "incident_opened"
    INCIDENT_CLOSED = "incident_closed"
    STORAGE_RISK = "storage_risk"
    DEVICE_OFFLINE = "device_offline"
    LOW_BATTERY = "low_battery"
    CERTIFICATE_EXPIRING = "certificate_expiring"


class CertificateKind(StrEnum):
    AUTHORITY = "authority"
    SERVER = "server"
    DEVICE = "device"


class JobName(StrEnum):
    INTAKE_LIFECYCLE = "intake_lifecycle"
    INTAKE_PLANNING = "intake_planning"
    EXPIRY_CONTROL = "expiry_control"
    DEVICE_MONITORING = "device_monitoring"
    STORAGE_RISK = "storage_risk"
    CERTIFICATE_EXPIRY = "certificate_expiry"
    PHOTO_RETENTION = "photo_retention"
    DATABASE_BACKUP = "database_backup"


class JobStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class TransferFormat(StrEnum):
    JSON = "json"
    CSV = "csv"
