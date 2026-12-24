# Playerok Keeper

Telegram-бот для продавцов Playerok.

## Содержимое

```
playerok-keeper/
├── install.bat      установка зависимостей (Windows)
├── start.bat        запуск (Windows)
├── main.py          запуск и перезапуск
├── core/            настройка, конфиг, шифрование, плагины, обновления
├── playerok/        связь с Playerok
├── tg/              сам Telegram-бот
├── plugins/         ваши плагины (появится с первым плагином)
├── examples/        пример плагина
├── configs/         ваш конфиг и ключ к нему
└── PLUGINS.md       как писать плагины
```

## Что умеет

- Настраивается в консоли при первом запуске.
- После запуска показывает в консоли приветствие, баланс, версию и состояние бота.
- Пускает в меню только по паролю.
- При запуске присылает в Telegram версию, ник и баланс.
- Уведомляет о сделках, балансе, обновлениях и ошибках плагинов.
- Запускает ваши плагины. Подробности в [PLUGINS.md](PLUGINS.md).
- Обновляется из архивов `.zip` и `.rar`.
- Хранит токен, cookie, прокси и хеш пароля в зашифрованном виде.

Ключ шифрования лежит рядом с конфигом (`configs/_main.key`), чтобы бота можно было переносить. Это значит, что тот, кто получит всю папку `configs`, сможет прочитать ваши данные. Никому её не отправляйте и не выкладывайте в открытый доступ.

## Установка

### Android

Termux берите из [F-Droid](https://f-droid.org/packages/com.termux/).

```bash
pkg update -y && pkg install -y git
git clone https://github.com/binarik0918/playerok-keeper
cd playerok-keeper
pkg install -y python
pip install -r requirements.txt
python main.py
```

Отключите для Termux экономию батареи, иначе Android может закрыть бота.

### Windows

1. Поставьте [Python 3.9 или новее](https://www.python.org/downloads/) с галочкой **Add python.exe to PATH**.
2. Скачайте архив из раздела Releases и распакуйте.
3. Запустите `install.bat`, потом `start.bat`.

### Первый запуск

Бот спросит прокси (можно пропустить), токен, пароль, cookie и User-Agent (Enter — стандартный). После этого он сам завершится: запустите его ещё раз, откройте в Telegram, нажмите `/start` и отправьте пароль.

Команды: `/start`, `/menu`, `/check_update`, `/update`, `/restart`.

Чтобы настроить всё заново, удалите `configs/_main.cfg`.

## Обновления

Обновления берутся из раздела Releases репозитория `binarik0918/playerok-keeper`. Создайте релиз с тегом-номером (например, `v1.2.0`), прикрепите `.zip` или `.rar` с ботом и нажмите Publish. Если прикреплены оба, берётся `.zip`. Без архива скачается код репозитория. Номер в `core/version.py` бот выставит сам по тегу. Черновики и pre-release пропускаются. Не кладите в архив свою папку `configs`.

Версии 1.0.2 и старше не умеют `.rar`: первый релиз после них выложите в `.zip`.

Для распаковки `.rar` нужна программа:

- Windows: [WinRAR](https://www.win-rar.com/) или [7-Zip](https://www.7-zip.org/). Без них бот попробует встроенный `tar.exe`, но он открывает не все `.rar`.
- Termux: `pkg install unrar`
- Linux: `apt install unrar`
