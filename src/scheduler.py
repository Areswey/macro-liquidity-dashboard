from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Callable


def start_beijing_daily_scheduler(update_fn: Callable[[], None], hhmm: str) -> threading.Thread:
    hh, mm = [int(x) for x in hhmm.split(":")]
    tz_bj = timezone(timedelta(hours=8))
    stop = threading.Event()

    def loop() -> None:
        while not stop.is_set():
            now_utc = datetime.now(timezone.utc)
            now_bj = now_utc.astimezone(tz_bj)
            next_bj = now_bj.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if now_bj >= next_bj:
                next_bj = next_bj + timedelta(days=1)
            wait_s = (next_bj.astimezone(timezone.utc) - now_utc).total_seconds()
            if wait_s > 0:
                stop.wait(timeout=wait_s)
            if stop.is_set():
                break
            try:
                update_fn()
            except Exception:
                pass
            time.sleep(1)

    t = threading.Thread(target=loop, name="daily-updater", daemon=True)
    t.start()
    return t
