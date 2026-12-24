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


def panel(title: str, sections: list):
    """Рамка с заголовком. sections: список блоков, блок - список строк (подпись, значение)."""
    inner = width() - 2

    def fit(text: str, size: int) -> str:
        return text if len(text) <= size else text[:size - 1] + "…"

    def row(text: str) -> str:
        return cyan("│") + text + cyan("│")

    out = ["", cyan("╭" + "─" * inner + "╮"), row(" " * inner),
           row(bold(fit(title, inner - 2).center(inner))), row(" " * inner)]
    for section in sections:
        out.append(cyan("├" + "─" * inner + "┤"))
        for label, value, *paint in section:
            left = f"  {label:<14}"
            text = fit(str(value), inner - len(left) - 1)
            pad = " " * (inner - len(left) - len(text))
            out.append(row(gray(left) + (paint[0](text) if paint else text) + pad))
    out.append(cyan("╰" + "─" * inner + "╯"))
    print("\n".join(out), flush=True)
