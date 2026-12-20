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
# flags. Validate those fields and the original worker lifecycle assertions.
update('native_session_lifecycle', (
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
