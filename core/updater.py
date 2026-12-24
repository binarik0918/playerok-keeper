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

import rarfile
import requests

from core.paths import BACKUP_DIR, BASE_DIR
from core.version import GITHUB_REPO, VERSION

log = logging.getLogger(__name__)

PROTECTED = {"configs", "storage", "logs", "backups", "plugins", ".git"}
MAX_SIZE = 50 * 1024 * 1024
ARCHIVE_TYPES = (".zip", ".rar")
# остатки от версии 1.0.2 и старше
OBSOLETE = ("plugin_system/__init__.py", "plugin_system/host.py", "plugin_system/manager.py",
            "updater/__init__.py", "updater/updater.py",
            "scripts/install-windows.bat", "scripts/start-windows.bat",
            "scripts/install-termux.sh", "scripts/start-termux.sh")


@dataclass
class Release:
    version: str
    url: str


def parse_version(text: str) -> tuple:
    match = re.fullmatch(r"[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?", text.strip())
    return tuple(int(x or 0) for x in match.groups()) if match else ()


def is_newer(new: str, current: str) -> bool:
    return bool(parse_version(new)) and parse_version(new) > parse_version(current)


def find_version(*texts) -> str:
    for text in texts:
        text = (text or "").strip()
        match = re.search(r"\d+\.\d+(?:\.\d+)?", text)
        found = parse_version(text) or (parse_version(match.group()) if match else ())
        if found:
            return ".".join(map(str, found))
    return ""


def pick_release(releases: list):
    published = [r for r in releases if not r.get("draft") and not r.get("prerelease")]
    if not published:
        return None
    found = []
    for data in published:
        version = find_version(data.get("tag_name"), data.get("name"))
        if not version:
            continue
        assets = {kind: a["browser_download_url"] for a in data.get("assets", [])
                  for kind in ARCHIVE_TYPES if a["name"].lower().endswith(kind)}
        archives = [assets[kind] for kind in ARCHIVE_TYPES if kind in assets]
        found.append(Release(version, archives[0] if archives else data["zipball_url"]))
    if not found:
        raise RuntimeError(f"в теге релиза «{published[0].get('tag_name')}» нет номера версии, "
                           "назовите тег, например, v1.2.0")
    return max(found, key=lambda release: parse_version(release.version))


def get_latest_release():
    r = requests.get(f"https://api.github.com/repos/{GITHUB_REPO}/releases",
                     params={"per_page": 30},
                     headers={"Accept": "application/vnd.github+json"}, timeout=20)
    if r.status_code == 404:
        raise RuntimeError(f"репозиторий {GITHUB_REPO} не найден или закрыт")
    if r.status_code in (403, 429):
        raise RuntimeError("GitHub временно ограничил запросы, попробуйте через час")
    r.raise_for_status()
    return pick_release(r.json())


def download(url: str) -> bytes:
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        buf = io.BytesIO()
        for chunk in r.iter_content(65536):
            buf.write(chunk)
            if buf.tell() > MAX_SIZE:
                raise RuntimeError("архив обновления слишком большой")
    return buf.getvalue()


def find_root(names: list) -> str:
    roots = [n[:-len("main.py")] for n in names
             if (n == "main.py" or n.endswith("/main.py")) and n[:-len("main.py")] + "core/version.py" in names]
    if not roots:
        raise RuntimeError("в архиве нет main.py и core/version.py")
    return min(roots, key=len)


