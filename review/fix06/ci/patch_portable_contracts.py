"""Migrate tests from the immutable RC9 zip to the current desktop contracts.

Run on the extracted tests only. Every edit must match one known fragment.
The release archive, rounding, error budgets and geometry proofs stay intact.
"""
from pathlib import Path
import sys


def update(file, *changes):
    path = Path(sys.argv[1]) / 'tests' / f'test_{file}.py'
    source = path.read_text(encoding='utf-8')
    for old, new in changes:
        if source.count(old) != 1:
            raise ValueError(f'Unexpected test source in {file}: {old[:80]!r}')
        source = source.replace(old, new)
    compile(source, str(path), 'exec')
    path.write_text(source, encoding='utf-8')


# A successful isolated reply now includes the proof stages and two negative
# flags. Let pytest capture the fake child's stderr directly. An unread pipe
# would keep a descriptor open after the test session drops the child.
update('native_session_lifecycle',
    ('stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)', 'stdout=subprocess.DEVNULL)'),
    (
    "assert json.loads(reply.read_text())=={'ok':True,'match':True}",
    """payload=json.loads(reply.read_text())
                assert payload['ok'] is True and payload['match'] is True
                assert payload['different_in_place'] is False
                assert payload['inventory_unresolved'] is False
                assert payload['proof_stages'][:2]==['load_brep','describe_shapes']"""))

# Incomplete operations have no positive result. They also no longer discard
# independently verified pairs or raise on the first inconclusive operand.
update('r223_rc4_registration_fail_closed', (
    """    with pytest.raises(native_guard.NativeGeometryFailure,match='niezweryfikowanych'):
        frame_support(a,b,.01,verify_all=True)""",
    """    proof=frame_support(a,b,.01,verify_all=True)
    assert proof['unverified']==len(a)
    assert proof['count']==proof['proofs']==0 and proof['pairs']==[]"""))
update('r223_rc2',
    ('def test_world_failure_aborts_compare', 'def test_world_failure_cannot_certify_a_pair'),
    ("""    monkeypatch.setattr(importlib.import_module('dsac29.step_reexport_tolerance'),'reexport_equivalent_world',failed)
    with pytest.raises(NativeGeometryFailure,match='test timeout'):
        module.compare([solid()],[solid()],.01,step_reexport_tolerance=True)""",
    """    monkeypatch.setattr(module,'guarded_world_reexport',failed)
    monkeypatch.setattr(module,'equivalent_rigid',failed)
    events=[]
    rows=module.compare([solid()],[solid()],.01,step_reexport_tolerance=True,
                        revision_only=True,progress=events.append)
    assert any('test timeout' in event for event in events)
    assert sorted(row.status for row in rows)==['UNCERTAIN','UNCERTAIN']
    assert {(row.a_index,row.b_index) for row in rows}=={(0,None),(None,0)}"""))
update('r22_2_native_guard',
    ('test_large_registered_frame_native_worker_crash_aborts_whole_comparison',
     'test_large_registered_frame_native_worker_crash_is_local'),
    ("""    with pytest.raises(NativeGeometryFailure,match='symulowana awaria'):
        compare(a,b,certified_pairs=[(i,i) for i in range(600)],revision_only=True)""",
    """    events=[]
    rows=compare(a,b,certified_pairs=[(i,i) for i in range(600)],revision_only=True,progress=events.append)
    assert any('symulowana awaria' in event for event in events)
    assert len(rows)==602
    assert {(r.a_index,r.b_index) for r in rows if r.status=='SAME'}=={(i,i) for i in range(600)}
    assert {(r.a_index,r.b_index) for r in rows if r.status=='UNCERTAIN'}=={(600,None),(None,600)}"""))

# The population check can safely stop the search before enumerating rigid
# edges. Check the actual exclusions and preserve the ban on Common.
update('registered_rigid_reexport', (
    "assert not regions and stats['boolean_checks']==0 and stats['rigid_pairs_excluded']>0",
    """assert not regions and stats['boolean_checks']==0 and stats['candidate_pairs']==0
    assert stats['removed_repeated_occurrences_excluded']==1
    assert stats['added_repeated_occurrences_excluded']==2"""))

