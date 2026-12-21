"""Regression coverage for a medium 379-part no-global-shift revision."""
import inspect
import json
import numpy as np
import pytest
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt
from dsac29 import compare as comparator, native_guard, native_session
from dsac29.geometry import describe
from dsac29.brep_transport import write_brep


@pytest.fixture(autouse=True)
def _isolate_stage_one_from_rigid_matching(monkeypatch):
    """These tests verify the same-position native B-Rep stage only.

    One deliberately unproven STEP copy must not trigger thousands of
    unrelated rigid Booleans over synthetic 80-150-element box assemblies.
    Full rigid geometry has independent dedicated regression suites.
    """
    monkeypatch.setattr(comparator,'equivalent_rigid',
                        lambda *args,**kwargs:(False,None,None))
    # This suite deliberately drives the stage-one native guard with
    # synthetic negative, timeout and transient-crash responses. An exact
    # canonical STEP digest must not short-circuit the simulated failure:
    # the dedicated test_occurrence_identity.py verifies the canonical
    # identity optimization independently.
    from dsac29 import occurrence_identity
    monkeypatch.setattr(occurrence_identity,'prepare_occurrence_identities',
                        lambda *args,**kwargs: {'selected':0,'proven':0,
                                               'skipped':0,'elapsed_s':0.0})


def _part(x,name):
    return describe(BRepPrimAPI_MakeBox(gp_Pnt(float(x),0.,0.),8.,9.,10.).Shape(),
                    name,name)


def test_medium_revision_native_world_proof_does_not_run_unbounded(monkeypatch):
    original=_part(0,'old')
    revised=_part(0,'new')
    far_a=[_part(1_000+i*30,'old-'+str(i)) for i in range(79)]
    far_b=[_part(200_000+i*30,'new-'+str(i)) for i in range(79)]
    assert len(far_a)+1==80
    calls=[]
    monkeypatch.setattr(comparator,'guarded_world_equivalent',
                        lambda a,b,t,**kw:(calls.append(kw.get('timeout_s')) or True))
    from dsac29.geometry_registry import GeometryRegistry
    monkeypatch.setattr(GeometryRegistry,'same_definition',lambda *a:False)
    out=comparator.compare([original]+far_a,[revised]+far_b,revision_only=True,
                           exact_serialization=False)
    assert calls and all(t==25 for t in calls)
    assert any(r.a_index==0 and r.b_index==0 and r.status in ('SAME','RENAMED') for r in out)


def test_unknown_native_world_is_never_same_and_does_not_blow_up_other_parts(monkeypatch):
    original=_part(0,'same')
    revised=_part(0,'same')
    far_a=[_part(1_000+i*30,'old-'+str(i)) for i in range(79)]
    far_b=[_part(200_000+i*30,'new-'+str(i)) for i in range(79)]
    from dsac29.geometry_registry import GeometryRegistry
    monkeypatch.setattr(GeometryRegistry,'same_definition',lambda *a:False)
    def fail(*a,**kwargs):
        raise native_guard.NativeGeometryFailure('synthetic native timeout')
    monkeypatch.setattr(comparator,'guarded_world_equivalent',fail)
    out=comparator.compare([original]+far_a,[revised]+far_b,revision_only=True,
                           exact_serialization=False)
    assert any(r.a_index==0 and r.status=='UNCERTAIN' for r in out)
    assert any(r.b_index==0 and r.status=='UNCERTAIN' for r in out)
    assert not any(r.a_index==0 and r.status in ('SAME','RENAMED') for r in out)


def test_original_equivalent_world_dispatched_in_native_worker(tmp_path):
    a=_part(0,'A');b=_part(0,'B')
    pa=tmp_path/'A.brep';pb=tmp_path/'B.brep'
    write_brep(a.shape,pa);write_brep(b.shape,pb)
    req=tmp_path/'request.json';reply=tmp_path/'reply.json'
    req.write_text(json.dumps({'operation':'world_equivalent',
        'a':str(pa),'b':str(pb),'tolerance':.01}),encoding='utf-8')
    result=native_guard.worker(req,reply)
    assert result==0
    data=json.loads(reply.read_text(encoding='utf-8'))
    assert data['ok'] and data['match'] is True


