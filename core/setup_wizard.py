import re

from core import config, console as ui
from core.security import hash_password, password_problem
from playerok.api import PlayerokAPI, PlayerokError, make_cookies
from tg.api import TelegramAPI, TelegramError

TOTAL = 5
DEFAULT_USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
TOKEN_RE = re.compile(r"^\d{6,}:[\w-]{30,}$")


def ask_proxy() -> str:
    ui.step(1, TOTAL, "Прокси для Telegram",
            "Нужен, если Telegram не открывается без VPN.\n"
            "Пример: socks5h://user:pass@1.2.3.4:1080\n"
            "Нет прокси — просто нажмите Enter.")
    while True:
        proxy = ui.ask()
        if not proxy or proxy.startswith(("http://", "https://", "socks5://", "socks5h://")):
            return proxy
        ui.fail("Адрес должен начинаться с http://, https:// или socks5h://")


def ask_token(proxy: str):
    ui.step(2, TOTAL, "Токен Telegram-бота",
            "Создайте бота у @BotFather командой /newbot.")
    while True:
        token = ui.ask()
        if not TOKEN_RE.match(token):
            ui.fail("Это не похоже на токен. Пример: 123456789:AAH...")
            continue
        try:
            me = TelegramAPI(token, proxy).call("getMe")
        except TelegramError as e:
            ui.fail(str(e))
            if ui.confirm("Сохранить без проверки?"):
                return token, proxy
            proxy = ui.ask("Прокси (Enter — без прокси): ")
            continue
        ui.ok(f"Бот найден: @{me['username']}")
        return token, proxy


def ask_password() -> str:
    ui.step(3, TOTAL, "Пароль для входа в бота",
            "Его нужно будет отправить боту в Telegram.\n"
            "От 8 символов, буквы и цифры.")
    while True:
        password = ui.ask("Пароль: ")
        problem = password_problem(password)
        if problem:
            ui.fail(problem)
        elif ui.ask("Повторите: ") != password:
            ui.fail("Пароли не совпадают.")
        else:
            ui.ok("Пароль принят")
            return password


def ask_cookies() -> str:
    ui.step(4, TOTAL, "Cookie от Playerok",
            "Войдите на playerok.com в браузере и скопируйте cookie\n"
            "(всю строку или только значение token).")
    while True:
        cookies = make_cookies(ui.ask("Cookie: "))
        if cookies:
            return cookies
        ui.fail("Не вижу в строке token.")


def ask_user_agent() -> str:
    ui.step(5, TOTAL, "User-Agent",
            "Лучше взять из того же браузера, что и cookie.\n"
            "Нажмите Enter, чтобы оставить стандартный.")
    while True:
        user_agent = ui.ask("User-Agent: ") or DEFAULT_USER_AGENT
        if user_agent.startswith("Mozilla/") and user_agent.isascii():
            return user_agent
        ui.fail("User-Agent обычно начинается с Mozilla/")


def ask_playerok():
    while True:
        cookies = ask_cookies()
        user_agent = ask_user_agent()
        try:
            name = PlayerokAPI(cookies, user_agent).get_account()["username"]
        except PlayerokError as e:
            ui.fail(f"Не удалось подключиться: {e}")
            if ui.confirm("Сохранить без проверки?"):
                return cookies, user_agent
            continue
        ui.ok(f"Playerok подключён: {name}")
        return cookies, user_agent


def run_wizard():
    print()
    print(ui.bold("Первый запуск: настроим бота за 5 шагов."))
    proxy = ask_proxy()
    token, proxy = ask_token(proxy)
    password = ask_password()
    cookies, user_agent = ask_playerok()
    config.save({
        "Telegram": {"token": token, "proxy": proxy, "password_hash": hash_password(password)},
        "Playerok": {"cookies": cookies, "user_agent": user_agent},
    })
    print()
    ui.line()
    ui.ok("Конфиг создан: configs/_main.cfg")
    ui.ok("Конфиг закончен, включите бота заново.")
    ui.line()
