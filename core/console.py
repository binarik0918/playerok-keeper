import os
import shutil
import sys

if os.name == "nt":
    os.system("")

COLOR = sys.stdout.isatty() and "NOCOLOR" not in os.environ


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if COLOR else text


def cyan(t): return _c("96", t)
def green(t): return _c("92", t)
def yellow(t): return _c("93", t)
def red(t): return _c("91", t)
def gray(t): return _c("90", t)
def bold(t): return _c("1", t)


def width() -> int:
    return max(30, min(shutil.get_terminal_size((60, 20)).columns, 56))


def line():
    print(gray("─" * width()))


def banner(version: str):
    inner = width() - 2
    print()
    print(cyan("╭" + "─" * inner + "╮"))
    for text in ("", "P L A Y E R O K", "K E E P E R", "", f"бот для продавцов · v{version}", ""):
        print(cyan("│") + bold(text.center(inner)[:inner]) + cyan("│"))
    print(cyan("╰" + "─" * inner + "╯"))


def step(number: int, total: int, title: str, hint: str = ""):
    print()
    line()
    print(cyan(f"[{number}/{total}] ") + bold(title))
    if hint:
        print(gray(hint))


def ok(text): print(green("✔ ") + text)
def warn(text): print(yellow("! ") + text)
def fail(text): print(red("✖ ") + text)


def ask(prompt: str = "") -> str:
    return input(cyan("➜ ") + prompt).strip()


def confirm(question: str) -> bool:
    return ask(question + " [y/N]: ").lower() in ("y", "yes", "д", "да")