def test_same_position_medium_assembly_uses_shared_guarded_process(monkeypatch):
    sessions=[]
    def verify(*args, **kwargs):
        sessions.append(native_session.current())
        return True
    monkeypatch.setattr(comparator,'guarded_world_equivalent',verify)
    left=[_part(i*40.,str(i)) for i in range(80)]
    right=[_part(i*40.,str(i)) for i in range(80)]
    rows=comparator.compare(left,right,revision_only=True)
    assert len(rows)==80 and all(row.status=="SAME" for row in rows)
    assert len(sessions)==80 and sessions[0] is not None
    assert all(session is sessions[0] for session in sessions)
    assert native_session.current() is None


def test_per_part_native_progress_reports_last_active_pair():
    src=inspect.getsource(comparator.compare)
    assert 'Zgodność położenia: B-Rep A[' in src
    assert 'world_probe_failures' in src


def test_zw3d_reexport_mass_center_drift_does_not_hide_no_shift_candidate(monkeypatch):
    """Medium 80-599 assemblies must check an 0.2 mm integrated center drift.

    The mocked native proof stands in for the unchanged B-Rep (not a
    descriptor-based SAME). Without the wider lookup no native call occurs.
    """
    from dataclasses import replace
    a=[_part(0,'plate')]+[_part(1000+i*50,'old'+str(i)) for i in range(79)]
    b=[replace(_part(0,'plate'),center=a[0].center+np.array([.2,0.,0.]))]+[
        _part(100000+i*50,'new'+str(i)) for i in range(79)]
    calls=[]
    def verified(*args,**kwargs):
        calls.append(kwargs)
        return True
    monkeypatch.setattr(comparator,'guarded_world_equivalent',verified)
    monkeypatch.setattr(comparator,'guarded_world_reexport',verified)
    out=comparator.compare(a,b,exact_serialization=False,revision_only=True)
    assert calls, 'The centered re-export candidate must reach native B-Rep'
    assert any(r.a_index==r.b_index==0 and r.status=='SAME' for r in out)


def test_zw3d_mass_drift_never_means_geometry_same_without_native_proof(monkeypatch):
    from dataclasses import replace
    a=[_part(0,'plate')]+[_part(1000+i*50,'old'+str(i)) for i in range(79)]
    b=[replace(_part(0,'plate'),center=a[0].center+np.array([.2,0.,0.]))]+[
        _part(100000+i*50,'new'+str(i)) for i in range(79)]
    calls=[]
    def unproven(*args,**kwargs):
        calls.append(1)
        return False
    monkeypatch.setattr(comparator,'guarded_world_equivalent',unproven)
    monkeypatch.setattr(comparator,'guarded_world_reexport',unproven)
    out=comparator.compare(a,b,exact_serialization=False,revision_only=True)
    assert calls
    assert not any(r.a_index==0 and r.status in ('SAME','RENAMED') for r in out)


def test_zw3d_solid_set_fallback_is_name_independent_and_still_requires_brep(monkeypatch):
    from dataclasses import replace
    a=[_part(0,'plate')]+[_part(1000+i*50,'old'+str(i)) for i in range(79)]
    b=[replace(_part(0,'plate'),center=a[0].center+np.array([.2,0.,0.]))]+[
        _part(100000+i*50,'new'+str(i)) for i in range(79)]
    calls=[]
    def proven(*args,**kwargs):
        calls.append(kwargs)
        return False
    monkeypatch.setattr(comparator,'guarded_world_equivalent',proven)
    monkeypatch.setattr(comparator,'guarded_world_reexport',proven)
    comparator.compare(a,b,exact_serialization=False,revision_only=True)
    assert any(k.get('allow_solid_set_proof') is True for k in calls)
    b[0]=replace(b[0],name='renamed_plate')
    calls.clear()
    comparator.compare(a,b,exact_serialization=False,revision_only=True)
    assert any(k.get('allow_solid_set_proof') is True for k in calls)


def test_cad_no_shift_negative_proofs_are_never_promoted_to_same():
    original=_part(0,'plate')
    changed=describe(BRepPrimAPI_MakeBox(gp_Pnt(0,0,0),9.,9.,10.).Shape(),
                     'plate','plate-new')
    out=comparator.compare([original],[changed],revision_only=True,exact_serialization=True)
    assert not any(r.status in ('SAME','RENAMED') for r in out)


def _repeated_150(extra=False):
    """150 located copies from distinct STEP export definitions."""
    from dsac29.alignment import _relocate
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    first=_part(0,'P')
    second=describe(BRepPrimAPI_MakeBox(8.,9.,10.).Shape(),'P','new_definition')
    a=[];b=[]
    for i in range(150):
        pos=np.array([float(i*23),float(i%7*30),float(i%5*10)])
        a.append(_relocate(first,np.eye(3),pos))
        b.append(_relocate(second,np.eye(3),pos))
    if extra:
        b.append(_part(100000,'EXTRA_SOLID'))
    return a,b


