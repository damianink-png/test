"""Apply verified minimal Qt GUI fixes to the frozen RC9 source bundle.

This patch is deliberately anchored to the source lines printed by
DS Compare UI source anchors CI. It refuses unknown source versions.
"""
from pathlib import Path
import sys

root=Path(sys.argv[1])
def change(filename,old,new):
    path=root/"dsac29"/filename
    data=path.read_text(encoding="utf-8")
    if filename=="gui_modern.py":
        # The frozen Qt source uses two-space method indentation.
        old="\n".join(line[1:] if line.startswith("   ") else line for line in old.split("\n"))
        new="\n".join(line[1:] if line.startswith("   ") else line for line in new.split("\n"))
    count=data.count(old)
    if count!=1:
        raise RuntimeError(f"UI patch anchor missing or duplicated: {filename}: {count}: {old[:80]!r}")
    path.write_text(data.replace(old,new),encoding="utf-8")

change("gui_modern.py",
       "   self.run_compare.setText('Porównaj');self.run_compare.setMinimumWidth(220)",
       "   self.run_compare.setText('Porównaj rewizje');self.run_compare.setMinimumWidth(220)")

# Reuse the EXISTING reset_button; move it under the comparison action,
# rather than creating a duplicate or leaving it below export results.
change("gui_modern.py",
       "   lay.addWidget(self._compare_run_host)\n",
       """   lay.addWidget(self._compare_run_host)
   self.reset_button.setText('Nowe porównanie');self.reset_button.setObjectName('text-button')
   try:self.reset_button.clicked.disconnect()
   except (TypeError,RuntimeError):pass
   self.reset_button.clicked.connect(self.new_comparison)
   lay.addWidget(self.reset_button,alignment=Qt.AlignCenter)
""")
change("gui_modern.py",
       """   self.reset_button.setText('Nowe porównanie');self.reset_button.setObjectName('text-button')
   try:self.reset_button.clicked.disconnect()
   except (TypeError,RuntimeError):pass
   self.reset_button.clicked.connect(self.new_comparison)
   lay.addWidget(self.reset_button,alignment=Qt.AlignCenter)
   self.reset_button.hide()
   self._details_toggle=QPushButton('Pokaż szczegółową listę zmian')""",
       """   self._details_toggle=QPushButton('Pokaż szczegółową listę zmian')""")

# Keep internal table objects for compatibility with existing summary and
# CSV code, but never place the table, search/filter or details toggle on
# the visible comparison page.
change("gui_modern.py",
       "   self._details_toggle.hide();lay.addWidget(self._details_toggle)",
       "   self._details_toggle.hide()")
change("gui_modern.py",
       "   dt.addWidget(self.compare_table);lay.addWidget(self._details);self._details.hide()",
       "   dt.addWidget(self.compare_table);self._details.hide()")
change("gui_modern.py",
       """   self.reset_button.setVisible(done)
   self._details_toggle.setVisible(done)
   if not done:self._details.hide()""",
       """   self.reset_button.show()
   self.reset_button.setEnabled(self.process is None)
   self._details_toggle.hide()
   self._details.hide()""")

# A hidden detail table can be rendered by Qt during teardown. The delegate
# must not assume that the immediate QFrame has the main window's theme.
change("gui46.py",
       "  win=self.parent().window();palette=PALETTES.get(win.theme.currentText(),PALETTES['Jasny'])",
       "  win=self.parent().window();theme=win.theme.currentText() if hasattr(win,'theme') else 'Jasny';palette=PALETTES.get(theme,PALETTES['Jasny'])")

# Resolve the production window lazily. gui_modern can then import its
# superclass without attempting to import itself halfway through loading.
change("gui_modern.py", "from .gui46 import Window as PreviousWindow",
       "from .gui46 import LegacyWindow as PreviousWindow")
change("gui46.py", "class Window(BaseWindow):", "class LegacyWindow(BaseWindow):")
change("gui46.py",
       """LegacyWindow = Window
from .gui_modern import ModernWindow as Window

def main(a='',b=''):""",
       """def __getattr__(name):
    if name == 'Window':
        from .gui_modern import ModernWindow
        globals()['Window'] = ModernWindow
        return ModernWindow
    raise AttributeError(name)

__all__ = [name for name in globals() if not name.startswith('_')] + ['Window', 'main']

def main(a='',b=''):
 from .gui_modern import ModernWindow as Window""")

# An older GUI must never block analysis on the partial-report modal.
# The worker already auto-approves safe partial reports, but this also
# protects the GUI if it encounters a legacy material_unverified request.
p=root/"dsac29"/"gui45.py"
s=p.read_text(encoding="utf-8")
start=s.index("        if data.get('material_unverified'):")
end=s.index("        delta=data.get('translation_mm',[0,0,0])",start)
old=s[start:end]
if "QMessageBox(self);box.setWindowTitle('Niepełna analiza geometrii')" not in old:
    raise RuntimeError("Unexpected material modal source; refusing unsafe patch")
s=s[:start]+"""        if data.get('material_unverified'):
            self.active_log.appendPlainText(
                'Zapisuję automatycznie raport częściowy; niepotwierdzone pary pozostają do sprawdzenia.')
            self._reply_coordinate_prompt(token,'review')
            return
"""+s[end:]
p.write_text(s,encoding="utf-8")
print("DSCOMPARE_MINIMAL_GUI_PATCH_PASS",root,flush=True)
