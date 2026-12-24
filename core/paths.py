import hashlib
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "configs", "_main.cfg")
STATE_PATH = os.path.join(BASE_DIR, "storage", "state.json")
LOG_PATH = os.path.join(BASE_DIR, "logs", "bot.log")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
PLUGINS_DIR = os.path.join(BASE_DIR, "plugins")
KEY_PATH = os.path.join(os.path.expanduser("~"), ".lotkeeper",
                        hashlib.sha256(BASE_DIR.encode()).hexdigest()[:16] + ".key")