# Preserve both fixtures: seven identical additional copies must not be sent
# to Common, but no seventh distinct candidate may be dropped from the tie.
update('manual_audit', (
    " out,regions,stats=ro.merge_material_revisions([a],[b]*7,records)",
    """ out,regions,stats=ro.merge_material_revisions([a],[b]*7,records)
 assert not calls and not regions and stats['accepted']==0 and out==records
 choices=[describe(BRepPrimAPI_MakeBox(24+i*.1,10,10).Shape(),f'plate-{i}',str(i)) for i in range(7)]
 out,regions,stats=ro.merge_material_revisions([a],choices,records)
 assert stats['ambiguous']==1 and stats['candidate_pairs']==7 and not regions"""))

# Compare the generic model matcher against the historical transform oracle,
# and independently check the later revision-only repeated-occurrence policy.
update('optimization_10',
    ("    assert Counter(r.status for r in rows)==expected", """    if changes and repeated:
        expected={'SAME':7,'REMOVED':2,'ADDED':2}
        assert {r.a_index for r in rows if r.status=='REMOVED'}=={6,8}
        assert {r.b_index for r in rows if r.status=='ADDED'}=={6,8}
    assert Counter(r.status for r in rows)==expected"""),
    ('        after=compare(a,b,revision_only=True,exact_serialization=True)',
     """        revision=compare(a,b,revision_only=True,exact_serialization=True)
        assert Counter(r.status for r in revision)=={'ADDED':7,'REMOVED':7}
        assert {r.a_index for r in revision if r.status=='REMOVED'}==set(range(7))
        assert {r.b_index for r in revision if r.status=='ADDED'}==set(range(7))
        before=old(a,b,revision_only=False,exact_serialization=True)
        after=compare(a,b,revision_only=False,exact_serialization=True)"""),
    ('        before=old(a,b,revision_only=True,exact_serialization=True)\n',''))
update('r10_reliability', (
    "    assert len(records)==count and all(r.status=='MOVED' for r in records)",
    """    assert len(records)==2*count and all(r.status in ('REMOVED','ADDED') for r in records)
    assert {r.a_index for r in records if r.status=='REMOVED'}==set(range(count))
    assert {r.b_index for r in records if r.status=='ADDED'}==set(range(count))
    # General matching still exposes transforms when explicitly requested.
    records=compare(a,b,revision_only=False)
    assert {(r.a_index,r.b_index) for r in records}=={(i,count-1-i) for i in range(count)}
    # In the large-component audit the row gap is normalized by the entire
    # assembly span. A small gap must not certify occurrence identity.
    gap=.85*(26-4)/(30*(count-1)+4)
    expected='UNCERTAIN' if gap<=.025 else 'MOVED'
    assert len(records)==count and all(r.status==expected for r in records)"""))
update('r1129_no_surplus_absr', (
    "    assert sum(r.status=='MOVED' for r in classified)==1",
    """    assert len(classified)==9 and not any(r.status=='MOVED' for r in classified)
    assert [(r.a_index,r.b_index) for r in classified if r.status=='REMOVED']==[(7,None)]
    assert [(r.a_index,r.b_index) for r in classified if r.status=='ADDED']==[(None,7)]
    assert np.allclose(aligned[7].center-a[7].center,[0.,6.,0.])"""))
update('r7_alignment_preview', (
    'auto_align=True,alignment_approval=approve,progress=None',
    'auto_align=True,automatic_alignment=True,alignment_approval=approve,progress=None'))

# The adaptive volume integral now resolves the captured centroid deviation.
# Test the real value AND the old 0.2 mm drift while retaining the real B-Rep.
update('registered_centroid_reexport', (
    """def test_registered_large_frame_does_not_send_equivalent_originals_to_common(registered):
    a,b=pair()
    assert np.linalg.norm(a.center-b.center)>.19""",
    """@pytest.mark.parametrize('fallback_center',[False,True])
def test_registered_large_frame_does_not_send_equivalent_originals_to_common(registered,fallback_center):
    from dataclasses import replace
    a,b=pair()
    assert np.linalg.norm(a.center-b.center)<.001
    if fallback_center:
        b=replace(b,center=b.center+np.array([.2,0.,0.]))
        assert np.linalg.norm(a.center-b.center)>.19"""))

# The current pipeline assigns material changes only after Common/Cut.
update('r15_material_renamed', (
    """    rec=classify_revisions(a,b,compare(a,b))
    assert sorted(r.status for r in rec)==['CHANGED','CHANGED','SAME'],rec""",
    """    from dsac29.revision_overlap import merge_material_revisions
    rec=classify_revisions(a,b,compare(a,b,revision_only=True),geometry_first=True)
    rec,regions,stats=merge_material_revisions(a,b,rec)
    assert len(regions)==stats['accepted']==2
    assert sorted(r.status for r in rec)==['CHANGED','CHANGED','SAME'],rec"""))

