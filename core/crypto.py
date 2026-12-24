import base64
import hashlib
import hmac
import os

from core.paths import KEY_PATH

PREFIX = "enc:"


def _load_key() -> bytes:
    try:
        with open(KEY_PATH, "rb") as f:
            key = f.read()
        if len(key) == 32:
            return key
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(KEY_PATH), mode=0o700, exist_ok=True)
    key = os.urandom(32)
    fd = os.open(KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key)
    return key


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
    key = _load_key()
    nonce = os.urandom(16)
    body = _xor(text.encode(), _sub(key, b"enc"), nonce)
    tag = hmac.new(_sub(key, b"mac"), nonce + body, hashlib.sha256).digest()
    return PREFIX + base64.urlsafe_b64encode(nonce + tag + body).decode()


def decrypt(value: str) -> str:
    key = _load_key()
    raw = base64.urlsafe_b64decode(value[len(PREFIX):].encode())
    nonce, tag, body = raw[:16], raw[16:48], raw[48:]
    expected = hmac.new(_sub(key, b"mac"), nonce + body, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("bad key or damaged data")
    return _xor(body, _sub(key, b"enc"), nonce).decode()
