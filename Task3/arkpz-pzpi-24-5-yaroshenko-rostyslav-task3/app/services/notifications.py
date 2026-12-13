from sqlalchemy.orm import Session

from app.core.constants import FieldLength, Formats
from app.core.enums import NotificationKind
from app.core.i18n import translate
from app.models import Notification, User
from app.repositories.users import NotificationRepository


class NotificationPublisher:
    def __init__(self, session: Session) -> None:
        self._notifications = NotificationRepository(session)

    def publish(
        self, user: User, kind: NotificationKind, dedupe_key: str | None = None, **params: object
    ) -> bool:
        return self._notifications.add_once(
            Notification(
                user_id=user.id,
                kind=kind.value,
                title=_fit_title(translate(f"{kind.value}_title", params, user.locale)),
                body=translate(f"{kind.value}_body", params, user.locale),
                dedupe_key=None if dedupe_key is None else f"{kind.value}:{dedupe_key}",
            )
        )


def _fit_title(title: str) -> str:
    if len(title) <= FieldLength.TITLE:
        return title
    return title[: FieldLength.TITLE - len(Formats.ELLIPSIS)] + Formats.ELLIPSIS
