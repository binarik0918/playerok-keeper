"""Плагины: управление из бота и запуск каждого плагина отдельным процессом.

Этот же файл запускается как дочерний процесс: python core/plugins.py <плагин> <папки...>
Поэтому здесь импортируется только стандартная библиотека.
"""
import ast
import json
import logging
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import traceback

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGINS_DIR = os.path.join(BASE_DIR, "plugins")
LEGACY_KEY_DIR = os.path.join(os.path.expanduser("~"), ".lotkeeper")

# ---------- сторона бота ----------

log = logging.getLogger(__name__)

HOST = os.path.abspath(__file__)
NAME_RE = re.compile(r"[a-z0-9_]{1,32}")
COMMAND_RE = re.compile(r"[a-z0-9_]{1,32}")
MAX_CODE = 1024 * 1024
RESERVED = {"start", "menu", "update", "check_update", "restart"}
REQUIRED_META = ("name", "version", "author", "description")


class PluginError(Exception):
    pass


def read_meta(code: str) -> dict:
    try:
        tree = ast.parse(code)
        compile(tree, "plugin", "exec")
    except (SyntaxError, ValueError) as e:
        raise PluginError(f"ошибка в коде: {e}") from None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "META" for t in node.targets):
            try:
                meta = ast.literal_eval(node.value)
                break
            except ValueError:
                raise PluginError("META должен быть обычным словарём без вычислений") from None
    else:
        raise PluginError("нет словаря META")
    if not isinstance(meta, dict) or any(not str(meta.get(k, "")).strip() for k in REQUIRED_META):
        raise PluginError("в META нужны поля: " + ", ".join(REQUIRED_META))
    commands = meta.get("commands", {})
    if not isinstance(commands, dict) or any(
            not COMMAND_RE.fullmatch(str(c)) or c in RESERVED for c in commands):
        raise PluginError("commands: латиница, цифры и _, не из встроенных команд")
    result = {k: str(meta[k]).strip()[:200] for k in REQUIRED_META}
    result["name"] = result["name"][:40]
    result["commands"] = {str(c): str(d)[:100] for c, d in commands.items()}
    return result


class Plugin:
    def __init__(self, key: str, path: str):
        self.key = key
        self.path = path
        self.meta = {"name": key, "version": "?", "author": "?", "description": "", "commands": {}}
        self.process = None
        self.ready = threading.Event()
        self.settled = threading.Event()
        self.lock = threading.Lock()
        self.error = ""
        self.pending = {}
        self.counter = 0

    @property
    def working(self) -> bool:
        return bool(self.ready.is_set() and self.process and self.process.poll() is None)

    def post(self, message: dict):
        try:
            line = (json.dumps(message, ensure_ascii=False) + "\n").encode()
            with self.lock:
                self.process.stdin.write(line)
                self.process.stdin.flush()
        except (OSError, ValueError, AttributeError):
            pass


