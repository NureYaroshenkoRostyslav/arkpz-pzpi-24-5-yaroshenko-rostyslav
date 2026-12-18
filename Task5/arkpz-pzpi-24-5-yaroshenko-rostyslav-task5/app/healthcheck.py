import argparse
import sys
from datetime import timedelta

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.constants import Heartbeat
from app.core.heartbeat import heartbeat_path, is_alive


def main() -> None:
    parser = argparse.ArgumentParser(description="Check the heartbeat of a background component")
    parser.add_argument("component", choices=[Heartbeat.WORKER, Heartbeat.GATEWAY])
    arguments = parser.parse_args()
    settings = get_settings()
    max_age = Heartbeat.MAX_AGE
    if arguments.component == Heartbeat.WORKER:
        max_age = max(max_age, timedelta(seconds=settings.worker_poll_seconds * Heartbeat.MISSED_CYCLES))
    path = heartbeat_path(settings.heartbeat_dir, arguments.component)
    if not is_alive(path, utc_now(), max_age):
        print(f"{arguments.component} heartbeat is missing or stale")
        sys.exit(1)


if __name__ == "__main__":
    main()