def test_150_repeated_zw3d_copies_recover_after_one_unproven_world_sample(monkeypatch):
    from collections import Counter
    from dsac29.geometry_registry import GeometryRegistry
    a,b=_repeated_150(extra=True)
    calls=[]
    # Separate exporter definitions share no serialization shortcut.
    monkeypatch.setattr(GeometryRegistry,'same_definition',lambda *args:False)
    def proof(*args,**kwargs):
        calls.append(1)
        # First old-world/face proof is inconclusive. A different occurrence
        # is independently proven; only then may all copies reuse the anchor.
        return len(calls)>=3
    monkeypatch.setattr(comparator,'guarded_world_equivalent',proof)
    monkeypatch.setattr(comparator,'guarded_world_reexport',proof)
    records=comparator.compare(a,b,revision_only=True,exact_serialization=False)
    counts=Counter(r.status for r in records)
    assert counts['SAME']==150,counts
    assert counts['ADDED']==1 and counts['UNCERTAIN']==0,counts
    assert len(calls)==3, 'Do not run 150 independent native Booleans'


@pytest.mark.parametrize("lookup", ["both","cad_only","mass_only"])
def test_registered_recovery_queries_the_same_two_indexes_as_the_first_pass(monkeypatch,lookup):
    """A cone's seam landmark is far from its integrated mass centre."""
    from dataclasses import replace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax1,gp_Dir,gp_Trsf
    from dsac29 import cad_pose_search
    from dsac29.alignment import _relocate

    left=BRepPrimAPI_MakeCone(10.,4.,30.).Shape()
    right=BRepPrimAPI_MakeCone(10.,4.,30.).Shape()
    if lookup=="mass_only":
        # A re-export can rotate the seam of a surface of revolution.
        rot=gp_Trsf()
        rot.SetRotation(gp_Ax1(gp_Pnt(0.,0.,0.),gp_Dir(0.,0.,1.)),np.pi)
        right=BRepBuilderAPI_Transform(right,rot,True).Shape()
    def copies(shape,rev):
        part=describe(shape,"insert",rev)
        return [_relocate(part,np.eye(3),np.array([i*40.,0.,0.])) for i in range(108)]
    a,b=copies(left,"a"),copies(right,"b")
    if lookup=="cad_only":
        # Reproduce centroid drift without changing the native surfaces.
        b=[replace(p,center=p.center+np.array([.75,0.,0.])) for p in b]
    cad_a,cad_b=cad_pose_search.landmarks(a),cad_pose_search.landmarks(b)
    assert np.linalg.norm(cad_a[0]-a[0].center)>1.
    assert (np.linalg.norm(cad_a[0]-cad_b[0])>.5)==(lookup=="mass_only")
    assert (np.linalg.norm(a[0].center-b[0].center)>.5)==(lookup=="cad_only")
    # Keep one local shift inside the broad search radius but outside .01 mm.
    for i,dx in [(106,.02),(107,6.)]:
        b[i]=_relocate(b[i],np.eye(3),np.array([dx,0.,0.]))
    calls=[]
    def verify(s,t,tol,**kwargs):
        calls.append(s)
        # An inconclusive first trial, followed by an independently verified
        # occurrence of the very same pair of native definitions.
        return s is a[1] and t is b[1]
    monkeypatch.setattr(comparator,'guarded_registered_world',verify)
    rows=comparator.compare(a,b,.01,revision_only=True,registered_frame=True)
    assert [(r.a_index,r.b_index) for r in rows if r.status=='SAME']==[(i,i) for i in range(106)]
    assert {r.a_index for r in rows if r.status=='REMOVED'}=={106,107}
    assert {r.b_index for r in rows if r.status=='ADDED'}=={106,107}
    assert len(rows)==110 and len(calls)<=3


