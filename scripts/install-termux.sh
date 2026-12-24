set -e
cd "$(dirname "$0")/.."
echo "== Playerok Keeper: установка для Termux =="
pkg update -y
pkg install -y python
pip install -r requirements.txt
echo
echo "Готово! Запуск:  bash scripts/start-termux.sh"
