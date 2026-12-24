import requests


class TelegramError(Exception):
    pass


class TelegramAPI:
    def __init__(self, token: str, proxy: str = ""):
        self._url = f"https://api.telegram.org/bot{token}/"
        self._file_url = f"https://api.telegram.org/file/bot{token}/"
        self.session = requests.Session()
        if proxy:
            self.session.proxies = {"http": proxy, "https": proxy}

    def call(self, method: str, http_timeout: int = 20, **params):
        try:
            data = self.session.post(self._url + method, json=params, timeout=http_timeout).json()
        except (requests.RequestException, ValueError) as e:
            raise TelegramError(f"нет связи с Telegram ({type(e).__name__})") from None
        if not data.get("ok"):
            raise TelegramError(data.get("description", "ошибка Telegram"))
        return data["result"]

    def send(self, chat_id: int, text: str, keyboard=None):
        extra = {"reply_markup": {"inline_keyboard": keyboard}} if keyboard else {}
        return self.call("sendMessage", chat_id=chat_id, text=text, parse_mode="HTML", **extra)

    def edit(self, chat_id: int, message_id: int, text: str, keyboard=None):
        markup = {"inline_keyboard": keyboard or []}
        try:
            self.call("editMessageText", chat_id=chat_id, message_id=message_id, text=text,
                      parse_mode="HTML", reply_markup=markup)
        except TelegramError as e:
            if "not modified" not in str(e):
                raise

    def download(self, file_id: str) -> bytes:
        path = self.call("getFile", file_id=file_id)["file_path"]
        try:
            r = self.session.get(self._file_url + path, timeout=30)
            r.raise_for_status()
        except requests.RequestException as e:
            raise TelegramError(f"не удалось скачать файл ({type(e).__name__})") from None
        return r.content
