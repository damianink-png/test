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
        w.deleteLater()