# Exercise both the default assembly and the explicit flat ZW3D fallback.
update('r1112_worker_safe_default',
    ("""def test_worker_export_is_flat_without_explicit_safe_flag(tmp_path,monkeypatch):
    monkeypatch.setenv('DSCOMPARE_SAFE_EXPORT','0')  # worker overrides this only during its isolated process""",
    """import pytest

@pytest.mark.parametrize('flat',[False,True])
def test_worker_export_preserves_single_solid(tmp_path,monkeypatch,flat):
    monkeypatch.setenv('DSCOMPARE_FLAT_FALLBACK','0')"""),
    ("'--no-bom'])", "'--no-bom']+(['--flat-zw3d'] if flat else []))"),
    ("""    assert b'NEXT_ASSEMBLY_USAGE_OCCURRENCE' not in raw
    assert 'plaski STEP' in (out/'RAPORT.html').read_text(encoding='utf8')""",
    """    assert (b'NEXT_ASSEMBLY_USAGE_OCCURRENCE' in raw) is (not flat)
    groups=json.loads((out/'GRUPY_ZW3D.json').read_text(encoding='utf8'))
    assert groups['status']==('plaskie_warstwy_step' if flat else 'natywne_podzlozenia_step')
    assert groups['liczba_bryl']==1
    assert ('plaski STEP' if flat else 'STEP ze struktura podzlozen') in (out/'RAPORT.html').read_text(encoding='utf8')"""))
update('r1116_safe_groups_and_about',
    ("'DSCOMPARE_SAFE_EXPORT','1'", "'DSCOMPARE_FLAT_FALLBACK','1'"),
    ('wymaga_zweryfikowanego_grupowania_przez_api_zw3d','plaskie_warstwy_step'))
update('r119_safe_step_bom_z3',
    ("'DSCOMPARE_SAFE_EXPORT','1'", "'DSCOMPARE_FLAT_FALLBACK','1'"),
    ('plaski_bez_pustych_absr','plaski_awaryjny'))

# STEP readback returns four-decimal RGB values. Only roles actually exported
# should occur (the palette also defines independent Common/Cut colours).
update('v45_revision_export',
    (" assert set(map(tuple,diag['kolory_wczytane_rgb']))==set(REVISION_COLORS.values())",
    """ roles=('SAME','RENAMED','ADDED','REMOVED','MOVED','MOVED_OLD','CHANGED_NEW','CHANGED_OLD','UNCERTAIN_OLD','UNCERTAIN_NEW')
 expected={tuple(round(c,4) for c in REVISION_COLORS[k]) for k in roles}
 assert set(map(tuple,diag['kolory_wczytane_rgb']))==expected"""),
    (" assert 'Stara wersja A' in (folder/'RAPORT.html').read_text()",
    """ report=(folder/'RAPORT.html').read_text(encoding='utf-8')
 assert 'A — stara rewizja:' in report and 'B — nowa rewizja:' in report"""))
update('output_palette', (
    """    assert COLORS['SAME']==REVISION_COLORS['SAME']==MATERIAL_COLORS['CHANGED_COMMON']
    assert COLORS['ADDED']==MATERIAL_COLORS['CHANGED_ADDED']
    assert COLORS['REMOVED']==MATERIAL_COLORS['CHANGED_REMOVED']""",
    """    for body,region in [('SAME','CHANGED_COMMON'),('ADDED','CHANGED_ADDED'),('REMOVED','CHANGED_REMOVED')]:
        assert COLORS[body]==REVISION_COLORS[body]
        assert MATERIAL_COLORS[region]==REVISION_COLORS[region]
        assert COLORS[body]!=MATERIAL_COLORS[region]"""))
update('v36_ui_and_preview', ("'#9199A6'", "'#249B60'"))
update('v46_ui_speed', ("assert cache.hits==(7 if rotation==0 else 0)", "assert cache.hits==7"))

# Unlike a transient error, a timeout is not retried on the same placement.
# test_registration_continuation covers that separate case. Make this
# distinction explicit and verify the RC9 fixture before adapting it.
update('frame_proof_cache',
    ("raise NativeGeometryFailure('simulated timeout')",
     "raise NativeGeometryFailure('simulated transient native error')"))

