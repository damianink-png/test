"""Qt GUI regression for the actual packaged desktop source."""
from pathlib import Path

def test_frozen_gui_has_no_partial_report_modal():
    from dsac29 import gui45
    source=Path(gui45.__file__).read_text(encoding="utf-8")
    assert "box.setWindowTitle('Niepełna analiza geometrii')" not in source
    assert "self._reply_coordinate_prompt(token,'review')" in source

def test_gui_imports_work_in_either_order():
    import subprocess
    import sys
    from pathlib import Path

    check = """
from dsac29.gui46 import LegacyWindow, Window as public
from dsac29.gui_modern import ModernWindow
assert public is ModernWindow
assert issubclass(ModernWindow, LegacyWindow)
from dsac29.gui46 import *
assert Window is ModernWindow
from PySide6 import QtWidgets
assert QMenu is QtWidgets.QMenu
assert QAbstractItemView is QtWidgets.QAbstractItemView
assert QStackedWidget is QtWidgets.QStackedWidget
"""
    for first in ('gui_modern', 'gui46'):
        subprocess.run([sys.executable, '-c', f'import dsac29.{first}\n' + check],
                       cwd=Path(__file__).resolve().parents[1], check=True, timeout=30)


def test_vtk_load_preserves_triangles_and_draws_the_finished_scene_once(tmp_path, monkeypatch):
    import numpy as np
    import pytest
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication
    from vtkmodules.vtkRenderingCore import vtkRenderer
    from dsac29 import gui_qt37 as ui

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(ui, '_settings_path', lambda: tmp_path / 'settings.json')
    monkeypatch.setattr(ui.QMessageBox, 'critical', lambda *args: pytest.fail(str(args[-1])))
    scene = tmp_path / 'SCENA_WYNIK.npz'
    np.savez(scene, vertices=np.eye(9, 3, dtype=np.float32), offsets=[0, 6, 9],
             colors=[[.3, .5, .8], [.8, .2, .5]],
             names=['[CHANGED] [R000000] X [A]', '[CHANGED] [R000000] X [B]'])
    w = ui.Window()
    try:
        w.result_dir = tmp_path
        w.viewer_ready = True
        w.renderer = vtkRenderer()
        calls = []
        w.interactor = SimpleNamespace(Initialize=lambda: calls.append('init'))
        render = SimpleNamespace(Render=lambda: calls.append('draw'))
        w.vtk_widget = SimpleNamespace(GetRenderWindow=lambda: render)
        w.render_vtk(scene)
        assert len(w.body_items) == 2
        for n, (_, actor) in enumerate(w.body_actors):
            poly = actor.GetMapper().GetInput()
            triangles = 2 - n
            assert poly.GetNumberOfPolys() == triangles
            for i in range(triangles):
                cell = poly.GetCell(i)
                assert [cell.GetPointId(k) for k in range(3)] == [3*i, 3*i+1, 3*i+2]
        assert calls == ['init', 'draw']
        w.render_vtk(scene)
        assert calls == ['init', 'draw']
    finally:
        w.close()
        app.processEvents()


def test_existing_reset_button_is_below_compare_and_results_table_is_hidden():
    from PySide6.QtWidgets import QApplication
    # Import through the production entrypoint: gui46 installs its modern alias.
    from dsac29.gui46 import Window as ModernWindow
    app=QApplication.instance() or QApplication([])
    w=ModernWindow()
    try:
        assert w.run_compare.text()=="Porównaj rewizje"
        assert w.reset_button.text()=="Nowe porównanie"
        assert not w.reset_button.isHidden()
        assert w._details_toggle.isHidden()
        assert w._details.isHidden()
        w._set_compare_result_state(True)
        assert not w.reset_button.isHidden()
        assert w._details_toggle.isHidden()
        assert w._details.isHidden()
    finally:
        w.close()
        w.deleteLater()
        app.processEvents()
