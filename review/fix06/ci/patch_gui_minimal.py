"""Apply verified minimal Qt GUI fixes to the frozen RC9 source bundle.

This patch is deliberately anchored to the source lines printed by
DS Compare UI source anchors CI. It refuses unknown source versions.
"""
from pathlib import Path
import sys

root=Path(sys.argv[1])
updated={}
def change(filename,old,new):
    path=root/"dsac29"/filename
    data=updated[path] if path in updated else path.read_text(encoding="utf-8")
    if filename=="gui_modern.py":
        # The frozen Qt source uses two-space method indentation.
        old="\n".join(line[1:] if line.startswith("   ") else line for line in old.split("\n"))
        new="\n".join(line[1:] if line.startswith("   ") else line for line in new.split("\n"))
    count=data.count(old)
    if count!=1:
        raise RuntimeError(f"UI patch anchor missing or duplicated: {filename}: {count}: {old[:80]!r}")
    updated[path]=data.replace(old,new)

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
       """from typing import TYPE_CHECKING as _TYPE_CHECKING
if _TYPE_CHECKING:
    from .gui_modern import ModernWindow as Window

def __getattr__(name):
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
updated[p]=s

# Visibility must be final before fitting the camera. Draw once after the
# interactor is ready, instead of drawing before, during and after setup.
viewer = "gui_qt37.py"
change(viewer, 'def refresh_legend(self,*_):', 'def refresh_legend(self,*_,draw=True):')
change(viewer,
       """        self.vtk_widget.GetRenderWindow().Render()

    def set_visible_indices""",
       """        if draw:self.vtk_widget.GetRenderWindow().Render()

    def set_visible_indices""")
change(viewer,
       """            self.scene_is_result=Path(path).name=='SCENA_WYNIK.npz' and Path(path).parent==self.result_dir
            self.refresh_legend()""",
       """            self.refresh_legend(draw=False)""")
change(viewer,
       """            self.interactor.Initialize();self.vtk_widget.GetRenderWindow().Render()
            self.refresh_legend()
            self.active_scene=(str(path.resolve()),path.stat().st_mtime_ns)""",
       """            self.interactor.Initialize();self.vtk_widget.GetRenderWindow().Render()
            self.active_scene=scene_key""")
change(viewer, "        if getattr(self,'active_scene',None)==(str(path.resolve()),path.stat().st_mtime_ns):",
       """        scene_key=(str(path.resolve()),path.stat().st_mtime_ns)
        if getattr(self,'active_scene',None)==scene_key:""")
change(viewer, "            import vtkmodules.vtkInteractionStyle\n",
       "            import vtkmodules.vtkInteractionStyle  # noqa: F401 - register VTK interactor factories\n")
change(viewer, "            names=arr['names']\n", "")
change(viewer,
       """            arr=np.load(path,allow_pickle=False)
            vertex=arr['vertices'];offset=arr['offsets'];colors=arr['colors']""",
       """            with np.load(path,allow_pickle=False) as arr:
                vertex=arr['vertices'];offset=arr['offsets'];colors=arr['colors'];names=arr['names']""")
change(viewer, "vertex[offset[i]:offset[i+1]].astype(np.float32)",
       "vertex[offset[i]:offset[i+1]].astype(np.float32,copy=False)")
change(viewer,
       """                cells=np.arange(n*4,dtype=np.int64).reshape(n,4)
                cells[:,0]=3
                cells[:,1:]=np.arange(n*3,dtype=np.int64).reshape(n,3)
                tri=vtkCellArray();tri.SetCells(n,numpy_to_vtkIdTypeArray(cells.ravel(),deep=True))""",
       """                ids=numpy_to_vtkIdTypeArray(np.arange(n*3,dtype=np.int64),deep=True)
                tri=vtkCellArray()
                if not tri.SetData(3,ids):raise ValueError('Błędna siatka trójkątów')""")

for path,source in updated.items():
    compile(source,str(path),'exec')
    path.write_text(source,encoding='utf-8')
print("DSCOMPARE_MINIMAL_GUI_PATCH_PASS",root,flush=True)
