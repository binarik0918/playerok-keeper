META = {
    "name": "Приветствие",
    "version": "1.0",
    "author": "binarik0918",
    "description": "Здоровается и считает приветствия",
    "commands": {"hello": "Поздороваться"},
}


def on_command(api, command, args, chat_id):
    count = api.storage.get("count", 0) + 1
    api.storage.set("count", count)
    return f"Привет, {args or 'незнакомец'}! Всего приветствий: {count}"
