import logging

from core import config, console as ui
from core.log import setup_logging
from core.setup_wizard import run_wizard
from core.state import State
from core.version import VERSION
from playerok.api import PlayerokAPI
from tg.api import TelegramAPI
from tg.bot import Bot

log = logging.getLogger(__name__)


def run() -> int:
    bot = None
    try:
        ui.banner(VERSION)
        cfg = config.load()
        if cfg is None:
            run_wizard()
            return 0
        setup_logging()
        log.info("Конфиг загружен")
        tg = TelegramAPI(cfg["Telegram"]["token"], cfg["Telegram"].get("proxy", ""))
        playerok = PlayerokAPI(cfg["Playerok"]["cookies"], cfg["Playerok"]["user_agent"])
        bot = Bot(tg, playerok, State(), cfg["Telegram"]["password_hash"])
        return bot.run()
    except (KeyboardInterrupt, EOFError):
        print()
        ui.warn("Остановлено.")
        return 0
    finally:
        if bot:
            bot.plugins.stop()
