import logging

from core import config, console as ui, updater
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
        updater.remove_obsolete()
        try:
            cfg = config.load()
        except config.ConfigError as e:
            ui.fail(str(e))
            print("Переносите бота? Скопируйте всю папку configs (там _main.cfg и _main.key).\n"
                  "Для версии 1.0.2 и старше: сначала запустите новую версию на старом устройстве,\n"
                  "чтобы ключ появился в configs. Настроить заново: удалите configs/_main.cfg.")
            return 1
        if cfg is None:
            ui.banner(VERSION)
            run_wizard()
            return 0
        setup_logging()
        log.info("Конфиг загружен", extra={"ok": True})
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
