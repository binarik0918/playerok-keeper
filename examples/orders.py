META = {
    "name": "Мои сделки",
    "version": "1.0",
    "author": "binarik0918",
    "description": "Показывает последние сделки и баланс",
    "commands": {"orders": "Последние сделки", "money": "Баланс"},
}


def on_command(api, command, args, chat_id):
    if command == "money":
        return f"Всего на балансе: {api.get_balance().get('value')} ₽"
    orders = api.get_orders(5)
    if not orders:
        return "Сделок пока нет."
    return "\n".join(f"{(o.get('item') or {}).get('name')} — {o.get('status')}" for o in orders)


def on_new_order(api, order):
    api.log(f"Плагин увидел сделку {order['id']}")