class Plugins:
    def __init__(self, state, api, on_error, folder: str = PLUGINS_DIR):
        self.state = state
        self.api = api
        self.on_error = on_error
        self.folder = folder
        self.loaded = {}
        self.commands = {}
        self.stopping = False

    def files(self) -> list:
        if not os.path.isdir(self.folder):
            return []
        return sorted(f[:-3] for f in os.listdir(self.folder)
                      if f.endswith(".py") and NAME_RE.fullmatch(f[:-3]))

    def path(self, key: str) -> str:
        return os.path.join(self.folder, key + ".py")

    def meta(self, key: str) -> dict:
        try:
            with open(self.path(key), encoding="utf-8-sig") as f:
                return read_meta(f.read(MAX_CODE))
        except (OSError, UnicodeDecodeError, PluginError):
            return {"name": key, "version": "?", "author": "?", "description": "", "commands": {}}

    def load_all(self):
        for key in self.files():
            self._load(key)
        for plugin in self.loaded.values():
            if not plugin.settled.wait(15):
                log.warning("Плагин %s всё ещё загружается", plugin.meta["name"])

    def _load(self, key: str):
        plugin = self.loaded[key] = Plugin(key, self.path(key))
        try:
            with open(plugin.path, encoding="utf-8-sig") as f:
                plugin.meta = read_meta(f.read(MAX_CODE))
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            plugin.process = subprocess.Popen(
                [sys.executable, HOST, plugin.path, BASE_DIR, LEGACY_KEY_DIR],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                cwd=self.folder, env=env)
        except (OSError, UnicodeDecodeError, PluginError) as e:
            plugin.error = str(e)
            plugin.settled.set()
            log.error("Плагин %s не загружен: %s", key, e)
            return
        for command in plugin.meta["commands"]:
            if command in self.commands:
                log.warning("Команда /%s уже занята, плагин %s её не получит", command, key)
            else:
                self.commands[command] = plugin
        threading.Thread(target=self._output, args=(plugin,), daemon=True).start()
        threading.Thread(target=self._listen, args=(plugin,), daemon=True).start()

    def _output(self, plugin: Plugin):
        for raw in plugin.process.stderr:
            log.info("%s", raw.decode("utf-8", "replace").rstrip(),
                     extra={"source": f"plugins/{plugin.key}.py"})

    def _listen(self, plugin: Plugin):
        for raw in plugin.process.stdout:
            try:
                self._dispatch(plugin, json.loads(raw))
            except Exception:
                log.exception("Ошибка обмена с плагином %s", plugin.key)
        plugin.ready.clear()
        plugin.settled.set()
        if not self.stopping and self.loaded.get(plugin.key) is plugin:
            plugin.error = plugin.error or "процесс плагина завершился"
            self._report(plugin, plugin.error)

    def _report(self, plugin: Plugin, error: str):
        log.error("Плагин %s: %s", plugin.meta["name"], error)
        self.on_error(f"Плагин «{plugin.meta['name']}»: {error}")

    def _dispatch(self, plugin: Plugin, message: dict):
        kind = message.get("type")
        if kind == "ready":
            plugin.ready.set()
            plugin.settled.set()
            log.info("Плагин %s.py запущен!", plugin.key, extra={"ok": True})
        elif kind == "fail":
            plugin.error = message.get("error", "неизвестная ошибка")
        elif kind == "call":
            threading.Thread(target=self._call, args=(plugin, message), daemon=True).start()
        elif kind == "done":
            callback = plugin.pending.pop(message.get("id"), None)
            if message.get("error"):
                self._report(plugin, message["error"])
            if callback:
                callback(f"❌ {message['error']}" if message.get("error") else message.get("reply"))

    def _call(self, plugin: Plugin, message: dict):
        answer = {"type": "result", "id": message["id"]}
        try:
            value = self.api(plugin.key, message["method"], message.get("params") or {})
            json.dumps(value)
            answer.update(ok=True, value=value)
        except Exception as e:
            answer.update(ok=False, error=str(e))
        plugin.post(answer)

    def run_command(self, command: str, args: str, chat_id: int, callback) -> bool:
        plugin = self.commands.get(command)
        if not plugin:
            return False
        if not plugin.working:
            callback("🔴 Плагин сейчас не работает.")
            return True
        plugin.counter += 1
        plugin.pending[plugin.counter] = callback
        plugin.post({"type": "command", "id": plugin.counter, "command": command,
                     "args": args, "chat_id": chat_id})
        return True

    def emit_order(self, order: dict):
        for plugin in list(self.loaded.values()):
            if plugin.working:
                plugin.post({"type": "order", "order": order})

    def install(self, filename: str, raw: bytes) -> dict:
        key = re.sub(r"[^a-z0-9_]+", "_", filename[:-3].lower()).strip("_")[:32]
        if not key:
            raise PluginError("назовите файл латиницей, например my_plugin.py")
        if len(raw) > MAX_CODE:
            raise PluginError("файл больше 1 МБ")
        try:
            code = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise PluginError("файл должен быть в UTF-8") from None
        meta = read_meta(code)
        os.makedirs(self.folder, exist_ok=True)
        with open(self.path(key), "w", encoding="utf-8") as f:
            f.write(code)
        return meta

    def delete(self, key: str):
        if key not in self.files():
            return
        os.remove(self.path(key))
        plugin = self.loaded.pop(key, None)
        if plugin:
            self.commands = {c: p for c, p in self.commands.items() if p is not plugin}
            self._kill(plugin)
        data = self.state.get("plugin_data", {})
        data.pop(key, None)
        self.state.set("plugin_data", data)

    def _kill(self, plugin: Plugin):
        plugin.ready.clear()
        if plugin.process and plugin.process.poll() is None:
            plugin.process.kill()
            plugin.process.wait(timeout=5)

    def stop(self):
        self.stopping = True
        for plugin in self.loaded.values():
            self._kill(plugin)


