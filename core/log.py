import logging
import os
import sys
import time
from logging.handlers import RotatingFileHandler

from core import console as ui
from core.paths import BASE_DIR, LOG_PATH


class Formatter(logging.Formatter):
    COLORS = {logging.WARNING: ui.yellow, logging.ERROR: ui.red, logging.CRITICAL: ui.red}

    def __init__(self, color: bool):
        super().__init__()
        self.color = color

    def source(self, record) -> str:
        if getattr(record, "source", None):
            return record.source
        if record.pathname.startswith(BASE_DIR + os.sep):
            return os.path.relpath(record.pathname, BASE_DIR).replace(os.sep, "/")
        return record.name

    def format(self, record) -> str:
        stamp = "[" + time.strftime("%d-%m-%Y %H:%M", time.localtime(record.created)) + "]"
        source = self.source(record)
        message = record.getMessage()
        if record.exc_info:
            message += "\n" + self.formatException(record.exc_info)
        if not self.color:
            return f"{stamp} {source} > {message}"
        paint = ui.green if getattr(record, "ok", False) else self.COLORS.get(record.levelno)
        return f"{ui.gray(stamp)} {ui.cyan(source)} {ui.bold('>')} {paint(message) if paint else message}"


def setup_logging():
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(Formatter(ui.COLOR))
    file = RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    file.setFormatter(Formatter(False))
    logging.basicConfig(level=logging.INFO, handlers=[console, file], force=True)
