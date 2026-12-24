import copy
import hashlib
import html
import logging
import threading
import time

from core import console as ui, updater
from core.plugins import MAX_CODE, PluginError, Plugins
from core.security import check_password
from core.version import VERSION
from playerok.api import PlayerokError
from tg.api import TelegramError

log = logging.getLogger(__name__)

UPDATE_INTERVAL = 5 * 60
WATCH_INTERVAL = 60
MAX_ATTEMPTS = 5
BLOCK_SECONDS = 60 * 60
RESTART_CODE = 42

MENU_TEXT = "Выберите категорию настроек:"
MENU = [
    [{"text": "🔔 Уведомления", "callback_data": "notify"}],
    [{"text": "🧩 Плагины", "callback_data": "plugins"}],
]
BACK = [{"text": "⬅️ Назад", "callback_data": "menu"}]

NOTIFICATIONS = {
    "orders": "Новые сделки",
    "balance": "Изменение баланса",
    "updates": "Обновления бота",
    "errors": "Ошибки плагинов",
}

COMMANDS = [
    ("start", "Запустить бота"),
    ("menu", "Меню"),
    ("check_update", "Проверить обновление"),
    ("update", "Скачать обновление"),
    ("restart", "Перезапустить"),
]


def money(balance: dict) -> str:
    labels = (("value", "всего"), ("available", "доступно"),
              ("frozen", "заморожено"), ("pendingIncome", "ожидается"))
    parts = [f"{label} {balance[key]} ₽" for key, label in labels if balance.get(key) is not None]
    return ", ".join(parts) or "неизвестно"


def order_text(order: dict) -> str:
    item = order.get("item") or {}
    user = order.get("user") or {}
    return ("🛒 <b>Новая сделка</b>\n\n"
            f"Товар: {html.escape(str(item.get('name') or '—'))}\n"
            f"Цена: {item.get('price', '—')} ₽\n"
            f"Пользователь: {html.escape(str(user.get('username') or '—'))}\n"
            f"Статус: {html.escape(str(order.get('status') or '—'))}")


