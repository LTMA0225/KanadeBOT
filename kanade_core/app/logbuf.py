from __future__ import annotations

import logging
from collections import deque
from typing import Deque

LOG_BUFFER: Deque[str] = deque(maxlen=600)


class RingBufferHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            LOG_BUFFER.append(self.format(record))
        except Exception:
            pass


def setup_logging(log_path: str) -> None:
    formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] %(name)s: %(message)s", "%H:%M:%S")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    root.addHandler(stream)

    ring = RingBufferHandler()
    ring.setFormatter(formatter)
    root.addHandler(ring)

    try:
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except Exception:
        pass


def tail_logs(limit: int = 200) -> list[str]:
    return list(LOG_BUFFER)[-max(1, limit):]