# Always close the CSV reader, even if a field fails to parse. The original
# escaping and negative-measurement assertions remain unchanged.
# The deferred alignment proposal and extended search replaced align_assembly.
update('v41_regression',
    ("    rows=list(csv.reader(f.open(encoding='utf-8-sig'),delimiter=';'))",
     """    with f.open(encoding='utf-8-sig', newline='') as stream:
        rows=list(csv.reader(stream,delimiter=';'))"""),
    ("""    from dsac29.alignment import AlignmentUnavailable
    import dsac29.alignment as alignment
    def unavailable(*a,**kw):raise AlignmentUnavailable('Test niejednoznaczności')
    monkeypatch.setattr(alignment,'align_assembly',unavailable)""",
    """    from dsac29 import deferred_alignment,registration_search
    attempts=[]
    def unavailable(*a,**kw):
        attempts.append(1)
        return dict(status='unresolved',reason='Test niejednoznaczności')
    monkeypatch.setattr(deferred_alignment,'propose_from_stage1',unavailable)
    monkeypatch.setattr(registration_search,'continue_registration',unavailable)"""),
    ("tmp_path,step=False,diff_step=False,align=True,progress=None)",
     "tmp_path,step=False,diff_step=False,align=True,automatic_alignment=True,progress=None)"),
    ("""    assert 'Porównano oryginalne' in (folder/'RAPORT.html').read_text()
    assert (folder/'OSTRZEZENIA.txt').is_file()""",
    """    assert len(attempts)==2
    for name in ('RAPORT.html','OSTRZEZENIA.txt'):
        message=(folder/name).read_text(encoding='utf-8')
        assert 'Porównano modele w oryginalnych współrzędnych.' in message
        assert 'Test niejednoznaczności' in message"""))

# Keep the C++ DLL API checks. The old v46 workflow was never shipped in
# the pinned archive. Check the actual Windows build chain for this release.
update('v30_contract', (
    """def test_workflow_builds_exe_and_dll():
    wf = (ROOT / '.github' / 'workflows' / 'build-dscompare-v46-r113.yml').read_text(encoding='utf-8')
    assert '--collect-all OCP' in wf
    assert 'DSAssemblyCompare2019.dll' in wf
    assert 'DSCompareV3.exe' in wf""",
    """def test_workflow_builds_cad_desktop_and_both_launchers():
    wf = (ROOT / '.github' / 'workflows' / 'desktop-portable.yml').read_text(encoding='utf-8')
    assert './BUDUJ_WINDOWS.ps1 -NoInstall' in wf
    assert 'src-tauri/engine/DSCompare/DSCompare.exe' in wf
    assert 'npm run tauri -- build --no-bundle' in wf
    assert '--features onefile --locked' in wf
    for kind in ('portable','onefile'):
        assert f'verify_delivery.ps1 -Launcher (Resolve-Path delivery/{kind}/DSCompare.exe)' in wf"""))

# The Qt compatibility shell uses a scrollable page with two mutually
# exclusive views. Check both at each size instead of looking for a removed
# results toolbar that used to share space with the file pickers.
update('r1111_workspace_layout',
    ("'width,height,expected_columns',[(1366,850,6),(1120,735,6),(940,720,3)]",
     "'width,height,stacked',[(1366,850,False),(1120,735,True),(940,720,True)]"),
    ("monkeypatch,width,height,expected_columns", "monkeypatch,width,height,stacked"),
    ("""        assert not w.centralWidget().findChildren(QScrollArea)
        assert w._metric_columns==expected_columns
        assert w.compare_table.isVisible()
        assert w.compare_table.width()>=w.export_box.width()-6, 'result table must occupy full width'
        assert w.export_box.height()<=66, 'file actions must be a compact toolbar'
        assert len([b for b in w.compare_open.values() if b.isVisible()])==3""",
    """        assert isinstance(w.pages['compare'],QScrollArea)
        assert w._source_stacked is stacked
        assert not w._actions.isVisible() and not w.compare_table.isVisible()
        page=w.pages['compare'].widget()
        from PySide6.QtCore import QRect
        inputs=[]
        for item in (w.a,w.b,w.run_compare,w.cancel_compare,w.reset_button):
            area=QRect(item.mapTo(page,QPoint()),item.size())
            assert item.isVisible() and area.isValid() and page.rect().contains(area)
            assert all(not area.intersects(other) for other in inputs)
            inputs.append(area)
        assert (inputs[0].y()<inputs[1].y()) is stacked
        w._set_compare_result_state(True);app.processEvents()
        assert not w.a.isVisible() and not w.b.isVisible()
        assert not w.compare_table.isVisible()
        assert len([b for b in w.compare_open.values() if b.isVisible()])==7"""),
    ('for obj in (w.a,w.b,w.run_compare,w.cancel_compare,w.compare_table,w.export_box,w.progress,w.report_progress,w.reset_button):',
     'for obj in (w._success,w._actions,w.reset_button,*w.compare_open.values()):'),
    ("""        page=w.pages['compare']
        rects=[]
        for item in (w.a,w.b,w.compare_table,w.export_box):""",
    """        rects=[]
        for item in (w.reset_button,w._success,w._actions):
            assert item.isVisible()"""))
