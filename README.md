<div align="center">

# 🛡 Playerok Keeper

**Telegram-бот и панель управления для продавцов [Playerok](https://playerok.com)**

![Python](https://img.shields.io/badge/python-3.9+-blue) ![Platform](https://img.shields.io/badge/Windows%20%7C%20Linux%20%7C%20Termux-supported-green)

</div>

## 📋 Содержание

- [Возможности](#-возможности)
- [Что нужно для запуска](#-что-нужно-для-запуска)
- [Установка](#-установка)
- [Команды](#-команды)
- [Плагины](#-плагины)
- [Перенос](#-перенос)
- [Обновления](#-обновления)
- [Решение проблем](#-решение-проблем)

## 🤖 Возможности

**Playerok**
- 💰 Баланс: всего, доступно, к выводу, заморожено, ожидается (то, что отдаёт сайт).
- 📈 История изменений баланса.
- 📦 Последние сделки и статистика за 1, 7 и 30 дней.

**Уведомления в Telegram**
- Новые сделки и смена их статуса.
- Изменение баланса с разницей в рублях.
- Обновления бота и ошибки плагинов.
- Несколько владельцев, каждое уведомление можно выключить.

**Дополнительно**
- 🧩 Плагины на Python.
- 🔐 Вход по паролю, токен и cookie хранятся зашифрованными.
- 🔄 Обновление из Telegram.
- 🌐 Прокси для Telegram.

## 🔑 Что нужно для запуска

Понадобятся токен бота от [@BotFather](https://t.me/BotFather), а также cookie и User-Agent из браузера, где вы вошли на [playerok.com](https://playerok.com).

Cookie: откройте сайт на компьютере, нажмите F12, вкладка Application → Cookies → `https://playerok.com`, скопируйте значение `token`. User-Agent: в той же панели откройте Console и введите `navigator.userAgent`. Кавычки по краям не копируйте.

Если сайт отвечает ошибкой 403, скопируйте всю строку Cookie из вкладки Network, вместе с `__ddg`. Эти cookie привязаны к IP и браузеру, поэтому бот должен работать с того же IP.

Cookie `token` даёт доступ к вашему аккаунту. Никому его не присылайте. У Playerok нет открытого API для таких ботов, поэтому вход может перестать работать после изменений на сайте, а перед использованием проверьте правила площадки.

## 🚀 Установка

### Windows

1. Поставьте [Python 3.9+](https://www.python.org/downloads/) с галочкой **Add python.exe to PATH**.
2. Скачайте архив из Releases и распакуйте.
3. Запустите `install.bat`, затем `start.bat`.

### Linux / VPS

```bash
sudo apt update && sudo apt install -y git python3 python3-venv
git clone https://github.com/binarik0918/playerok-keeper
cd playerok-keeper
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

Чтобы бот работал после выхода из SSH, сначала пройдите настройку командой выше, затем создайте `/etc/systemd/system/playerok-keeper.service` (замените `USER` на своего пользователя):

```ini
[Unit]
Description=Playerok Keeper
After=network-online.target

[Service]
User=USER
WorkingDirectory=/home/USER/playerok-keeper
ExecStart=/home/USER/playerok-keeper/.venv/bin/python main.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now playerok-keeper
journalctl -u playerok-keeper -f
```

### Termux

Termux берите из [F-Droid](https://f-droid.org/packages/com.termux/) и отключите для него экономию батареи.

```bash
pkg update -y && pkg install -y git python
git clone https://github.com/binarik0918/playerok-keeper
cd playerok-keeper
pip install -r requirements.txt
python main.py
```

### Первый запуск

Бот спросит прокси (можно пропустить), токен, пароль, cookie и User-Agent (Enter — стандартный). После этого он сам завершится: запустите его ещё раз, откройте в Telegram, нажмите `/start` и отправьте пароль.

## ⌨️ Команды

| Команда | Что делает |
| --- | --- |
| `/start`, `/menu` | меню |
| `/balance` | баланс |
| `/orders` | последние 10 сделок |
| `/stats` | статистика сделок, замеченных ботом |
| `/history` | история баланса |
| `/status` | аптайм, плагины, ошибки связи |
| `/logs` | последние строки лога |
| `/check_update`, `/update` | проверить и скачать обновление |
| `/restart` | перезапуск |

## 🧩 Плагины

Плагин — это один файл `.py` в UTF-8, до 1 МБ. Внутри обычный Python: любые `import`, классы, потоки, файлы, интернет.

### Установка

1. Пришлите файл боту в чат или положите его в папку `plugins/` (если её ещё нет, создайте).
2. Перезапустите бота: `/restart`. Без перезапуска плагин не загрузится.

Имя файла — латиница, цифры и `_`. В меню «🧩 Плагины» у каждого плагина есть кнопка: 🟢 работает, 🔴 не работает. По кнопке видно описание, ошибку и можно удалить плагин.

### Метаданные

Словарь `META` обязателен. Пишите его обычными значениями, без вычислений: бот читает его, не запуская код.

```python
META = {
    "name": "Приветствие",
    "version": "1.0",
    "author": "ваш ник",
    "description": "Что делает плагин",
    "commands": {"hello": "Поздороваться"},
}
```

`commands` можно не указывать. Команды пишутся маленькой латиницей, без `/`. Нельзя занимать `start`, `menu`, `update`, `check_update`, `restart`, `balance`, `orders`, `stats`, `history`, `status`, `logs`.

### Функции плагина

Все необязательные.

| Функция | Когда вызывается |
| --- | --- |
| `setup(api)` | один раз при запуске |
| `on_command(api, command, args, chat_id)` | пришла команда из `META`; то, что вернёте, бот отправит в чат |
| `on_new_order(api, order)` | появилась новая сделка (проверка раз в минуту) |

`setup` должен быстро заканчиваться. Долгую работу запускайте в отдельном потоке. Команды и сделки плагин обрабатывает по очереди.

### Что умеет `api`

| Метод | Что возвращает |
| --- | --- |
| `api.get_account()` | `{"id", "username", "balance"}` |
| `api.get_balance()` | `{"value", ...}`; могут быть `available`, `frozen`, `pendingIncome` |
| `api.get_orders(limit=10)` | список сделок, не больше 24 |
| `api.get_order(order_id)` | одна сделка |
| `api.graphql(query, variables=None, operation_name=None)` | поле `data` ответа Playerok |
| `api.send_message(text, chat_id=None)` | пишет владельцу (или всем владельцам) |
| `api.storage.get(key, default=None)` | сохранённое значение |
| `api.storage.set(key, value)` | сохраняет значение (то, что влезает в JSON) |
| `api.log(text)` | строка в консоль и лог; обычный `print` тоже работает |

Сделка выглядит так:

```python
{"id": "...", "status": "PAID", "direction": "...",
 "item": {"id": "...", "name": "...", "price": 100},
 "user": {"id": "...", "username": "..."}}
```

Если запрос не удался, метод бросает `RuntimeError` с текстом ошибки.

### Пример

```python
META = {
    "name": "Баланс",
    "version": "1.0",
    "author": "ваш ник",
    "description": "Показывает баланс",
    "commands": {"money": "Баланс"},
}


def on_command(api, command, args, chat_id):
    return f"На балансе {api.get_balance().get('value')} ₽"
```

Ещё примеры лежат в папке `examples/`.

### Про безопасность

Каждый плагин работает отдельным процессом. Cookie, токен и пароль ему не передаются, а запросы к Playerok бот делает сам. Открытие файлов из `configs/`, `storage/` заблокировано.

Это защита от случайности и простого любопытства, **а не от злоумышленника**. Плагину разрешено всё, поэтому намеренно вредный код может обойти блокировку и прочитать настройки. Кроме того, через `api.graphql` плагин может делать с аккаунтом что угодно, включая действия с деньгами. Ставьте только те плагины, код которых вы прочитали или автору которых доверяете.

## 📦 Перенос

1. Остановите бота на старом месте (два запущенных бота с одним токеном мешают друг другу).
2. Скопируйте папку `configs` целиком: `_main.cfg` и `_main.key`.
3. Скопируйте папку `storage`, чтобы не вводить пароль в Telegram заново, и `plugins`, если есть плагины.

Если у вас версия 1.0.2 или старше, ключ лежит в `~/.lotkeeper`. Сначала обновите бота и один раз запустите его на старом устройстве: ключ сам перенесётся в `configs`.

Ключ `configs/_main.key` лежит рядом с конфигом: кто получит папку `configs`, прочитает ваши данные. Не отправляйте её никому.

## 🔄 Обновления

Обновления берутся из раздела Releases репозитория `binarik0918/playerok-keeper`. Создайте релиз с тегом-номером (например, `v1.2.0`), прикрепите `.zip` или `.rar` с ботом и нажмите Publish. Если прикреплены оба, берётся `.zip`. Без архива скачается код репозитория. Номер в `core/version.py` бот выставит сам по тегу. Черновики и pre-release пропускаются. Не кладите в архив свою папку `configs`.

Версии 1.0.2 и старше не умеют `.rar`: первый релиз после них выложите в `.zip`.

Для распаковки `.rar` нужна программа:

- Windows: [WinRAR](https://www.win-rar.com/) или [7-Zip](https://www.7-zip.org/). Без них бот попробует встроенный `tar.exe`, но он открывает не все `.rar`.
- Termux: `pkg install unrar`
- Linux: `apt install unrar`

## 🛠 Решение проблем

| Проблема | Что сделать |
| --- | --- |
| Ошибка 403 | обновить cookie (всю строку с `__ddg`) и User-Agent, запускать с того же IP |
| «cookie не подошли» | скопировать `token` заново |
| Баланс «неизвестно» | посмотреть `/logs`: возможно, Playerok изменил API |
| Telegram не подключается | указать прокси |

Чтобы настроить бота заново, удалите `configs/_main.cfg`.
