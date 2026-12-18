import logging
import signal
import threading

from app.core.config import get_settings
from app.core.constants import Heartbeat
from app.core.heartbeat import beat, heartbeat_path
from app.db.session import get_session_factory
from app.services.jobs import JobRunner

logger = logging.getLogger(__name__)


def run(stop: threading.Event) -> None:
    settings = get_settings()
    runner = JobRunner(get_session_factory(), settings)
    heartbeat = heartbeat_path(settings.heartbeat_dir, Heartbeat.WORKER)
    while not stop.is_set():
        try:
            for name in runner.run_due():
                logger.info("Job %s executed", name.value)
        except Exception:
            logger.exception("Job cycle failed")
        else:
            beat(heartbeat)
        stop.wait(settings.worker_poll_seconds)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    stop = threading.Event()
    for signal_number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signal_number, lambda *_: stop.set())
    run(stop)


if __name__ == "__main__":
    main()
