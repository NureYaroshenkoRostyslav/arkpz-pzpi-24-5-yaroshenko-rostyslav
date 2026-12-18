from datetime import datetime

from pydantic import BaseModel

from app.schemas.cabinet import CabinetItemRead, LocationRead, RecognitionRead, ScheduleRead
from app.schemas.devices import DeviceRead
from app.schemas.users import HealthProfileRead, NotificationRead, UserRead


class AccountExport(BaseModel):
    exported_at: datetime
    user: UserRead
    profiles: list[HealthProfileRead]
    locations: list[LocationRead]
    cabinet: list[CabinetItemRead]
    schedules: list[ScheduleRead]
    recognitions: list[RecognitionRead]
    devices: list[DeviceRead]
    notifications: list[NotificationRead]
