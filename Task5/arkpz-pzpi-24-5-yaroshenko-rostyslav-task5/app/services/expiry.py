from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.constants import JobSchedule
from app.core.enums import CabinetItemStatus, NotificationKind
from app.core.localization import format_date
from app.models import CabinetItem
from app.repositories.cabinet import CabinetItemRepository
from app.schemas.settings import ExpirySettings
from app.services.intake_planning import IntakePlanner
from app.services.notifications import NotificationPublisher


class ExpiryService:
    def __init__(
        self,
        session: Session,
        rules: ExpirySettings,
        publisher: NotificationPublisher,
        planner: IntakePlanner,
    ) -> None:
        self._items = CabinetItemRepository(session)
        self._planner = planner
        self._notice_days = sorted(rules.notice_days)
        self._publisher = publisher

    def check(self, now: datetime) -> int:
        latest_date = now.date() + timedelta(days=max(self._notice_days, default=0) + 1)
        processed, last_id = 0, None
        while batch := self._items.lock_expiring(latest_date, JobSchedule.BATCH_SIZE, last_id):
            processed += sum(self._check_item(item, now) for item in batch)
            last_id = batch[-1].id
        return processed

    def _check_item(self, item: CabinetItem, now: datetime) -> bool:
        today = now.astimezone(ZoneInfo(item.owner.timezone)).date()
        days_left = (item.expiry_date - today).days
        if days_left < 0:
            self._expire(item, now)
            return self._notify(item, NotificationKind.EXPIRED, f"{item.id}:{item.expiry_date}")
        threshold = next((days for days in self._notice_days if days_left <= days), None)
        if threshold is None:
            return False
        return self._notify(
            item,
            NotificationKind.EXPIRY_SOON,
            f"{item.id}:{item.expiry_date}:{threshold}",
            days=days_left,
        )

    def _expire(self, item: CabinetItem, now: datetime) -> None:
        item.status = CabinetItemStatus.EXPIRED
        self._items.flush()
        self._planner.stop_item(item, now)

    def _notify(self, item: CabinetItem, kind: NotificationKind, dedupe_key: str, **extra: object) -> bool:
        return self._publisher.publish(
            item.owner,
            kind,
            dedupe_key,
            drug=item.drug.trade_name,
            date=format_date(item.expiry_date),
            **extra,
        )