update('r116_ui_clip_regression',
    ("        assert win.compare_open['POROWNANIE_KOLORY.step'].isVisible()",
    """        assert not win._actions.isVisible()
        win._set_compare_result_state(True);app.processEvents()
        assert len(win.compare_open)==7 and all(button.isVisible() for button in win.compare_open.values())"""),
    ("widgets=[item for item in (win.export_name,*win.compare_open.values()) if item.isVisible()]",
     "widgets=list(win.compare_open.values())"),
    ('obj.mapTo(win.export_box,', 'obj.mapTo(win._actions,'),
    ('assert win.export_box.rect()', 'assert win._actions.rect()'))
for file,win in [('r116_large_models_ui_names','win'),('r116_ui_clip_regression','win'),('r119_safe_step_bom_z3','w')]:
    update(file, (f"assert {win}.safe_export.isVisible() and {win}.full_bom.isVisible()",
                  f"assert {win}.safe_export.isHidden() and {win}.safe_export.isChecked() and {win}.full_bom.isVisible()"))
update('r117_z3d_body_color_and_ui',
    ('assert len(EXPORT_COLOR_CHOICES)==9',
    """assert len(EXPORT_COLOR_CHOICES)==10
        assert len({key for key,_,_ in EXPORT_COLOR_CHOICES})==10
        assert len({rgb for _,_,rgb in EXPORT_COLOR_CHOICES})==10"""),
    ('w.mass_table.horizontalScrollBarPolicy()==Qt.ScrollBarAlwaysOff',
     'w.mass_table.horizontalScrollBarPolicy()==Qt.ScrollBarAsNeeded'))
update('r10_reliability',
    ('    w.close();w=gui46.Window()', """    assert w.verify_mode.currentData()=='full'
    w._save_settings_explicit()
    w.close();w=gui46.Window()"""),
    ("""    assert w.verify_mode.currentData()=='full'
    assert w.compare_table.verticalScrollBarPolicy""",
    """    assert w.verify_mode.currentData()=='auto' and w.schema.currentText()=='AP214IS'
    assert w.compare_table.verticalScrollBarPolicy"""))

# The current Common stage pairs the sample's overlapping old and new body
# into a single CHANGED result. Read the actual worker files, then use the
# lazy CSV reader to exercise both versions of the Qt filter.
for file in ('v45_revision_export','v46_ui_speed'):
    update(file,(' assert w.compare_table.rowCount()==6',
    """ assert w.compare_table.rowCount()==0
 from dsac29.gui_modern import ModernWindow
 import json
 report=json.loads((w.results['compare']/'PODSUMOWANIE.json').read_text(encoding='utf-8'))
 assert report['statuses']==dict(CHANGED=1,SAME=1,MOVED=1,ADDED=1,REMOVED=1)
 assert len(report['records'])==5 and len(report['material_regions'])==1
 ModernWindow._load_result_table(w,'compare')
 assert w.compare_table.rowCount()==5"""))
update('v45_revision_export',
    ('assert all(w.compare_table.isRowHidden(i) for i in range(6))',
     'assert all(w.compare_table.isRowHidden(i) for i in range(5))'),
    ('assert all(not w.compare_table.isRowHidden(i) for i in range(6))',
     'assert all(not w.compare_table.isRowHidden(i) for i in range(5))'))
update('v46_ui_speed',
    ("w.select_filter('ADDED');assert sum(not w.compare_table.isRowHidden(i) for i in range(6))==2",
    """for category in report['statuses']:
  w.select_filter(category)
  assert [w.row_statuses[i] for i in range(5) if not w.compare_table.isRowHidden(i)]==[category]"""),
    ("'#111316'", "'#0B1119'"),
    ("'#f7f8fa'", "'#E5ECF4'"),
    (' w.close();w=Window()', ' w._save_settings_explicit();w.close();w=Window()'))
