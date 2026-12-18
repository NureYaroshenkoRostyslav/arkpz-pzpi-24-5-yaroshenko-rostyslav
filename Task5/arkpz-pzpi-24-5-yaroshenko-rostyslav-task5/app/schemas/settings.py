from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import (
    BackupRules,
    ExpiryRules,
    IntakeRules,
    MonitoringRules,
    PlanLimitDefaults,
    RetentionRules,
    Validation,
)
from app.core.enums import SubscriptionPlan

Limit = Annotated[int | None, Field(ge=0)]


class SettingsSection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PlanLimits(SettingsSection):
    recognitions_per_month: Limit = None
    scheduled_drugs: Limit = None
    devices: Limit = None


class PlanSettings(SettingsSection):
    free: PlanLimits = PlanLimits(
        recognitions_per_month=PlanLimitDefaults.FREE_RECOGNITIONS_PER_MONTH,
        scheduled_drugs=PlanLimitDefaults.FREE_SCHEDULED_DRUGS,
        devices=PlanLimitDefaults.FREE_DEVICES,
    )
    premium: PlanLimits = PlanLimits()

    def limits_for(self, plan: SubscriptionPlan) -> PlanLimits:
        return self.premium if plan is SubscriptionPlan.PREMIUM else self.free


class IntakeSettings(SettingsSection):
    snooze_minutes: int = Field(IntakeRules.SNOOZE_MINUTES, ge=1)
    max_snoozes: int = Field(IntakeRules.MAX_SNOOZES, ge=0)
    missed_after_minutes: int = Field(IntakeRules.MISSED_AFTER_MINUTES, ge=1)
    low_stock_days: int = Field(IntakeRules.LOW_STOCK_DAYS, ge=0)


class ExpirySettings(SettingsSection):
    notice_days: tuple[Annotated[int, Field(ge=1)], ...] = ExpiryRules.NOTICE_DAYS


class MonitoringSettings(SettingsSection):
    offline_after_minutes: int = Field(MonitoringRules.OFFLINE_AFTER_MINUTES, ge=1)
    low_battery_percent: int = Field(
        MonitoringRules.LOW_BATTERY_PERCENT, ge=Validation.PERCENT_MIN, le=Validation.PERCENT_MAX
    )
    light_limit_lux: int = Field(MonitoringRules.LIGHT_LIMIT_LUX, ge=0, le=Validation.LIGHT_MAX_LUX)


class BackupSettings(SettingsSection):
    keep_files: int = Field(BackupRules.KEEP_FILES, ge=1)


class RetentionSettings(SettingsSection):
    photo_days: int = Field(RetentionRules.PHOTO_DAYS, ge=1)


class SystemConfig(SettingsSection):
    plans: PlanSettings = PlanSettings()
    intakes: IntakeSettings = IntakeSettings()
    expiry: ExpirySettings = ExpirySettings()
    monitoring: MonitoringSettings = MonitoringSettings()
    backups: BackupSettings = BackupSettings()
    retention: RetentionSettings = RetentionSettings()
