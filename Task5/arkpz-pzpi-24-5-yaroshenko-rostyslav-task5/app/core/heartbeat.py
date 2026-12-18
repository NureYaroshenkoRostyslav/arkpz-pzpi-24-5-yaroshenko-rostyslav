from datetime import datetime, timedelta
from pathlib import Path

from app.core.constants import Heartbeat


def heartbeat_path(directory: Path, component: str) -> Path:
    return directory / f"{component}{Heartbeat.FILE_SUFFIX}"


def beat(path: Path) -> None:
    path.touch()


def is_alive(path: Path, now: datetime, max_age: timedelta) -> bool:
    try:
        modified = path.stat().st_mtime
    except FileNotFoundError:
        return False
    return now.timestamp() - modified <= max_age.total_seconds()
