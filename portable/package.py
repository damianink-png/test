"""Create the portable manifest, ZIP payload and native single-file launcher."""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import struct
from tempfile import NamedTemporaryFile
import zipfile


CHUNK = 4 * 1024 * 1024
MARKER = b'DSCPORTABLE01ZIP'
FOOTER = struct.Struct('<16sQQ')
REQUIRED = {'DSCompareDesktop.exe', 'WebView2/msedgewebview2.exe', 'engine/DSCompare/DSCompare.exe'}


@contextmanager
def staged(path):
    """Keep the previous output intact until writing and verification finish."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=path.name + '.', delete=False) as handle:
        temp = Path(handle.name)
    try:
        yield temp
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def transfer(source, destination, digest):
    size = 0
    for block in iter(lambda: source.read(CHUNK), b''):
        destination.write(block)
        digest.update(block)
        size += len(block)
    return size


def pack(app, output):
    entries = [(p, p.relative_to(app).as_posix()) for p in sorted(app.rglob('*')) if p.is_file()]
    missing = REQUIRED.difference(name for _, name in entries)
    if missing:
        raise ValueError('Missing portable component: ' + ', '.join(sorted(missing)))
    version = Path(__file__).with_name('VERSION').read_text(encoding='utf8').strip()
    files = []
    # Publish the manifest last. Hash precisely the bytes entering each ZIP
    # member, avoiding a second read of the complete WebView and CAD trees.
    with staged(output / 'manifest.json') as manifest, staged(output / 'payload.zip') as archive:
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as package:
            for path, name in entries:
                info = zipfile.ZipInfo.from_file(path, name)
                info.compress_type = zipfile.ZIP_DEFLATED
                digest = hashlib.sha256()
                with path.open('rb') as src, package.open(info, 'w') as dst:
                    size = transfer(src, dst, digest)
                files.append({'path': name, 'size': size, 'sha256': digest.hexdigest()})
        manifest.write_text(json.dumps({'version': version, 'files': files}, ensure_ascii=False,
                                       separators=(',', ':')), encoding='utf8')
    print('PORTABLE_PAYLOAD_PASS', len(files), 'files',
          sum(f['size'] for f in files), 'uncompressed bytes', flush=True)


def onefile(stub, payload, output):
    digest = hashlib.sha256()
    with staged(output) as temp:
        with stub.open('rb') as launcher, payload.open('rb') as archive, temp.open('w+b') as out:
            offset = transfer(launcher, out, digest)
            length = transfer(archive, out, digest)
            footer = FOOTER.pack(MARKER, offset, length)
            out.write(footer)
            digest.update(footer)
            size = out.tell()
            out.seek(-FOOTER.size, 2)
            if out.read(FOOTER.size) != footer or offset + length + FOOTER.size != size:
                raise ValueError('Failed to verify OneEXE payload footer')
    print('ONEFILE_OVERLAY_PASS', size, 'bytes', 'sha256', digest.hexdigest(), flush=True)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    payload = commands.add_parser('payload')
    payload.add_argument('app', type=Path)
    payload.add_argument('output', type=Path)
    overlay = commands.add_parser('onefile')
    overlay.add_argument('stub', type=Path)
    overlay.add_argument('payload', type=Path)
    overlay.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.command == 'payload':
        pack(args.app, args.output)
    else:
        onefile(args.stub, args.payload, args.output)


if __name__ == '__main__':
    main()
