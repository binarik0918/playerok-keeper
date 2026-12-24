import os
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESTART_CODE = 42


def supervise() -> int:
    env = dict(os.environ, KEEPER_CHILD="1")
    while True:
        try:
            code = subprocess.call([sys.executable, os.path.abspath(__file__)], env=env, cwd=BASE_DIR)
        except KeyboardInterrupt:
            return 0
        if code != RESTART_CODE:
            return code


if __name__ == "__main__":
    if sys.version_info < (3, 9):
        sys.exit("Нужен Python 3.9 или новее.")
    os.chdir(BASE_DIR)
    if os.environ.get("KEEPER_CHILD") != "1":
        sys.exit(supervise())
    from core.app import run
    sys.exit(run())
