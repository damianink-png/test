"""Start the package's private Ollama server while the GUI is running."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from pdf2zh_next.browser import main


def start(address_file):
    root = address_file.resolve().parent.parent
    binary = root / "Ollama" / "ollama.exe"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    address = f"127.0.0.1:{port}"
    env = dict(os.environ, OLLAMA_HOST=address, OLLAMA_MODELS=str(root / "Modele"),
               OLLAMA_NO_CLOUD="1", OLLAMA_MAX_LOADED_MODELS="1")
    os.environ["PDF2ZH_OLLAMA_HOST"] = f"http://{address}"
    client = build_opener(ProxyHandler({}))
    with (address_file.parent / "ollama.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen([str(binary), "serve"], cwd=binary.parent, env=env,
                                   creationflags=subprocess.CREATE_NO_WINDOW,
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError("Ollama zakończyła pracę. Sprawdź .pdf2zh-runtime/ollama.log.")
                try:
                    with client.open(f"http://{address}/api/tags", timeout=1) as response:
                        models = {entry["name"] for entry in json.load(response)["models"]}
                    if not {"gemma3:4b", "gemma3:12b"} <= models:
                        raise RuntimeError("Brakuje modeli Gemma. Rozpakuj cały ZIP.")
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                raise RuntimeError("Lokalny serwer Ollama nie odpowiedział na czas.")
            main(address_file)
        finally:
            process.terminate()
            process.wait()


if __name__ == "__main__":
    start(Path(sys.argv[1]))
