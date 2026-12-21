"""Verify the two production preparation commands against the pinned archive."""
import json
from importlib.util import find_spec
import pkgutil
import runpy
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

PORTABLE = Path(__file__).resolve().parents[1]
BASE = PORTABLE.parent / 'DSCompare_RC9_KOMPLET_ZRODLA.zip'


@pytest.mark.parametrize("flags", [[], ["-O"]])
def test_modified_archive_rejected_before_writing_files(tmp_path, flags):
    source = tmp_path / 'changed.zip'
    # Still a readable zip, with a different digest.
    source.write_bytes(BASE.read_bytes() + b'changed')
    destination = tmp_path / 'output'
    result = subprocess.run(
        [sys.executable, *flags, PORTABLE / 'prepare_source.py', source, destination],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert 'Unverified source baseline' in result.stderr
    assert not destination.exists()


def test_assembled_package_contract(tmp_path):
    desktop = tmp_path / 'desktop'
    subprocess.run([sys.executable, PORTABLE / 'prepare_source.py', BASE, tmp_path], check=True)
    subprocess.run([sys.executable, PORTABLE / 'assemble_engine.py', tmp_path], check=True)
    version = (PORTABLE / 'VERSION').read_text(encoding='utf8').strip()
    package, lock, tauri = (
        json.loads((desktop / name).read_text(encoding='utf8'))
        for name in ('package.json', 'package-lock.json', 'src-tauri/tauri.conf.json')
    )
    assert package['version'] == lock['version'] == lock['packages']['']['version'] == tauri['version'] == version
    assert lock['packages']['']['dependencies'] == package['dependencies']
    assert all(f'node_modules/{name}' in lock['packages'] for name in package['dependencies'])
    info = json.loads((tmp_path / 'build_info.json').read_text(encoding='utf8'))
    assert info['portable_version'] == info['version'] == version
    assert all(version in info[key] for key in ('build_label', 'revision', 'ui_revision'))
    assert (tmp_path / 'VERSION.txt').read_text(encoding='utf8').strip() == info['build_label']
    assert runpy.run_path(str(tmp_path / 'dsac29/__init__.py'))['__version__'] == version
    for crate in (desktop / 'src-tauri', PORTABLE / 'launcher'):
        manifest = tomllib.loads((crate / 'Cargo.toml').read_text(encoding='utf8'))['package']
        locked = tomllib.loads((crate / 'Cargo.lock').read_text(encoding='utf8'))['package']
        assert manifest['version'] == version
        assert [p['version'] for p in locked if p['name'] == manifest['name']] == [version]
    native = (tmp_path / 'dsac29/native_session.py').read_text(encoding='utf8')
    assert native.count("read_deadline = min(started + timeout_s, time.monotonic() + 1.0)") == 1
    sources = PORTABLE.parent / 'review/fix06/dsac29'
    # These are complete modules. A later text patch must not silently change
    # the code reviewed and tested in the repository before it is packaged.
    for module in ('compare', 'geometry_registry', 'native_guard', 'material_guard',
                   'parametric_identity', 'step_reexport_tolerance'):
        source = sources / f'{module}.py'
        assert (tmp_path / 'dsac29' / source.name).read_text(encoding='utf8') == source.read_text(encoding='utf8')
    rust = (desktop / 'src-tauri/src/lib.rs').read_text(encoding='utf8')
    assert rust.count("pub mod progress_tail;") == 1
    assert 'massPreview' in rust and 'DIAGNOSTYKA_SCIAN.txt' in rust
    builder = (tmp_path / 'BUDUJ_WINDOWS.ps1').read_text(encoding='utf8')
    assert '--additional-hooks-dir hooks' in builder and '--collect-all OCP' not in builder
    assert builder.count('--version-file engine_version.txt') == 1
    resource = tmp_path / 'engine_version.txt'
    metadata = resource.read_text(encoding='utf8')
    numeric = (*map(int, version.split('.')), 0)
    for key in ('filevers', 'prodvers'):
        assert f'{key}={numeric}' in metadata
    for key in ('FileVersion', 'ProductVersion'):
        assert f"StringStruct('{key}', '{version}')" in metadata
    if sys.platform == 'win32':
        from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file
        assert load_version_info_from_text_file(str(resource)).toRaw()
    hook = runpy.run_path(str(tmp_path / 'hooks/hook-OCP.py'))
    modules = set(hook['hiddenimports'])
    packages = find_spec('OCP').submodule_search_locations
    expected = {entry.name for entry in pkgutil.iter_modules(packages, prefix='OCP.')}
    assert {'OCP.OCP', 'OCP.TopoDS', 'OCP.STEPCAFControl', 'OCP.BOPAlgo'} <= expected
    assert modules == expected | {'OCP'}
    assert hook['datas']  # Distribution metadata is still packaged.
    # VTK installs factories when these modules are imported. Keep both even
    # though the legacy viewer doesn't refer to any symbols by name.
    viewer = (tmp_path / 'dsac29/gui_qt37.py').read_text(encoding='utf8')
    for plugin in ('vtkInteractionStyle', 'vtkRenderingOpenGL2'):
        assert f'import vtkmodules.{plugin}' in viewer
