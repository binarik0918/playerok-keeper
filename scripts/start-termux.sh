cd "$(dirname "$0")/.."
command -v termux-wake-lock >/dev/null && termux-wake-lock
exec python main.py
