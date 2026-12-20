"""The Python packer and the native launcher's manifest/footer contract."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

import pytest

PORTABLE = Path(__file__).resolve().parents[1]
SCRIPT = PORTABLE / 'package.py'
RUNTIME = ('DSCompareDesktop.exe', 'engine/DSCompare/DSCompare.exe', 'WebView2/msedgewebview2.exe')


def make_app(tmp_path):
    app = tmp_path / 'aplikacja'
    members = {part: b'MZ' + part.encode() for part in RUNTIME}
    members['engine/DSCompare/dane/Bryła ąę.html'] = 'Złożenie'.encode() * 50000
    members['empty.cfg'] = b''
    for relative, data in members.items():
        path = app / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return app, members


def run(*arguments, optimized=False):
    return subprocess.run([sys.executable, *(['-O'] if optimized else []), SCRIPT, *arguments],
                          capture_output=True, text=True)


def test_onefile_manifest_content_and_offsets(tmp_path):
    app, members = make_app(tmp_path)
    output = tmp_path / 'package'
    result = run('payload', app, output)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['version'] == (PORTABLE / 'VERSION').read_text().strip()
    assert manifest['files'] == [
        dict(path=f, size=len(members[f]), sha256=hashlib.sha256(members[f]).hexdigest())
        for f in sorted(members, key=Path)
    ]
    payload = output / 'payload.zip'
    with zipfile.ZipFile(payload) as package:
        assert package.testzip() is None
        assert package.namelist() == [entry['path'] for entry in manifest['files']]
        assert {file: package.read(file) for file in package.namelist()} == members
        assert all(m.compress_type == zipfile.ZIP_DEFLATED for m in package.infolist())
    stub = tmp_path / 'stub.exe'
    stub.write_bytes(b'MZ' + b'DSCompare' * 1024)
    onefile = tmp_path / 'wynik' / 'DSCompare.exe'
    result = run('onefile', stub, payload, onefile)
    assert result.returncode == 0, result.stderr
    packed = onefile.read_bytes()
    marker, offset, length = struct.unpack('<16sQQ', packed[-32:])
    assert marker == b'DSCPORTABLE01ZIP'
    assert packed[:offset] == stub.read_bytes()
    assert packed[offset:offset+length] == payload.read_bytes()
    assert offset + length + 32 == len(packed)
    assert hashlib.sha256(packed).hexdigest() in result.stdout


@pytest.mark.parametrize('missing', RUNTIME)
def test_incomplete_app_rejected_even_under_optimized_python(tmp_path, missing):
    app, _ = make_app(tmp_path)
    (app / missing).unlink()
    output = tmp_path / 'package'
    result = run('payload', app, output, optimized=True)
    assert result.returncode != 0
    assert missing in result.stderr
    assert not (output / 'manifest.json').exists()
    assert not (output / 'payload.zip').exists()


def test_failed_overlay_preserves_previous_delivery(tmp_path):
    stub = tmp_path / 'stub.exe'
    stub.write_bytes(b'MZstub')
    delivery = tmp_path / 'release.exe'
    delivery.write_bytes(b'previous delivery')
    result = run('onefile', stub, tmp_path / 'absent.zip', delivery)
    assert result.returncode != 0
    assert delivery.read_bytes() == b'previous delivery'
