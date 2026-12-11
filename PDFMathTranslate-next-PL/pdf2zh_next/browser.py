"""Start the packaged GUI on loopback and open the default web browser."""

import os
import sys
import webbrowser
from pathlib import Path


def main(address_file: Path) -> None:
    os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
    sys.argv[:] = [
        sys.argv[0],
        "--gui",
        "--ui-lang",
        "pl",
        "--lang-in",
        "en",
        "--lang-out",
        "pl",
    ]

    from pdf2zh_next.gui import demo
    from pdf2zh_next.gui import parse_user_passwd
    from pdf2zh_next.gui import pdf_preview_allowed_paths
    from pdf2zh_next.gui import settings

    gui_settings = settings.gui_settings
    auth, welcome = parse_user_passwd(gui_settings.auth_file, gui_settings.welcome_page)
    _, address, _ = demo.launch(
        server_name="127.0.0.1",
        prevent_thread_lock=True,
        inbrowser=False,
        share=False,
        auth=auth or None,
        auth_message=welcome,
        allowed_paths=[str(path) for path in pdf_preview_allowed_paths],
    )
    try:
        address_file.write_text(address, encoding="utf-8")
        if not webbrowser.open(address):
            raise RuntimeError(
                f"Nie udało się otworzyć domyślnej przeglądarki ({address})."
            )
        demo.block_thread()
    finally:
        address_file.unlink(missing_ok=True)
        demo.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