# ---------- сторона плагина (дочерний процесс) ----------

PRIVATE = []


def guard(event, args):
    if event not in ("open", "os.rename", "os.link", "os.symlink"):
        return
    for value in args[:2]:
        if isinstance(value, (str, bytes, os.PathLike)):
            path = os.path.normcase(os.path.realpath(os.fsdecode(value)))
            if any(path == p or path.startswith(p + os.sep) for p in PRIVATE):
                raise PermissionError("плагинам нельзя читать настройки бота")


class Storage:
    def __init__(self, api):
        self.api = api

    def get(self, key, default=None):
        return self.api._call("storage_get", key=key, default=default)

    def set(self, key, value):
        self.api._call("storage_set", key=key, value=value)


class API:
    def __init__(self, out):
        self.out = out
        self.lock = threading.Lock()
        self.waiting = {}
        self.counter = 0
        self.storage = Storage(self)

    def _post(self, message):
        with self.lock:
            self.out.write((json.dumps(message, ensure_ascii=False) + "\n").encode())
            self.out.flush()

    def _call(self, method, **params):
        with self.lock:
            self.counter += 1
            call_id = self.counter
        box = self.waiting[call_id] = queue.Queue()
        self._post({"type": "call", "id": call_id, "method": method, "params": params})
        try:
            answer = box.get(timeout=60)
        except queue.Empty:
            raise RuntimeError("бот не ответил") from None
        finally:
            self.waiting.pop(call_id, None)
        if not answer["ok"]:
            raise RuntimeError(answer["error"])
        return answer["value"]

    def get_account(self):
        return self._call("get_account")

    def get_balance(self):
        return self._call("get_account")["balance"]

    def get_orders(self, limit=10):
        return self._call("get_orders", limit=limit)

    def get_order(self, order_id):
        return self._call("get_order", order_id=order_id)

    def graphql(self, query, variables=None, operation_name=None):
        return self._call("graphql", query=query, variables=variables, operation_name=operation_name)

    def send_message(self, text, chat_id=None):
        return self._call("send_message", text=str(text), chat_id=chat_id)

    def log(self, text):
        print(text, flush=True)


def read(source, api, inbox):
    for raw in source:
        message = json.loads(raw)
        if message["type"] == "result":
            box = api.waiting.get(message["id"])
            if box:
                box.put(message)
        else:
            inbox.put(message)
    os._exit(0)


def describe(error):
    return f"{type(error).__name__}: {error}"[:300]


def host_main():
    plugin_path, base_dir, key_dir = sys.argv[1:4]
    PRIVATE.extend(os.path.normcase(os.path.realpath(p)) for p in
                   (os.path.join(base_dir, "configs"), os.path.join(base_dir, "storage"), key_dir))
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    source = os.fdopen(os.dup(0), "rb")
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    sys.stdin = open(os.devnull, encoding="utf-8")
    api = API(out)
    inbox = queue.Queue()
    threading.Thread(target=read, args=(source, api, inbox), daemon=True).start()
    sys.addaudithook(guard)
    sys.path[0] = os.path.dirname(plugin_path)
    scope = {"__name__": "plugin", "__file__": plugin_path}
    try:
        with open(plugin_path, encoding="utf-8-sig") as f:
            exec(compile(f.read(), plugin_path, "exec"), scope)
        if "setup" in scope:
            scope["setup"](api)
    except BaseException as e:
        traceback.print_exc()
        api._post({"type": "fail", "error": describe(e)})
        os._exit(1)
    api._post({"type": "ready"})
    while True:
        message = inbox.get()
        answer = {"type": "done", "id": message.get("id")}
        try:
            if message["type"] == "command" and "on_command" in scope:
                reply = scope["on_command"](api, message["command"], message["args"], message["chat_id"])
                answer["reply"] = None if reply is None else str(reply)
            elif message["type"] == "order" and "on_new_order" in scope:
                scope["on_new_order"](api, message["order"])
        except BaseException as e:
            traceback.print_exc()
            answer["error"] = describe(e)
        api._post(answer)


if __name__ == "__main__":
    host_main()
