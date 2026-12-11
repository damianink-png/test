"""Windows launcher for the extracted PDFMathTranslate ZIP."""

import ctypes
import platform
import subprocess
import sys
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / ".pdf2zh-runtime"
PORTABLE_PYTHON = ROOT / "runtime" / "pythonw.exe"
ADDRESS = RUNTIME / "browser-url.txt"
LOG = ROOT / "pdf2zh-start.log"


def show_error(message):
    ctypes.windll.user32.MessageBoxW(None, str(message), "PDFMathTranslate Next", 0x10)


def open_existing_browser():
    if not ADDRESS.is_file():
        return
    address = ADDRESS.read_text(encoding="utf-8").strip()
    url = urlsplit(address)
    if (
        url.scheme == "http"
        and url.netloc == f"127.0.0.1:{url.port}"
        and url.path == "/"
    ):
        webbrowser.open(address)


def run_hidden(pythonw, arguments, log):
    subprocess.run(
        [str(pythonw), "-I", "-X", "utf8", *arguments],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=True,
    )


def install_package(wheel, log):
    import venv

    pythonw = RUNTIME / "Scripts" / "pythonw.exe"
    marker = RUNTIME / "installed-wheel.txt"
    if not pythonw.is_file():
        venv.EnvBuilder(with_pip=False).create(RUNTIME)
    if not marker.is_file() or marker.read_text(encoding="utf-8") != wheel.name:
        run_hidden(pythonw, ["-m", "ensurepip", "--upgrade"], log)
        run_hidden(
            pythonw,
            ["-m", "pip", "install", "--no-input", "--only-binary=:all:", str(wheel)],
            log,
        )
        marker.write_text(wheel.name, encoding="utf-8")
    return pythonw


def start():
    if sys.platform != "win32":
        raise SystemExit("Ten plik uruchamia aplikację w Windows. Zobacz README-PL.md.")

    import msvcrt

    if (
        not (3, 10) <= sys.version_info[:2] < (3, 14)
        or platform.machine().lower()
        not in {
            "amd64",
            "x86_64",
        }
        or sys.maxsize <= 2**32
    ):
        show_error(
            "Zainstaluj 64-bitowego Pythona 3.10–3.13 dla Windows x64 (np. 3.12)."
        )
        return

    wheel = None
    if not PORTABLE_PYTHON.is_file():
        try:
            (wheel,) = ROOT.glob("pdf2zh_next-*-py3-none-any.whl")
        except ValueError:
            show_error(
                "Rozpakuj cały ZIP. Plik WHL i ten plik startowy powinny być w tym samym katalogu."
            )
            return

    try:
        RUNTIME.mkdir(exist_ok=True)
        with (RUNTIME / "start.lock").open("a+b") as lock:
            lock.seek(0)
            try:
                # Windows allows locking a byte beyond the end of the file.
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                open_existing_browser()
                return

            ADDRESS.unlink(missing_ok=True)
            with LOG.open("w", encoding="utf-8") as log:
                pythonw = PORTABLE_PYTHON if wheel is None else install_package(wheel, log)
                run_hidden(pythonw, ["-m", "pdf2zh_next.browser", str(ADDRESS)], log)
    except (OSError, subprocess.SubprocessError) as error:
        show_error(f"Uruchomienie nie powiodło się.\n\n{error}\n\nSzczegóły: {LOG}")


if __name__ == "__main__":
    start()
