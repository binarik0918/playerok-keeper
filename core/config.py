import configparser
import os

from core import crypto
from core.paths import CONFIG_PATH

REQUIRED = {
    "Telegram": ("token", "password_hash"),
    "Playerok": ("cookies", "user_agent"),
}


def load():
    cfg = configparser.ConfigParser(interpolation=None)
    try:
        if not cfg.read(CONFIG_PATH, encoding="utf-8"):
            return None
        data = {s: dict(cfg.items(s)) for s in cfg.sections()}
        plain = False
        for values in data.values():
            for key, value in values.items():
                if value.startswith(crypto.PREFIX):
                    values[key] = crypto.decrypt(value)
                elif value:
                    plain = True
    except (configparser.Error, ValueError):
        return None
    for section, keys in REQUIRED.items():
        if any(not data.get(section, {}).get(key) for key in keys):
            return None
    if plain:
        save(data)
    return data


def save(data: dict):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_dict({section: {k: crypto.encrypt(v) if v else "" for k, v in values.items()}
                   for section, values in data.items()})
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    fd = os.open(CONFIG_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        cfg.write(f)
