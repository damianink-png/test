"""Verify the frozen CAD snapshot and prepare the portable desktop sources.

The production build then applies the current engine overlays with assemble_engine.py.
"""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

BASE_SHA = '3a21c5e7f917e5b64223e2e11a32991ebc677262a4683e9e92d34af234eaeb3f'
HERE = Path(__file__).resolve().parent
ICON_VERSION = '0.545.0'
ICON_PACKAGE = '@lucide/svelte'


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected source baseline for {old!r}')
    return text.replace(old, new)


def extract_verified(base, out):
    with base.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != BASE_SHA:
            raise ValueError('Unverified source baseline')
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            root = 'dscompare_rc9_manual/'
            files = json.loads(archive.read(root + 'SOURCE_MANIFEST.json'))['sha256']
            for name, digest in files.items():
                data = archive.read(root + name)
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError(f'Invalid source digest for {name}')
                target = out / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
    return files


def prepare_bridge(path):
    source = path.read_text(encoding='utf8')
    diagnostic = ' if r.mode=="mass"&&r.files.is_empty()'
    mass = ' }else if r.mode=="mass"{let list=out.join("inputs.json");'
    changes = (
        ('"BOM_A.csv","BOM_B.csv"', '"BOM_A.csv","BOM_B.csv","BOM_A.html","BOM_B.html","_POSTEP_V37.jsonl"'),
        ('let history=fs::read_to_string(job.folder.join("_POSTEP_V37.jsonl")).unwrap_or_default();\n'
         ' let values=history.lines().rev().filter_map(|line|serde_json::from_str::<Value>(line).ok()).take(100).collect::<Vec<_>>();',
         'let values=progress_tail::values(&job.folder.join("_POSTEP_V37.jsonl"),100).unwrap_or_default();'),
        ('tol>10.', 'tol>1.'),
        ('(0, 10] mm', '(0, 1] mm'),
        ('density>1e9', 'density>25000.'),
        ('1.0..=1000000.0', '1.0..=50000.0'),
        (diagnostic, ' if r.mode=="diagnostic"&&!r.files.is_empty()&&r.files.len()!=2{return Err("Wybierz dwa pliki STEP".into())}\n' + diagnostic),
        (mass, ' }else if r.mode=="diagnostic"&&r.files.len()==2{a.extend(["--a".into(),r.files[0].clone(),"--b".into(),r.files[1].clone()]);'
               ' }else if r.mode=="mass"{if !flag(s,"massPreview",true){a.push("--no-preview".into());}let list=out.join("inputs.json");'),
        ('if !valid.contains(&name)', '''let mass_preview = name.strip_prefix("MASA_3D_").and_then(|tail| tail.strip_suffix(".html"))
     .and_then(|index| index.parse::<u16>().ok()).is_some_and(|index| (1..=500).contains(&index));
 if !mass_preview && !valid.contains(&name)'''),
        ('"RAPORT_TESTOW.html"]', '"RAPORT_TESTOW.html","DIAGNOSTYKA_MODELI.txt","DIAGNOSTYKA_SCIAN.txt"]'),
    )
    for old, new in changes:
        source = replace_once(source, old, new)
    path.write_text(source + '\npub mod startup;\npub mod reports;\n\npub mod progress_tail;\n', encoding='utf8')


def update_icons(package):
    dependencies = package['dependencies']
    if dependencies.pop('lucide-svelte') != '^0.468.0':
        raise ValueError('Unexpected icon dependency in baseline')
    dependencies[ICON_PACKAGE] = ICON_VERSION


def configure_desktop(desktop, version):
    about = desktop / 'src/About.svelte'
    about.write_text(replace_once(about.read_text(encoding='utf8'), "'lucide-svelte'", f"'{ICON_PACKAGE}'"), encoding='utf8')
    (desktop / 'svelte.config.js').write_text('export default {};\n', encoding='utf8')
    for name in ('package.json', 'package-lock.json', 'src-tauri/tauri.conf.json'):
        path = desktop / name
        config = json.loads(path.read_text(encoding='utf8'))
        config['version'] = version
        if name == 'package.json':
            update_icons(config)
            # Only the locked esbuild binary installer needs an install script.
            config['allowScripts'] = {'esbuild@0.28.2': True}
        elif name == 'package-lock.json':
            packages = config['packages']
            packages['']['version'] = version
            update_icons(packages[''])
            if packages['node_modules/esbuild']['version'] != '0.28.2':
                raise ValueError('Review the new esbuild installer before enabling it')
            del packages['node_modules/lucide-svelte']
            packages[f'node_modules/{ICON_PACKAGE}'] = {
                'version': ICON_VERSION,
                'resolved': f'https://registry.npmjs.org/@lucide/svelte/-/svelte-{ICON_VERSION}.tgz',
                'integrity': 'sha512-RlAtWefx9MdpXaOMbx3Qv3/NqpeZKOIPxN2D0RBN2+op0opKly8VgYEEWZTT6Ow/zf7UwyTg6/0ExJlsVLK+8g==',
                'license': 'ISC',
                'peerDependencies': {'svelte': '^5'},
            }
        else:
            config['app']['windows'][0].update(
                title='DS Compare', width=1280, height=820, minWidth=480, minHeight=360,
                dragDropEnabled=True,
            )
        path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + '\n', encoding='utf8')

    cargo = desktop / 'src-tauri/Cargo.toml'
    updated = replace_once(cargo.read_text(encoding='utf8'), 'version = "0.5.1"', f'version = "{version}"')
    cargo.write_text(updated, encoding='utf8')
    lock = desktop / 'src-tauri/Cargo.lock'
    package = '[[package]]\nname = "dscompare-desktop"\nversion = '
    updated = replace_once(lock.read_text(encoding='utf8'), package + '"0.5.1"', package + f'"{version}"')
    lock.write_text(updated, encoding='utf8')


def prepare(base, out):
    version = (HERE / 'VERSION').read_text(encoding='utf8').strip()
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version):
        raise ValueError('Invalid portable version')
    files = extract_verified(base, out)
    desktop = out / 'desktop'
    for source in (HERE / 'frontend').iterdir():
        if source.suffix in ('.svelte', '.css', '.ts'):
            target = desktop / 'src' / source.name
        elif source.suffix == '.rs':
            target = desktop / 'src-tauri/src' / source.name
        else:
            continue
        target.write_bytes(source.read_bytes())
    prepare_bridge(desktop / 'src-tauri/src/lib.rs')
    configure_desktop(desktop, version)
    (desktop / 'tests/usability.test.ts').write_bytes((HERE / 'tests/model.test.ts').read_bytes())
    tests = desktop / 'src-tauri/tests'
    tests.mkdir(exist_ok=True)
    (tests / 'desktop_contracts.rs').write_bytes((HERE / 'tests/desktop_contracts.rs').read_bytes())

    checked = 0
    for name, digest in files.items():
        if name.startswith('dsac29/') or name in ('DSCompareV3.py', 'requirements.txt', 'BUDUJ_WINDOWS.ps1'):
            if hashlib.sha256((out / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f'Changed tested CAD engine: {name}')
            checked += 1
    print('TESTED_ENGINE_SOURCE_MATCH_PASS', checked, 'files, pinned run 41291652234')


if __name__ == '__main__':
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
