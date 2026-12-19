"""Konfigurasi logging ringkas ke stdout (dibaca `docker logs`)."""

from __future__ import annotations

import logging
import sys


def setup_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # httpx mencatat setiap request di INFO (termasuk URL) — cukup WARNING.
    logging.getLogger("httpx").setLevel(logging.WARNING)