def test_one_native_timeout_cannot_poison_150_repeated_occurrences(monkeypatch):
    from collections import Counter
    from dsac29.geometry_registry import GeometryRegistry
    a,b=_repeated_150()
    monkeypatch.setattr(GeometryRegistry,'same_definition',lambda *args:False)
    tries=[]
    def occasionally_crashes(*args,**kwargs):
        tries.append(1)
        if len(tries)==1:
            raise native_guard.NativeGeometryFailure('OCC transient worker error')
        return True
    monkeypatch.setattr(comparator,'guarded_world_equivalent',occasionally_crashes)
    monkeypatch.setattr(comparator,'guarded_world_reexport',occasionally_crashes)
    records=comparator.compare(a,b,revision_only=True,exact_serialization=False)
    assert Counter(r.status for r in records)=={'SAME':150}
    assert len(tries)==2


def test_completed_native_nonmatches_cannot_certify_repeated_occurrences(monkeypatch):
    from dsac29.geometry_registry import GeometryRegistry
    a,b=_repeated_150()
    monkeypatch.setattr(GeometryRegistry,'same_definition',lambda *args:False)
    calls=[]
    def unverified(*args,**kwargs):
        calls.append(kwargs.get('operation'))
        return False
    monkeypatch.setattr(comparator,'guarded_world_equivalent',unverified)
    monkeypatch.setattr(comparator,'guarded_world_reexport',unverified)
    result=comparator.compare(a,b,revision_only=True,exact_serialization=False)
    assert not any(r.status in ('SAME','RENAMED') for r in result)
    # A completed native False is a negative outcome, not a timeout.
    # It must never certify SAME; status UNCERTAIN is reserved for actual
    # unfinished/failing CAD calls, not mandatory for a finished False.
    assert calls.count('world_family_boundary') == 1
    occurrence_checks = len(calls) - 1
    assert occurrence_checks>3, 'Completed nonmatches must not poison the whole repeated family'
    assert occurrence_checks<=2*len(a), 'All hypotheses must remain bounded by the source occurrences'


def test_four_native_failures_leave_unknowns_without_aborting(monkeypatch):
    """Native timeouts no longer abort other independently verified parts."""
    from dsac29.geometry_registry import GeometryRegistry
    # Four failing positions must not stop an otherwise valid revision.
    a=[_part(i*30,'P') for i in range(4)]+[
        _part(10000+i*50,'old'+str(i)) for i in range(76)]
    b=[_part(i*30,'P') for i in range(4)]+[
        _part(100000+i*50,'new'+str(i)) for i in range(76)]
    monkeypatch.setattr(GeometryRegistry,'same_definition',lambda *args:False)
    tries=[]
    def crashed_worker(*args,**kwargs):
        tries.append(1)
        raise native_guard.NativeGeometryFailure('synthetic OCC worker timeout')
    monkeypatch.setattr(comparator,'guarded_world_equivalent',crashed_worker)
    monkeypatch.setattr(comparator,'guarded_world_reexport',crashed_worker)
    rows=comparator.compare(a,b,revision_only=True,exact_serialization=False)
    assert 1<=len(tries)<=4, 'Duplicate timeout probes must be bounded'
    assert any(r.status=='UNCERTAIN' for r in rows)
    assert not any(r.status in ('SAME','RENAMED') for r in rows[:4])


def test_failed_local_positions_cannot_poison_147_true_matches(monkeypatch):
    from collections import Counter
    from dsac29.alignment import _relocate
    from dsac29.geometry_registry import GeometryRegistry
    a,b=_repeated_150()
    # Three locally moved occurrences are not grounds for rejecting
    # the remaining 147 identical-world-position copies.
    b[:3]=[_relocate(b[i],np.eye(3),np.array([.2,0.,0.])) for i in range(3)]
    monkeypatch.setattr(GeometryRegistry,'same_definition',lambda *args:False)
    calls=[]
    def native_world(left,right,*args,**kwargs):
        calls.append(1)
        return bool(np.linalg.norm(left.center-right.center)<.01)
    monkeypatch.setattr(comparator,'guarded_world_equivalent',native_world)
    monkeypatch.setattr(comparator,'guarded_world_reexport',native_world)
    result=comparator.compare(a,b,revision_only=True,exact_serialization=False)
    counts=Counter(r.status for r in result)
    assert counts['SAME']>=147,counts
    assert all(r.status not in ('SAME','RENAMED') or
               (r.a_index not in (0,1,2) and r.b_index not in (0,1,2))
               for r in result)
    assert len(calls)<=8,'147 unchanged instances should reuse native positive anchor'


