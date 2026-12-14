"""Build and smoke-test the self-contained Windows distribution on GitHub Actions."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
REPO = "damianink-png/test"
TAG = "pdfmathtranslate-pl11-offline-gemma3-win64"
BASE_TAG = "pdfmathtranslate-next-pl-windows-2.10.2-pl.11"
BASE_ZIP = "PDFMathTranslate-next-PL-2.10.2-pl.11-Windows-x64.zip"
OLLAMA = "https://github.com/ollama/ollama/releases/download/v0.40.22/ollama-windows-amd64.zip"
MODELS = {
    "4b": "68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7",
    "12b": "b92b218582c521ba287f38f1d6057dcd3c6cbff036f13cac97b5d861f5e58ec3",
}
REGISTRY = "https://registry.ollama.ai/v2/library/gemma3"
GH = ["gh", "release"]
FOLDER = "PDFMathTranslate-PL-Ollama"
PART_LIMIT = 1900 * 1024 * 1024


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*command, **kwargs):
    return subprocess.run(command, check=True, **kwargs)


def download(url, path, sha=None):
    run("curl.exe", "-fsSL", "--retry", "5", "--output", str(path), url)
    if sha and digest(path) != sha:
        raise ValueError(f"Incorrect SHA-256 for {path.name}")


def unpack(file, target, sha):
    if digest(file) != sha:
        raise ValueError(f"Incorrect SHA-256 for {file.name}")
    with ZipFile(file) as archive:
        archive.extractall(target)
    file.unlink()


def replace(file, before, after):
    data = file.read_text(encoding="utf-8")
    if data.count(before) != 1:
        raise ValueError(f"Unexpected base version in {file}")
    file.write_text(data.replace(before, after), encoding="utf-8")


def assemble(work):
    base = work / BASE_ZIP
    download(f"https://github.com/{REPO}/releases/download/{BASE_TAG}/{BASE_ZIP}", base)
    unpack(base, work, "cde3c293c516ede0b4001ce9a580844d9cd931942b3fccbc258231c2103c25d3")
    root = work / FOLDER
    (work / base.stem).rename(root)
    portable = work / "ollama.zip"
    download(OLLAMA, portable)
    unpack(portable, root / "Ollama", "8c07d3b7cdc20d8d5a5e129b44f2001e1bd55a06623c448ddcfa91673103f0a8")
    download("https://raw.githubusercontent.com/ollama/ollama/v0.40.22/LICENSE", root / "Ollama/LICENSE-Ollama.txt")
    blobs = root / "Modele/blobs"
    blobs.mkdir(parents=True)
    manifests = root / "Modele/manifests/registry.ollama.ai/library/gemma3"
    manifests.mkdir(parents=True)
    for tag, sha in MODELS.items():
        path = manifests / tag
        download(f"{REGISTRY}/manifests/{tag}", path, sha)
        manifest = json.loads(path.read_bytes())
        for layer in [manifest["config"], *manifest["layers"]]:
            key = layer["digest"]
            dest = blobs / key.replace(":", "-")
            if not dest.exists():
                download(f"{REGISTRY}/blobs/{key}", dest, key.removeprefix("sha256:"))
            if layer["mediaType"].endswith(".license"):
                shutil.copyfile(dest, root / f"Gemma-3-{tag}-Terms.txt")
    (root / "Notice.txt").write_text(
        "Gemma is provided under and subject to the Gemma Terms of Use found at ai.google.dev/gemma/terms.\n"
        "Gemma Prohibited Use Policy: https://ai.google.dev/gemma/prohibited_use_policy\n",
        encoding="utf-8",
    )
    site = root / "runtime/Lib/site-packages"
    shutil.copy(HERE / "offline_browser.py", site / "pdf2zh_next")
    replace(root / "Uruchom PDFMathTranslate.pyw", '"pdf2zh_next.browser"', '"pdf2zh_next.offline_browser"')
    replace(site / "babeldoc/const.py", 'Path.home() / ".cache" / "babeldoc"',
            'Path(__file__).resolve().parents[4] / "BabelDOC"')
    replace(site / "pdf2zh_next/const.py", 'Path("~/.config/pdf2zh").expanduser()',
            'Path(__file__).resolve().parents[4] / ".pdf2zh-runtime" / "settings"')
    settings = root / ".pdf2zh-runtime/settings"
    settings.mkdir(parents=True, exist_ok=True)
    (settings / "config.v3.toml").write_text(
        'ollama = true\nsiliconflowfree = false\n[ollama_detail]\nollama_model = "gemma3:4b"\n',
        encoding="utf-8",
    )
    run(str(root / "runtime/python.exe"), "-I", "-X", "utf8", "-c",
        "from babeldoc.assets.assets import warmup, generate_all_assets_file_list, get_cache_file_path, verify_file; "
        "warmup(); files=generate_all_assets_file_list(); "
        "assert all(verify_file(get_cache_file_path(i['name'],k), i['sha3_256']) "
        "for k, group in files.items() for i in group)")
    shutil.copyfile(HERE / "Czytaj.txt", root / "Czytaj.txt")
    return root


def smoke_test(root):
    # Test a copy of the user's starting configuration, then restore the clean archive.
    config = root / ".pdf2zh-runtime/settings/config.v3.toml"
    initial = config.read_bytes()
    marker = root / ".pdf2zh-runtime/browser-url.txt"
    run(str(root / "PDFMathTranslate.exe"), cwd=root, timeout=30)
    for _ in range(120):
        if marker.is_file():
            break
        time.sleep(1)
    if not marker.is_file():
        print((root / "pdf2zh-start.log").read_text(errors="replace"))
        raise RuntimeError("The offline GUI did not start")
    with urlopen(marker.read_text().strip() + "config", timeout=20) as response:
        components = json.load(response)["components"]
    hosts = [str(c["props"].get("value", "")) for c in components
             if str(c["props"].get("value", "")).startswith("http://127.0.0.1:")]
    for host in hosts:
        try:
            with urlopen(host + "/api/tags", timeout=3) as response:
                names = {m["name"] for m in json.load(response)["models"]}
            if set(f"gemma3:{size}" for size in MODELS) <= names:
                break
        except (OSError, ValueError, KeyError):
            pass
    else:
        raise RuntimeError("The GUI did not expose a working local model library")
    for size in MODELS:
        payload = {"model": f"gemma3:{size}", "stream": False, "keep_alive": 0,
                   "prompt": "Translate into Polish. Output the translation only: steel",
                   "options": {"temperature": 0, "num_ctx": 1024, "num_predict": 24}}
        request = Request(host + "/api/generate", json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request, timeout=420) as response:
            result = json.load(response)
        print(size, result.get("response"), flush=True)
        if not result.get("done") or "stal" not in result["response"].lower():
            raise ValueError(f"Translation smoke test failed for gemma3:{size}")
    run("powershell", "-NoProfile", "-Command",
        "Get-Process pythonw,ollama -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '"
        + str(root).replace("'", "''") + "\\*' } | Stop-Process -Force; exit 0")
    time.sleep(2)
    shutil.rmtree(root / ".pdf2zh-runtime")
    config.parent.mkdir(parents=True)
    config.write_bytes(initial)
    (root / "pdf2zh-start.log").unlink(missing_ok=True)
    for path in root.rglob("__pycache__"):
        shutil.rmtree(path)


class ReleaseWriter(io.RawIOBase):
    """Stream one ZIP64 archive into independently verified release assets."""
    def __init__(self, work):
        self.work = work
        self.whole = hashlib.sha256()
        self.parts = []
        self.file = None

    def write(self, data):
        data = memoryview(data)
        size = len(data)
        self.whole.update(data)
        while data:
            if self.file is None:
                self.name = f"Gemma-offline.zip.part{len(self.parts)+1:02d}"
                self.file = (self.work / self.name).open("wb")
            n = self.file.write(data[:PART_LIMIT - self.file.tell()])
            data = data[n:]
            if self.file.tell() == PART_LIMIT:
                self.finish_part()
        return size

    def finish_part(self):
        if self.file is None:
            return
        self.file.close()
        self.file = None
        path = self.work / self.name
        self.parts.append((path.name, path.stat().st_size, digest(path)))
        run(*GH, "upload", TAG, str(path), "--clobber", "-R", REPO)
        path.unlink()


def publish(root, work):
    writer = ReleaseWriter(work)
    with ZipFile(writer, "w", ZIP_DEFLATED, compresslevel=1, allowZip64=True) as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                mode = ZIP_STORED if "blobs" in path.parts else ZIP_DEFLATED
                archive.write(path, path.relative_to(work), compress_type=mode)
    writer.finish_part()
    template = (HERE / "pobierz.cmd.in").read_text()
    rows = [f"    @{{Name='{name}';Size=[long]{size};Hash='{sha}'}}" for name, size, sha in writer.parts]
    url = f"https://github.com/{REPO}/releases/download/{TAG}"
    cmd = work / "Pobierz-pelny-ZIP.cmd"
    cmd.write_bytes(template.replace("@@PARTS@@", "\n".join(rows)).replace("@@URL@@", url)
                    .replace("@@HASH@@", writer.whole.hexdigest()).replace("\n", "\r\n").encode("ascii"))
    checksum = work / "SHA256.txt"
    checksum.write_text(writer.whole.hexdigest() + "  PDFMathTranslate-PL-Ollama-Gemma3-4B-12B-Windows-x64.zip\n"
                        + "".join(f"{sha}  {name}\n" for name, _, sha in writer.parts), encoding="ascii")
    run(*GH, "upload", TAG, str(cmd), str(checksum), "--clobber", "-R", REPO)
    run(*GH, "edit", TAG, "--draft=false", "--latest=false", "--target", os.environ["GITHUB_SHA"],
        "--notes-file", str(HERE / "release.md"), "-R", REPO)


if __name__ == "__main__":
    drives = [Path(p) for p in ("C:/", "D:/") if Path(p).exists()]
    largest = max(drives, key=lambda drive: shutil.disk_usage(drive).free)
    import tempfile
    with tempfile.TemporaryDirectory(prefix="pdf-offline-", dir=largest) as folder:
        work = Path(folder)
        print("Available GB:", round(shutil.disk_usage(work).free / 1e9, 1), flush=True)
        package = assemble(work)
        smoke_test(package)
        publish(package, work)
