"""Freeze the Python API provided by cadquery-ocp 7.9 and its extension."""
from PyInstaller.utils.hooks import collect_all

# Public packages such as OCP.TopoDS forward to OCP.OCP. Nested directories
# such as OCP.TopoDS.TopoDS contain generated stubs that import nonexistent
# packages (OCP.TopoDS.OCP). Keep import failures fatal for the actual API.
datas, binaries, hiddenimports = collect_all(
    'OCP', include_py_files=False,
    filter_submodules=lambda name: name.count('.') <= 1,
    on_error='raise',
)
