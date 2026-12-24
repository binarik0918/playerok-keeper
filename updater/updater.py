import io
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass

import requests

from core.paths import BACKUP_DIR, BASE_DIR
from core.version import GITHUB_REPO, VERSION

log = logging.getLogger(__name__)

PROTECTED = {"configs", "storage", "logs", "backups", "plugins", ".git"}
MAX_SIZE = 50 * 1024 * 1024


@dataclass
class Release:
    version: str
    zip_url: str


def parse_version(text: str) -> tuple:
    match = re.fullmatch(r"[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?", text.strip())
    return tuple(int(x or 0) for x in match.groups()) if match else ()


def is_newer(new: str, current: str) -> bool:
    return bool(parse_version(new)) and parse_version(new) > parse_version(current)


def get_latest_release():
    if GITHUB_REPO.startswith("USERNAME/"):
        return None
    r = requests.get(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                     headers={"Accept": "application/vnd.github+json"}, timeout=20)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    data = r.json()
    return Release(data["tag_name"], data["zipball_url"])


def download(url: str) -> bytes:
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        buf = io.BytesIO()
        for chunk in r.iter_content(65536):
            buf.write(chunk)
            if buf.tell() > MAX_SIZE:
                raise RuntimeError("архив обновления слишком большой")
    return buf.getvalue()


def extract(archive: bytes, dest: str):
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for info in z.infolist():
            parts = info.filename.split("/")[1:]
            if info.is_dir() or not parts or parts[0] in PROTECTED:
                continue
            if any(p in ("", ".", "..") or "\\" in p or ":" in p for p in parts):
                raise RuntimeError("подозрительный путь в архиве")
            path = os.path.join(dest, *parts)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with z.open(info) as src, open(path, "wb") as out:
                shutil.copyfileobj(src, out)


def validate(folder: str, tag: str):
    for required in ("main.py", "core/version.py", "requirements.txt"):
        if not os.path.isfile(os.path.join(folder, required)):
            raise RuntimeError(f"в релизе нет файла {required}")
    for root, _, files in os.walk(folder):
        for name in files:
            if name.endswith(".py"):
                with open(os.path.join(root, name), "rb") as f:
                    compile(f.read(), name, "exec")
    with open(os.path.join(folder, "core", "version.py"), encoding="utf-8") as f:
        match = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', f.read(), re.M)
    if not match or parse_version(match.group(1)) != parse_version(tag):
        raise RuntimeError(f"VERSION в core/version.py не совпадает с тегом {tag}")


def pip_install(requirements: str):
    result = subprocess.run([sys.executable, "-m", "pip", "install", "-r", requirements],
                            capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        log.error(result.stderr)
        raise RuntimeError("не установились зависимости (подробности в logs/bot.log)")


def apply(source: str, target: str, backup: str):
    replaced, created = [], []
    try:
        for root, _, files in os.walk(source):
            for name in files:
                src = os.path.join(root, name)
                rel = os.path.relpath(src, source)
                dst = os.path.join(target, rel)
                if os.path.exists(dst):
                    copy = os.path.join(backup, rel)
                    os.makedirs(os.path.dirname(copy), exist_ok=True)
                    shutil.copy2(dst, copy)
                    replaced.append(rel)
                else:
                    created.append(dst)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst)
    except OSError:
        for rel in replaced:
            shutil.copyfile(os.path.join(backup, rel), os.path.join(target, rel))
        for path in created:
            if os.path.exists(path):
                os.remove(path)
        raise


def install(release: Release):
    with tempfile.TemporaryDirectory() as tmp:
        extract(download(release.zip_url), tmp)
        validate(tmp, release.version)
        pip_install(os.path.join(tmp, "requirements.txt"))
        apply(tmp, BASE_DIR, os.path.join(BACKUP_DIR, VERSION))
