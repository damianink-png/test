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
