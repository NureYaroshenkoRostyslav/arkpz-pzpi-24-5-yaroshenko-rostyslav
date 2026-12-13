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