def rar_commands(path: str, dest: str) -> list:
    """Команды распаковки для всех найденных программ, от самой надёжной."""
    windows = os.name == "nt"
    programs = [os.environ.get(n) for n in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")] if windows else []
    programs = [p for p in programs if p]

    def find(names, installed):
        for candidate in [os.path.join(p, *installed) for p in programs]:
            if os.path.isfile(candidate):
                return candidate
        return next(filter(None, map(shutil.which, names)), None)

    commands = []
    unrar = find(("unrar",), ("WinRAR", "UnRAR.exe"))
    if unrar:
        commands.append([unrar, "x", "-idq", "-y", "-p-", path, dest + os.sep])
    seven = find(("7z", "7zz"), ("7-Zip", "7z.exe"))
    if seven:
        commands.append([seven, "x", "-y", "-p", "-o" + dest, path])
    tar = shutil.which("bsdtar")
    if windows:
        system_tar = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tar.exe")
        tar = system_tar if os.path.isfile(system_tar) else tar
    if tar:
        commands.append([tar, "-x", "-f", path, "-C", dest])
    return commands


def select_files(entries: list) -> list:
    """Из пар (имя в архиве, описание) оставляет то, что можно ставить: (путь по частям, описание)."""
    files = {name.replace("\\", "/"): info for name, info in entries}
    root = find_root(list(files))
    selected = []
    for name, info in files.items():
        if not name.startswith(root):
            continue
        parts = name[len(root):].split("/")
        if parts[0] in PROTECTED or "__pycache__" in parts:
            continue
        if any(p in ("", ".", "..") or ":" in p for p in parts):
            raise RuntimeError("подозрительный путь в архиве")
        selected.append((parts, info))
    if sum(info.file_size for _, info in selected) > MAX_SIZE:
        raise RuntimeError("распакованное обновление слишком большое")
    return selected


def target(dest: str, parts: list) -> str:
    path = os.path.join(dest, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def extract_zip(path: str, dest: str):
    with zipfile.ZipFile(path) as z:
        for parts, info in select_files([(i.filename, i) for i in z.infolist() if not i.is_dir()]):
            with z.open(info) as src, open(target(dest, parts), "wb") as out:
                shutil.copyfileobj(src, out)


def extract_rar(path: str, dest: str, work: str):
    # rarfile только читает список файлов, распаковывает внешняя программа
    with rarfile.RarFile(path) as z:
        if z.needs_password():
            raise RuntimeError("архив обновления защищён паролем")
        entries = [i for i in z.infolist() if not i.is_dir()]
    # проверяем весь архив до распаковки: программа распакует его целиком
    for info in entries:
        parts = info.filename.replace("\\", "/").split("/")
        if not info.is_file() or any(p in ("", ".", "..") or ":" in p for p in parts):
            raise RuntimeError("в архиве есть ссылки или подозрительные пути")
    if sum(i.file_size for i in entries) > MAX_SIZE:
        raise RuntimeError("распакованное обновление слишком большое")
    selected = select_files([(i.filename, i) for i in entries])
    commands = rar_commands(path, os.path.join(work, "raw"))
    if not commands:
        raise RuntimeError("нечем распаковать .rar: установите WinRAR или 7-Zip "
                           "(Termux: pkg install unrar, Linux: apt install unrar)")
    for command in commands:
        raw = os.path.join(work, "raw")
        shutil.rmtree(raw, ignore_errors=True)
        os.makedirs(raw)
        try:
            result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired):
            continue
        sources = [(os.path.join(raw, *info.filename.replace("\\", "/").split("/")), parts, info)
                   for parts, info in selected]
        if result.returncode == 0 and all(
                os.path.isfile(s) and os.path.getsize(s) == info.file_size for s, _, info in sources):
            for source, parts, _ in sources:
                shutil.copyfile(source, target(dest, parts))
            return
        log.warning("%s не смог распаковать архив", os.path.basename(command[0]))
    raise RuntimeError("не получилось распаковать .rar: установите свежий WinRAR или 7-Zip")


def extract(archive: bytes, dest: str):
    with tempfile.TemporaryDirectory() as work:
        path = os.path.join(work, "update.bin")
        with open(path, "wb") as f:
            f.write(archive)
        try:
            if zipfile.is_zipfile(path):
                extract_zip(path, dest)
            elif rarfile.is_rarfile(path):
                extract_rar(path, dest, work)
            else:
                raise RuntimeError("это не .zip и не .rar архив")
        except (rarfile.Error, zipfile.BadZipFile) as e:
            raise RuntimeError(f"архив повреждён или не читается ({type(e).__name__})") from None


def validate(folder: str):
    for required in ("main.py", "core/version.py", "requirements.txt"):
        if not os.path.isfile(os.path.join(folder, required)):
            raise RuntimeError(f"в релизе нет файла {required}")
    for root, _, files in os.walk(folder):
        for name in files:
            if name.endswith(".py"):
                with open(os.path.join(root, name), "rb") as f:
                    compile(f.read(), name, "exec")


def set_version(folder: str, version: str):
    path = os.path.join(folder, "core", "version.py")
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    text, count = re.subn(r'^VERSION\s*=\s*["\'][^"\'\r\n]*["\']', f'VERSION = "{version}"', text, flags=re.M)
    if not count:
        raise RuntimeError("в core/version.py нет строки VERSION")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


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
        extract(download(release.url), tmp)
        validate(tmp)
        set_version(tmp, release.version)
        pip_install(os.path.join(tmp, "requirements.txt"))
        apply(tmp, BASE_DIR, os.path.join(BACKUP_DIR, VERSION))


def remove_obsolete(base: str = BASE_DIR):
    for relative in OBSOLETE:
        path = os.path.join(base, *relative.split("/"))
        if os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass
    for name in ("plugin_system", "updater", "scripts"):
        folder = os.path.join(base, name)
        if not os.path.isdir(folder):
            continue
        shutil.rmtree(os.path.join(folder, "__pycache__"), ignore_errors=True)
        try:
            os.rmdir(folder)  # только если пустая: чужие файлы не трогаем
        except OSError:
            pass