def test_six_broken_native_families_do_not_skip_seventh_independent_proof(monkeypatch):
    """No whole-assembly fail budget may poison an unrelated CAD definition."""
    from dsac29.geometry_registry import GeometryRegistry
    from dsac29 import occurrence_identity
    monkeypatch.setattr(GeometryRegistry,'same_definition',lambda *args:False)
    monkeypatch.setattr(occurrence_identity,'prepare_occurrence_identities',
                        lambda *args,**kw: {'selected':0,'proven':0,'skipped':0,'elapsed_s':0.})
    old=[];new=[]
    for i in range(7):
        # Each pair is a different source geometry; none may inherit an
        # earlier failed proof or be mistaken for the same repeat family.
        dims=(8.+i,9.,10.)
        old.append(describe(BRepPrimAPI_MakeBox(gp_Pnt(50.*i,0,0),*dims).Shape(),
                            f'OLD_{i}',f'old_{i}'))
        new.append(describe(BRepPrimAPI_MakeBox(gp_Pnt(50.*i,0,0),*dims).Shape(),
                            f'NEW_{i}',f'new_{i}'))
    for i in range(73):
        old.append(_part(10000+i*50,f'OLD_FAR_{i}'))
        new.append(_part(100000+i*50,f'NEW_FAR_{i}'))
    calls=[]
    def native(left,right,tolerance,**kw):
        calls.append((left.name,right.name))
        if len(calls)<=6:
            raise native_guard.NativeGeometryFailure('independent OCC error')
        return True
    monkeypatch.setattr(comparator,'guarded_world_equivalent',native)
    monkeypatch.setattr(comparator,'guarded_world_reexport',native)
    result=comparator.compare(old,new,revision_only=True,exact_serialization=False)
    assert len(calls)>=7, calls
    assert any(r.a_index==6 and r.b_index==6 and
               r.status in ('SAME','RENAMED') for r in result),result
    assert not any(r.a_index in range(6) and
                   r.status in ('SAME','RENAMED') for r in result)


def test_coincident_search_reuses_distances_and_exact_placements(monkeypatch):
    """Every candidate retains its position in a dense, tied neighbourhood."""
    from collections import Counter
    from dsac29.fingerprint_priority import FingerprintPriority

    part=_part(0,'fixture')
    calls=Counter()
    def observe(name):
        original=getattr(comparator,name)
        def counted(*args,**kw):
            calls[name]+=1
            return original(*args,**kw)
        monkeypatch.setattr(comparator,name,counted)
    for operation in ('_location_matrix','candidate','dist'):
        observe(operation)
    rank=FingerprintPriority.world_ties
    def tied(self,source,ordered,targets,tolerance,distances=None):
        assert distances is not None
        assert set(distances)==set(ordered)
        assert all(distances[j]==0 for j in ordered)
        calls['rank']+=1
        return rank(self,source,ordered,targets,tolerance,distances)
    monkeypatch.setattr(FingerprintPriority,'world_ties',tied)
    count=20
    rows=comparator.compare([part]*count,[part]*count,revision_only=True,exact_serialization=True)
    assert [(r.a_index,r.b_index,r.status) for r in rows]==[(i,i,'SAME') for i in range(count)]
    assert calls['rank']==count-1
    assert calls['dist']==count*(count+1)//2
    assert calls['_location_matrix']<=1
    assert calls['candidate']==0


def test_revision_motion_checks_numeric_descriptors_once_per_pair(monkeypatch):
    """A loose area hit with changed moments must still use the isolated path."""
    from dataclasses import replace

    left = _part(0, 'old')
    right = [_part(1000 + i * 30, f'pin{i:03}') for i in range(80)]
    right[61] = replace(right[61], eigenvalues=right[61].eigenvalues * 1.1)
    calls, direct, isolated = [], [], []
    numeric = comparator.candidate

    def checked(a, b, tol):
        calls.append(b.name)
        return numeric(a, b, tol)

    def guarded(a, b, tol, **options):
        assert options['registered_reexport'] and options['timeout_s'] == 25
        isolated.append(b.name)
        return False, None, None

    monkeypatch.setattr(comparator, 'candidate', checked)
    monkeypatch.setattr(comparator, 'equivalent_rigid',
                        lambda a, b, tol: (direct.append(b.name) or (False, None, None)))
    monkeypatch.setattr(native_guard, 'guarded_rigid', guarded)
    rows = comparator.compare([left], right, revision_only=True)
    assert isolated == [right[61].name]
    assert len(direct) == 79 and right[61].name not in direct
    assert sum(r.status == 'ADDED' for r in rows) == 80
    assert sum(r.status == 'REMOVED' for r in rows) == 1
    assert sorted(calls) == sorted(p.name for p in right)
