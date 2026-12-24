import base64
import hashlib
import hmac
import os

from core.paths import KEY_PATH, LEGACY_KEY_DIR

PREFIX = "enc:"


def _read_key(path: str):
    try:
        with open(path, "rb") as f:
            key = f.read()
    except OSError:
        return None
    return key if len(key) == 32 else None


def _save_key(key: bytes):
    os.makedirs(os.path.dirname(KEY_PATH), exist_ok=True)
    fd = os.open(KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key)


def _legacy_keys() -> list:
    """Ключи версий до 1.0.3, они лежали в домашней папке."""
    try:
        names = sorted(os.listdir(LEGACY_KEY_DIR))
    except OSError:
        return []
    keys = (_read_key(os.path.join(LEGACY_KEY_DIR, n)) for n in names if n.endswith(".key"))
    return [key for key in keys if key]


def _sub(key: bytes, label: bytes) -> bytes:
    return hmac.new(key, label, hashlib.sha256).digest()


def _xor(data: bytes, key: bytes, nonce: bytes) -> bytes:
    stream = bytearray()
    counter = 0
    while len(stream) < len(data):
        stream += hmac.new(key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        counter += 1
    return bytes(a ^ b for a, b in zip(data, stream))


def encrypt(text: str) -> str:
    key = _read_key(KEY_PATH)
    if key is None:
        key = os.urandom(32)
        _save_key(key)
    nonce = os.urandom(16)
    body = _xor(text.encode(), _sub(key, b"enc"), nonce)
    tag = hmac.new(_sub(key, b"mac"), nonce + body, hashlib.sha256).digest()
    return PREFIX + base64.urlsafe_b64encode(nonce + tag + body).decode()


def decrypt(value: str) -> str:
    raw = base64.urlsafe_b64decode(value[len(PREFIX):].encode())
    nonce, tag, body = raw[:16], raw[16:48], raw[48:]
    current = _read_key(KEY_PATH)
    for key in ([current] if current else []) + _legacy_keys():
        expected = hmac.new(_sub(key, b"mac"), nonce + body, hashlib.sha256).digest()
        if hmac.compare_digest(tag, expected):
            if key != current:
                _save_key(key)  # переносим старый ключ к конфигу
            return _xor(body, _sub(key, b"enc"), nonce).decode()
    raise ValueError("bad key or damaged data")
