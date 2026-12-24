import json
import os
import queue
import signal
import sys
import threading
import traceback

PLUGIN_PATH, BASE_DIR, KEY_DIR = sys.argv[1:4]
PRIVATE = [os.path.normcase(os.path.realpath(p)) for p in
           (os.path.join(BASE_DIR, "configs"), os.path.join(BASE_DIR, "storage"), KEY_DIR)]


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


def main():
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
    sys.path[0] = os.path.dirname(PLUGIN_PATH)
    scope = {"__name__": "plugin", "__file__": PLUGIN_PATH}
    try:
        with open(PLUGIN_PATH, encoding="utf-8-sig") as f:
            exec(compile(f.read(), PLUGIN_PATH, "exec"), scope)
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
    main()
