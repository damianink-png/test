import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from pdf2zh_next import browser


def test_windows_launcher_uses_the_windowed_python_executable(monkeypatch, tmp_path):
    launcher = Path(__file__).resolve().parents[1] / "Uruchom PDFMathTranslate.pyw"
    run_hidden = runpy.run_path(str(launcher))["run_hidden"]
    hidden_flag = 0x08000000
    process = Mock()
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", hidden_flag, raising=False)
    monkeypatch.setattr(subprocess, "run", process)
    pythonw = tmp_path / "Scripts" / "pythonw.exe"

    with (tmp_path / "start.log").open("w") as log:
        run_hidden(pythonw, ["-m", "pdf2zh_next.browser", "address.txt"], log)

    args, kwargs = process.call_args
    assert args[0] == [
        str(pythonw),
        "-I",
        "-X",
        "utf8",
        "-m",
        "pdf2zh_next.browser",
        "address.txt",
    ]
    assert kwargs["creationflags"] == hidden_flag
    assert kwargs["stderr"] == subprocess.STDOUT
    assert "shell" not in kwargs


def test_browser_starts_on_loopback_and_clears_the_address(monkeypatch, tmp_path):
    address = "http://127.0.0.1:7860/"
    address_file = tmp_path / "address.txt"
    demo = Mock()
    demo.launch.return_value = None, address, None
    gui = SimpleNamespace(
        demo=demo,
        parse_user_passwd=lambda *_: (None, None),
        pdf_preview_allowed_paths=[tmp_path],
        settings=SimpleNamespace(
            gui_settings=SimpleNamespace(auth_file=None, welcome_page=None)
        ),
    )
    monkeypatch.setitem(sys.modules, "pdf2zh_next.gui", gui)
    monkeypatch.setattr(sys, "argv", ["pdf2zh_next.browser"])

    def open_browser(url):
        assert url == address
        assert address_file.read_text(encoding="utf-8") == address
        return True

    monkeypatch.setattr(browser.webbrowser, "open", open_browser)
    browser.main(address_file)

    assert demo.launch.call_args.kwargs["server_name"] == "127.0.0.1"
    assert not demo.launch.call_args.kwargs["share"]
    demo.block_thread.assert_called_once_with()
    demo.close.assert_called_once_with()
    assert not address_file.exists()
