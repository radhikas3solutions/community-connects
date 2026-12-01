"""Background worker: `python -m app.worker`. Runs queued jobs and the daily retention purge."""

import logging
import os
import signal
import socket
import time
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.services import (
    inbox,  # noqa: F401 - registers the inbox.fetch_media handler
    jobs,
    near_me,  # noqa: F401 - registers the geo.backfill_businesses handler
    retention,
)
from app.services.meta import ingest  # noqa: F401 - registers the meta.event handler

log = logging.getLogger("app.worker")

IDLE_SLEEP = 2.0
RETENTION_EVERY = timedelta(hours=24)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    worker = f"{socket.gethostname()}:{os.getpid()}"
    stop = False

    def _stop(*_: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    settings = get_settings()
    session = get_sessionmaker()
    next_retention = datetime.now(UTC)
    log.info("worker.start id=%s", worker)
    while not stop:
        with session() as db:
            if datetime.now(UTC) >= next_retention:
                retention.purge(db, settings)
                next_retention = datetime.now(UTC) + RETENTION_EVERY
            ran = jobs.run_once(db, worker)
        if not ran:
            time.sleep(IDLE_SLEEP)
    log.info("worker.stop id=%s", worker)


if __name__ == "__main__":
    main()