class Bot:
    def __init__(self, tg, playerok, state, password_hash: str):
        self.tg = tg
        self.playerok = playerok
        self.state = state
        self.password_hash = password_hash
        self.fingerprint = hashlib.sha256(password_hash.encode()).hexdigest()
        self.plugins = Plugins(state, self.plugin_api, lambda text: self.notify("errors", "⚠️ " + html.escape(text)))
        self.attempts = {}
        self.exit_code = None
        self.data_lock = threading.Lock()
        self.last_watch_error = ""
        self.last_update_error = ""

    @property
    def owners(self) -> list:
        if self.state.get("password_mark") != self.fingerprint:
            return []
        return self.state.get("owners", [])

    def enabled(self, name: str) -> bool:
        return self.state.get("notifications", {}).get(name, True)

    def notify_owners(self, text: str) -> bool:
        delivered = False
        for chat_id in self.owners:
            try:
                self.tg.send(chat_id, text)
                delivered = True
            except TelegramError as e:
                log.warning("Не удалось написать владельцу: %s", e)
        return delivered

    def notify(self, kind: str, text: str) -> bool:
        return self.enabled(kind) and self.notify_owners(text)

    def plugin_api(self, plugin: str, method: str, params: dict):
        if method in ("storage_get", "storage_set"):
            with self.data_lock:
                data = copy.deepcopy(self.state.get("plugin_data", {}))
                store = data.setdefault(plugin, {})
                if method == "storage_get":
                    return store.get(str(params["key"]), params.get("default"))
                store[str(params["key"])] = params["value"]
                self.state.set("plugin_data", data)
                return None
        if method == "send_message":
            targets = [params["chat_id"]] if params.get("chat_id") else self.owners
            for chat_id in targets:
                if chat_id in self.owners:
                    self.tg.send(chat_id, html.escape(params["text"][:4000]))
            return None
        if method in ("get_account", "get_orders", "get_order", "graphql"):
            return getattr(self.playerok, method)(**params)
        raise ValueError(f"нет метода {method}")

    def check_update(self):
        try:
            release = updater.get_latest_release()
        except Exception as e:
            if str(e) != self.last_update_error:
                log.warning("Не удалось проверить обновление: %s", e)
            self.last_update_error = str(e)
            return
        self.last_update_error = ""
        if not release or not updater.is_newer(release.version, VERSION):
            return
        if self.state.get("notified_version") == release.version:
            return
        text = (f"💡 Доступно новое обновление <b>{html.escape(release.version)}</b>\n\n"
                "Скачать можно по команде /update")
        if self.notify("updates", text):
            log.warning("Доступно обновление %s", release.version)
            self.state.set("notified_version", release.version)

    def show_update(self, chat_id: int):
        try:
            release = updater.get_latest_release()
        except Exception as e:
            log.error("Не удалось проверить обновление: %s", e)
            self.tg.send(chat_id, f"❌ Не удалось проверить обновление: {html.escape(str(e))}")
            return
        if not release:
            text = f"ℹ️ Релизов пока нет. Ваша версия: <b>{VERSION}</b>"
        elif updater.is_newer(release.version, VERSION):
            text = (f"💡 Доступно обновление <b>{html.escape(release.version)}</b>\n"
                    f"Ваша версия: <b>{VERSION}</b>\n\nСкачать: /update")
        else:
            text = (f"✅ У вас последняя версия: <b>{VERSION}</b>\n"
                    f"Последний релиз: <b>{html.escape(release.version)}</b>")
        self.tg.send(chat_id, text)

    def check_balance(self):
        balance = self.playerok.get_account()["balance"]
        old = self.state.get("balance")
        self.state.set("balance", balance)
        if old is not None and old != balance:
            log.info("Баланс изменился: %s", money(balance))
            self.notify("balance", f"💰 <b>Баланс изменился</b>\n\n{money(balance)}")

    def check_orders(self):
        orders = self.playerok.get_orders(20)
        seen = self.state.get("seen_orders")
        if seen is not None:
            for order in reversed(orders):
                if order["id"] not in seen:
                    log.info("Новая сделка: %s", order["id"])
                    self.notify("orders", order_text(order))
                    self.plugins.emit_order(order)
        known = (seen or []) + [o["id"] for o in orders if o["id"] not in (seen or [])]
        self.state.set("seen_orders", known[-500:])

    def watch(self):
        errors = []
        for check in (self.check_balance, self.check_orders):
            try:
                check()
            except Exception as e:
                errors.append(f"{check.__name__}: {e}")
        error = "; ".join(errors)
        if error and error != self.last_watch_error:
            log.error("Не удалось проверить Playerok: %s", error)
        elif not error and self.last_watch_error:
            log.info("Playerok снова отвечает", extra={"ok": True})
        self.last_watch_error = error

    def _every(self, seconds: int, action):
        while True:
            try:
                action()
            except Exception as e:
                log.error("Фоновая задача не удалась: %s", e)
            time.sleep(seconds)

    def handle(self, message: dict):
        chat = message.get("chat", {})
        text = (message.get("text") or "").strip()
        document = message.get("document")
        if chat.get("type") != "private" or not (text or document):
            return
        chat_id = chat["id"]
        if chat_id not in self.owners:
            if text:
                self.authorize(chat_id, text, message["message_id"])
            return
        if document:
            self.add_plugin(chat_id, document)
            return

        first, _, args = text.partition(" ")
        command = first.split("@")[0].lower().lstrip("/") if first.startswith("/") else ""
        if command in ("start", "menu"):
            self.show(chat_id, MENU_TEXT, MENU)
        elif command == "check_update":
            self.show_update(chat_id)
        elif command == "update":
            self.do_update(chat_id)
        elif command == "restart":
            self.tg.send(chat_id, "🔄 Перезапускаюсь...")
            log.info("Перезапуск по команде владельца")
            self.exit_code = RESTART_CODE
        elif not self.plugins.run_command(command, args.strip(), chat_id, lambda reply: self.reply(chat_id, reply)):
            self.tg.send(chat_id, "Не знаю такую команду. /menu")

    def reply(self, chat_id: int, text):
        if not text:
            return
        try:
            self.tg.send(chat_id, html.escape(text[:4000]))
        except TelegramError as e:
            log.warning("%s", e)

    def greeting(self) -> str:
        try:
            name = self.playerok.get_account()["username"]
        except PlayerokError:
            name = "продавец"
        return (f"👋🏻 Привет, {html.escape(name)}\n\n"
                "Ты незарегистрированный пользователь, чтобы зарегистрироваться отправь мне пароль "
                "который ты вводил при первичной настройке")

    def authorize(self, chat_id: int, text: str, message_id: int):
        count, last = self.attempts.get(chat_id, (0, 0))
        if time.time() - last > BLOCK_SECONDS:
            count = 0
        if count >= MAX_ATTEMPTS:
            return
        if text.startswith("/"):
            self.tg.send(chat_id, self.greeting())
            return
        try:
            self.tg.call("deleteMessage", chat_id=chat_id, message_id=message_id)
        except TelegramError:
            pass
        if not check_password(text, self.password_hash):
            self.attempts[chat_id] = (count + 1, time.time())
            log.warning("Неверный пароль от %s", chat_id)
            self.tg.send(chat_id, "❌ Неверный пароль.")
            return
        self.attempts.pop(chat_id, None)
        owners = self.owners + [chat_id]
        self.state.set("password_mark", self.fingerprint)
        self.state.set("owners", owners)
        self.show(chat_id, MENU_TEXT, MENU)

    def handle_button(self, query: dict):
        message = query.get("message") or {}
        chat = message.get("chat", {})
        self.tg.call("answerCallbackQuery", callback_query_id=query["id"])
        if chat.get("type") != "private" or chat.get("id") not in self.owners:
            return
        chat_id, message_id = chat["id"], message["message_id"]
        name, _, value = query.get("data", "").partition(":")
        if name == "menu":
            self.show(chat_id, MENU_TEXT, MENU, message_id)
        elif name == "notify":
            if value in NOTIFICATIONS:
                settings = self.state.get("notifications", {})
                settings[value] = not self.enabled(value)
                self.state.set("notifications", settings)
            self.show_notifications(chat_id, message_id)
        elif name == "plugins":
            self.show_plugins(chat_id, message_id)
        elif name == "plugin":
            self.show_plugin(chat_id, value, message_id)
        elif name == "del":
            self.plugins.delete(value)
            self.show_plugins(chat_id, message_id)

    def show(self, chat_id: int, text: str, keyboard, message_id: int = None):
        if message_id:
            self.tg.edit(chat_id, message_id, text, keyboard)
        else:
            self.tg.send(chat_id, text, keyboard)

    def show_notifications(self, chat_id: int, message_id: int):
        keyboard = [[{"text": f"{'🔔' if self.enabled(k) else '🔕'} {title}", "callback_data": f"notify:{k}"}]
                    for k, title in NOTIFICATIONS.items()]
        text = "<b>Уведомления</b>\n\nНажмите, чтобы включить или выключить."
        self.show(chat_id, text, keyboard + [BACK], message_id)

    def plugin_title(self, key: str) -> str:
        plugin = self.plugins.loaded.get(key)
        meta = plugin.meta if plugin else self.plugins.meta(key)
        return f"{'🟢' if plugin and plugin.working else '🔴'} {meta['name']}"

    def show_plugins(self, chat_id: int, message_id: int = None):
        keys = self.plugins.files()
        keyboard = [[{"text": self.plugin_title(k), "callback_data": f"plugin:{k}"}] for k in keys]
        text = ("<b>Плагины</b>\n\n🟢 — работает, 🔴 — не работает\n\n"
                "Чтобы добавить, пришлите файл .py и перезапустите бота: /restart")
        if not keys:
            text = "<b>Плагины</b>\n\nПока ни одного. Пришлите файл .py и перезапустите бота: /restart"
        self.show(chat_id, text, keyboard + [BACK], message_id)

    def show_plugin(self, chat_id: int, key: str, message_id: int):
        if key not in self.plugins.files():
            self.show_plugins(chat_id, message_id)
            return
        plugin = self.plugins.loaded.get(key)
        meta = plugin.meta if plugin else self.plugins.meta(key)
        lines = [f"<b>{html.escape(self.plugin_title(key))}</b>",
                 f"Версия: {html.escape(meta['version'])}",
                 f"Автор: {html.escape(meta['author'])}", "",
                 html.escape(meta["description"])]
        lines += [f"/{c} — {html.escape(d)}" for c, d in meta["commands"].items()]
        if not plugin:
            lines += ["", "Заработает после перезапуска: /restart"]
        elif plugin.error:
            lines += ["", f"Ошибка: {html.escape(plugin.error)}"]
        keyboard = [[{"text": "❌ Удалить", "callback_data": f"del:{key}"}],
                    [{"text": "⬅️ Назад", "callback_data": "plugins"}]]
        self.show(chat_id, "\n".join(lines), keyboard, message_id)

    def add_plugin(self, chat_id: int, document: dict):
        filename = document.get("file_name", "")
        try:
            if not filename.endswith(".py"):
                raise PluginError("нужен файл .py")
            if document.get("file_size", 0) > MAX_CODE:
                raise PluginError("файл больше 1 МБ")
            meta = self.plugins.install(filename, self.tg.download(document["file_id"]))
        except (PluginError, TelegramError, OSError) as e:
            self.tg.send(chat_id, f"❌ Плагин не добавлен: {html.escape(str(e))}")
            return
        log.info("Добавлен плагин %s, ждёт перезапуска", meta["name"])
        self.tg.send(chat_id, f"✅ Плагин «{html.escape(meta['name'])}» сохранён.\n"
                              "Чтобы он заработал, перезапустите бота: /restart")

    def account(self):
        try:
            return self.playerok.get_account()
        except PlayerokError as e:
            log.error("Playerok: %s", e)
            return None

    def summary(self) -> str:
        account = self.account()
        name = account["username"] if account else "не удалось подключиться"
        balance = money(account["balance"]) if account else "неизвестно"
        return ("✅ <b>Playerok Keeper загружен!</b>\n\n"
                f"ℹ️ <b><i>Версия:</i></b> {VERSION}\n"
                f"💡 <b><i>Аккаунт:</i></b> {html.escape(name)}\n"
                f"💰 <b><i>Баланс:</i></b> {html.escape(balance)}")

    def welcome(self, account, bot_name: str):
        name = account["username"] if account else "продавец"
        balance = account["balance"] if account else {}
        money_rows = [(label, f"{balance[key]} ₽", ui.green)
                      for key, label in (("value", "Баланс"), ("available", "Доступно"),
                                         ("frozen", "Заморожено"), ("pendingIncome", "Ожидается"))
                      if balance.get(key) is not None]
        plugins = self.plugins.loaded.values()
        working = sum(1 for p in plugins if p.working)
        enabled = sum(1 for k in NOTIFICATIONS if self.enabled(k))
        ui.panel(f"Добро пожаловать, {name}!", [
            money_rows or [("Баланс", "неизвестно", ui.yellow)],
            [("Версия", VERSION),
             ("Playerok", "подключён" if account else "нет связи", ui.green if account else ui.red),
             ("Telegram", f"@{bot_name}" if bot_name else "нет связи", ui.cyan if bot_name else ui.red),
             ("Плагины", f"{working} из {len(plugins)} работают" if plugins else "нет"),
             ("Уведомления", f"включено {enabled} из {len(NOTIFICATIONS)}"),
             ("Владельцы", len(self.owners) or "напишите боту /start")],
            [("Меню", "/menu в Telegram"), ("Остановить", "Ctrl+C")],
        ])
        print()

    def do_update(self, chat_id: int):
        try:
            release = updater.get_latest_release()
            if not release or not updater.is_newer(release.version, VERSION):
                self.tg.send(chat_id, f"✅ У вас последняя версия: <b>{VERSION}</b>")
                return
            self.tg.send(chat_id, f"⏳ Скачиваю <b>{html.escape(release.version)}</b>...")
            updater.install(release)
        except Exception as e:
            log.exception("Ошибка обновления")
            self.tg.send(chat_id, f"❌ Не удалось обновить: {html.escape(str(e))}")
            return
        self.tg.send(chat_id, "📦 Обновление установлено, перезапускаюсь...")
        self.exit_code = RESTART_CODE

    def startup(self):
        bot_name = ""
        try:
            bot_name = self.tg.call("getMe").get("username") or ""
            log.info("Telegram подключён: @%s", bot_name, extra={"ok": True})
            self.tg.call("setMyCommands",
                         commands=[{"command": c, "description": d} for c, d in COMMANDS])
        except TelegramError as e:
            log.error("Telegram: %s", e)
        account = self.account()
        if account:
            log.info("Аккаунт Playerok: %s", account["username"], extra={"ok": True})
        log.info("Хендлеры из bot.py запущены!", extra={"ok": True})
        self.plugins.load_all()
        if self.owners:
            self.notify_owners(self.summary())
        log.info("Всё запущено, бот работает", extra={"ok": True})
        self.welcome(account, bot_name)
        threading.Thread(target=self._every, args=(UPDATE_INTERVAL, self.check_update), daemon=True).start()
        threading.Thread(target=self._every, args=(WATCH_INTERVAL, self.watch), daemon=True).start()

    def run(self) -> int:
        self.startup()
        while self.exit_code is None:
            try:
                updates = self.tg.call("getUpdates", http_timeout=40, timeout=30,
                                       offset=self.state.get("offset", 0),
                                       allowed_updates=["message", "callback_query"])
            except TelegramError as e:
                log.error("%s", e)
                time.sleep(5)
                continue
            for update in updates:
                self.state.set("offset", update["update_id"] + 1)
                try:
                    if "callback_query" in update:
                        self.handle_button(update["callback_query"])
                    else:
                        self.handle(update.get("message", {}))
                except Exception:
                    log.exception("Ошибка обработки сообщения")
                if self.exit_code is not None:
                    break
        return self.exit_code
