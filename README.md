# Playerok Keeper

Telegram-бот для продавцов Playerok.

## Содержимое

```
playerok-keeper/
├── main.py          запуск и перезапуск
├── core/            настройка, конфиг, шифрование
├── playerok/        связь с Playerok
├── tg/              сам Telegram-бот
├── plugin_system/   запуск плагинов
├── plugins/         ваши плагины
├── examples/        пример плагина
├── updater/         обновления
├── scripts/         установка и запуск
├── configs/         ваш конфиг
└── PLUGINS.md       как писать плагины
```

## Что умеет

- Настраивается в консоли при первом запуске.
- Пускает в меню только по паролю.
- При запуске присылает версию, ник и баланс.
- Уведомляет о сделках, балансе, обновлениях и ошибках плагинов.
- Запускает ваши плагины. Подробности в [PLUGINS.md](PLUGINS.md).
- Хранит токен, cookie, прокси и хеш пароля в зашифрованном виде.

Ключ шифрования лежит не в папке бота, а в `~/.lotkeeper`. Если кто-то получит только папку или конфиг, прочитать их он не сможет. Но тот, у кого есть доступ ко всему вашему телефону или компьютеру, всё равно доберётся до данных, так что берегите устройство.

## Установка

Понадобятся токен бота от [@BotFather](https://t.me/BotFather), а также cookie и User-Agent из браузера, где вы вошли на [playerok.com](https://playerok.com).

Cookie: откройте сайт на компьютере, нажмите F12, вкладка Application → Cookies → `https://playerok.com`, скопируйте значение `token`. User-Agent: в той же панели откройте Console и введите `navigator.userAgent`. Кавычки по краям не копируйте.

Если сайт отвечает ошибкой 403, скопируйте всю строку Cookie из вкладки Network, вместе с `__ddg`. Эти cookie привязаны к IP и браузеру, поэтому бот должен работать с того же IP.

Cookie `token` даёт доступ к вашему аккаунту. Никому его не присылайте. У Playerok нет открытого API для таких ботов, поэтому вход может перестать работать после изменений на сайте, а перед использованием проверьте правила площадки.

### Termux

Termux берите из [F-Droid](https://f-droid.org/packages/com.termux/).

```bash
pkg update -y && pkg install -y git
git clone https://github.com/binarik0918/playerok-keeper
cd playerok-keeper
bash scripts/install-termux.sh
bash scripts/start-termux.sh
```

Отключите для Termux экономию батареи, иначе Android может закрыть бота.

### Windows

1. Поставьте [Python 3.9 или новее](https://www.python.org/downloads/) с галочкой **Add python.exe to PATH**.
2. Скачайте архив из раздела Releases и распакуйте.
3. Запустите `scripts\install-windows.bat`, потом `scripts\start-windows.bat`.

### Первый запуск

Бот спросит прокси (можно пропустить), токен, пароль, cookie и User-Agent (Enter — стандартный). После этого он сам завершится: запустите его ещё раз, откройте в Telegram, нажмите `/start` и отправьте пароль.

Команды: `/menu`, `/status`, `/update`, `/restart`, `/logout`, `/help`.

Чтобы настроить всё заново, удалите `configs/_main.cfg`.

Обновления берутся из релизов репозитория `binarik0918/playerok-keeper`. Тег релиза должен совпадать с `VERSION` в `core/version.py`.
