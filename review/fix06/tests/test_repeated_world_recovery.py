from collections import Counter
from dataclasses import replace
import numpy as np
import pytest
from dsac29 import native_guard
from dsac29.compare import compare
from dsac29.alignment import _relocate
from dsac29.repeated_world_recovery import RepeatedWorldRecovery
from test_repeated_revision_policy import parts


def test_fixed_frame_recovery_preserves_relative_placement_and_inputs(monkeypatch):
    a=parts(count=3,shift=2000);b=parts(count=3,shift=2000.04)
    before=[p.center.copy() for p in a+b]
    calls=[]
    def prove(left,right,tol,**kw):
        calls.append(kw)
        assert np.allclose(right.center-left.center,b[0].center-a[0].center)
        assert np.linalg.norm((left.center+right.center)*.5)<1e-8
        return False
    monkeypatch.setattr(native_guard,'guarded_registered_world',prove)
    recovery=RepeatedWorldRecovery(a,b,[0]*3,[1]*3,.01)
    assert recovery.recover(0,0,'timeout') is False
    assert recovery.recover(1,1,'timeout') is None
    assert recovery.recover(0,2,'timeout') is None
    assert calls==[{'timeout_s':75.0}]
    assert all(np.array_equal(p.center,c) for p,c in zip(a+b,before))


@pytest.mark.parametrize('verdict',[True,False,None])
def test_world_timeout_recovers_repeats_only_with_complete_native_proof(monkeypatch,verdict):
    import dsac29.compare as engine
    a=parts(count=120,shift=2000);b=parts(count=120,shift=2000)
    b[-1]=_relocate(b[-1],np.eye(3),np.array([1000.,0.,0.]))
    calls=[]
    def timeout(*args,**kw):raise native_guard.NativeGeometryFailure('timeout original world')
    def recovery(left,right,tol,**kw):
        calls.append(1)
        if verdict is None:raise native_guard.NativeGeometryFailure('timeout recovery')
        return verdict
    monkeypatch.setattr(engine,'guarded_world_equivalent',timeout)
    monkeypatch.setattr(engine,'guarded_world_reexport',timeout)
    monkeypatch.setattr(engine,'guarded_registered_world',timeout)
    monkeypatch.setattr(native_guard,'guarded_registered_world',recovery)
    rows=compare(a,b,revision_only=True,exact_serialization=False)
    expected=({'SAME':119,'REMOVED':1,'ADDED':1} if verdict is True
              else {'UNCERTAIN':238,'REMOVED':1,'ADDED':1})
    assert Counter(r.status for r in rows)==expected
    assert len(calls)==1


def test_unique_and_non_timeout_pairs_do_not_launch_recovery(monkeypatch):
    a=parts(count=2);b=parts(count=2)
    def forbidden(*args,**kw):raise AssertionError('No recovery warranted')
    monkeypatch.setattr(native_guard,'guarded_registered_world',forbidden)
    assert RepeatedWorldRecovery(a,b,[0,1],[2,3],.01).recover(0,0,'timeout') is None
    assert RepeatedWorldRecovery(a,b,[0,0],[1,1],.01).recover(0,0,'invalid topology') is None


def test_real_analytic_and_nurbs_pair_keeps_local_motion_visible():
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
    from dsac29.geometry import describe
    shape=BRepPrimAPI_MakeBox(20.,10.,7.).Shape()
    other=BRepBuilderAPI_NurbsConvert(shape,True).Shape()
    a=[_relocate(describe(shape,'old','old'),np.eye(3),np.array([2000.+100*i,3000.,410.])) for i in range(2)]
    b=[_relocate(describe(other,'new','new'),np.eye(3),np.array([2000.+100*i,3000.,410.])) for i in range(2)]
    recovery=RepeatedWorldRecovery(a,b,[0,0],[1,1],.01)
    assert recovery.recover(0,0,'timeout') is True
    moved=[_relocate(p,np.eye(3),np.array([0.,.2,0.])) for p in b]
    recovery=RepeatedWorldRecovery(a,moved,[0,0],[1,1],.01)
    assert recovery.recover(0,0,'timeout') is not True



@pytest.mark.parametrize("alternate_proves", [False, True])
def test_exhausted_solid_difference_has_one_alternate_copy(monkeypatch, alternate_proves):
    import dsac29.compare as engine
    a=parts(count=120,shift=2000);b=parts(count=120,shift=2000)
    b[-1]=_relocate(b[-1],np.eye(3),np.array([1000.,0.,0.]))
    calls=[]
    def timeout(*args,**kw):
        calls.append(kw.get('operation', 'common'))
        raise native_guard.NativeGeometryFailure(
            'Timeout odizolowanej weryfikacji STEP; etap: validated_solid_symmetric_difference')
    def alternative(left,right,tolerance,**kw):
        calls.append(kw['operation'])
        # A partition that needs 60 seconds would be killed by the old
        # deadline even though it can settle the whole stationary family.
        assert kw['timeout_s']==120.
        assert kw['operation']=='world_fixed_partition'
        assert np.allclose(left.center+right.center,0.)
        return alternate_proves
    monkeypatch.setattr(engine,'guarded_world_equivalent',timeout)
    monkeypatch.setattr(engine,'guarded_world_reexport',timeout)
    monkeypatch.setattr(engine,'guarded_registered_world',timeout)
    monkeypatch.setattr(native_guard,'guarded_world_reexport',alternative)
    monkeypatch.setattr(native_guard,'guarded_rigid',lambda *args,**kw:(False,None,None))
    rows=compare(a,b,revision_only=True,exact_serialization=False)
    expected={'SAME':119} if alternate_proves else {'UNCERTAIN':238}
    assert Counter(r.status for r in rows)==dict(expected,REMOVED=1,ADDED=1)
    assert calls == ['world_family_boundary', 'common', 'world_fixed_partition']


def test_failed_relative_pose_does_not_block_an_independent_pose(monkeypatch):
    import dsac29.compare as engine
    a=parts(count=120,shift=2000);b=parts(count=120,shift=2000)
    b[1]=_relocate(b[1],np.eye(3),np.array([.1,0.,0.]))
    calls=[]
    def proof(left,right,*args,**kw):
        calls.append(float(right.center[0]-left.center[0]))
        if abs(calls[-1])<.01:
            raise native_guard.NativeGeometryFailure('Timeout; etap: validated_solid_symmetric_difference')
        return False
    monkeypatch.setattr(engine,'guarded_world_equivalent',proof)
    monkeypatch.setattr(engine,'guarded_world_reexport',proof)
    monkeypatch.setattr(native_guard,'guarded_world_reexport',proof)
    monkeypatch.setattr(native_guard,'guarded_rigid',lambda *args,**kw:(False,None,None))
    rows=compare(a,b,revision_only=True,exact_serialization=False)
    assert any(abs(x-.1)<1e-6 for x in calls)
    assert not any(r.status in ('SAME','RENAMED') for r in rows)


@pytest.mark.parametrize('first_times_out', [False, True])
def test_baked_partition_gets_own_budget_and_preserves_alerts(monkeypatch, first_times_out):
    a = parts(count=16)
    b = parts(count=16)
    calls = []

    def verify(left, right, tolerance, *, operation, timeout_s, proof_stages_out):
        calls.append((operation, timeout_s))
        assert np.allclose(left.center, right.center)
        proof_stages_out.append('fixed_partition_intersections')
        if operation == 'world_fixed_partition' and first_times_out:
            raise native_guard.NativeGeometryFailure('Timeout odizolowanej weryfikacji STEP')
        level = 'warning' if operation == 'world_fixed_partition' else 'error'
        code = ('BOPAlgo_AlertBadPositioning' if level == 'warning'
                else 'BOPAlgo_AlertIntersectionOfPairOfShapesFailed')
        proof_stages_out.extend((f'fixed_partition_{level} {code}',
                                 'fixed_partition_unverified_intersections'))
        return False

    monkeypatch.setattr(native_guard, 'guarded_world_reexport', verify)
    policy = RepeatedWorldRecovery(a, b, [0]*16, [1]*16, .01)
    with pytest.raises(native_guard.NativeGeometryFailure) as failure:
        policy.verify_alternative(0, 0)
    assert calls == [('world_fixed_partition', 120.), ('world_fixed_partition_baked', 120.)]
    assert 'BOPAlgo_AlertIntersectionOfPairOfShapesFailed' in str(failure.value)
    first_diagnostic = 'Timeout' if first_times_out else 'BOPAlgo_AlertBadPositioning'
    assert first_diagnostic in str(failure.value)


@pytest.mark.parametrize('rotation,translation,expected',[
    (np.eye(3),np.zeros(3),True),
    (np.eye(3),np.array([0.,.04,0.]),False),
    (np.diag([-1.,-1.,1.]),np.zeros(3),False),
])
def test_representative_rigid_witness_requires_original_pose(monkeypatch,rotation,translation,expected):
    a=parts(count=3); b=parts(count=3)
    calls=[]
    def witness(*args,**kw):
        calls.append(1)
        if kw.get("repeated_cells"):
            return False,None,None
        return True,rotation,translation
    monkeypatch.setattr(native_guard,'guarded_rigid',witness)
    policy=RepeatedWorldRecovery(a,b,[0]*3,[1]*3,.01)
    assert policy.recover(0,0,'Timeout original_equivalent_world') is expected
    assert policy.recover(1,1,'Timeout original_equivalent_world') is None
    assert len(calls)==2

def test_real_rigid_witness_for_stationary_repeated_boxes():
    a=parts(count=3); b=parts(count=3,separate=True)
    policy=RepeatedWorldRecovery(a,b,[0]*3,[1]*3,.01)
    assert policy.recover(0,0,'Timeout original_equivalent_world') is True


def test_shared_material_cells_at_fixed_pose():
    from dsac29.shared_cells import same_material_cells
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
    from OCP.gp import gp_Pnt
    old=BRepPrimAPI_MakeBox(20.,10.,7.).Shape()
    assert same_material_cells(old,BRepBuilderAPI_NurbsConvert(old,True).Shape(),.01)
    for new in [BRepPrimAPI_MakeBox(gp_Pnt(.04,0,0),20.,10.,7.).Shape(),
                BRepPrimAPI_MakeBox(10.,20.,7.).Shape(),
                BRepPrimAPI_MakeBox(20.,10.,6.9).Shape()]:
        assert not same_material_cells(old,new,.01)


def test_fixed_cells_timeout_leaves_time_for_rigid_witness(monkeypatch):
    a,b=parts(count=3),parts(count=3)
    calls=[]
    def witness(*args,**kw):
        calls.append(kw)
        if kw.get('repeated_cells'):
            raise native_guard.NativeGeometryFailure('timeout')
        return True,np.eye(3),np.zeros(3)
    monkeypatch.setattr(native_guard,'guarded_rigid',witness)
    policy=RepeatedWorldRecovery(a,b,[0]*3,[1]*3,.01)
    assert policy.recover(0,0,'Timeout original_equivalent_world')
    assert len(calls)==2 and calls[0]['timeout_s']==45.
    assert calls[1]['timeout_s'] == 75.


def test_rigid_motion_shares_shape_proof_without_confirming_pose(monkeypatch):
    from dsac29.geometry_registry import GeometryRegistry
    a,b=parts(count=3),parts(count=3,separate=True)
    registry=GeometryRegistry()
    monkeypatch.setattr(native_guard,'guarded_rigid',
                        lambda *args,**kw:(not kw.get("repeated_cells"),np.eye(3),np.array([1.,0.,0.])))
    policy=RepeatedWorldRecovery(a,b,[0]*3,[1]*3,.01,registry)
    assert policy.recover(0,0,'Timeout original_equivalent_world') is False
    assert registry.has_rigid_proof(a[0],b[0],.01)


def test_cells_worker_proves_only_fixed_placement():
    a,b=parts(count=2),parts(count=2,separate=True)
    assert native_guard.guarded_rigid(a[0],b[0],.01,repeated_cells=True)[0]
    moved=_relocate(b[0],np.eye(3),np.array([.2,0.,0.]))
    assert not native_guard.guarded_rigid(a[0],moved,.01,repeated_cells=True)[0]


def test_successful_fixed_cells_skips_rigid_search_and_preserves_missing_copy(monkeypatch):
    import dsac29.compare as engine
    a=parts(count=54,shift=2000)
    from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from dsac29.geometry import describe
    new=describe(BRepBuilderAPI_NurbsConvert(BRepPrimAPI_MakeBox(20,10,7).Shape(),True).Shape(),'new','new')
    b=[replace(_relocate(new,np.eye(3),part.center-new.center),name=part.name) for part in a]
    b[-1]=_relocate(b[-1],np.eye(3),np.array([1000.,0.,0.]))
    # Use the isolated verification path of a large assembly.
    others=parts(width=15,count=26,shift=50000)
    a.extend(others)
    b.extend(others)
    def timeout(*args,**kw):
        raise native_guard.NativeGeometryFailure('Timeout validated_solid_symmetric_difference')
    for name in ('guarded_world_equivalent','guarded_world_reexport','guarded_registered_world'):
        monkeypatch.setattr(engine,name,timeout)
    original=native_guard.guarded_rigid
    calls=[]
    def fixed(*args,**kw):
        assert kw.get('repeated_cells')
        calls.append(1)
        return original(*args,**kw)
    monkeypatch.setattr(native_guard,'guarded_rigid',fixed)
    rows=compare(a,b,revision_only=True,exact_serialization=False)
    assert Counter(r.status for r in rows)=={'SAME':79,'REMOVED':1,'ADDED':1}
    assert {r.a_index for r in rows if r.status=='REMOVED'}=={53}
    assert {r.b_index for r in rows if r.status=='ADDED'}=={53}
    assert len(calls)==1


def test_fixed_partition_worker_accepts_reexport_and_rejects_changes():
    from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from dsac29.geometry import describe

    box=BRepPrimAPI_MakeBox(20.,10.,7.).Shape()
    a=describe(box,'old','old')
    b=describe(BRepBuilderAPI_NurbsConvert(box,True).Shape(),'new','new')
    kw={'operation':'world_fixed_partition','timeout_s':30.}
    assert native_guard.guarded_world_reexport(a,b,.01,**kw)
    stages = []
    assert native_guard.guarded_world_reexport(a,b,.01,operation='world_fixed_partition_baked',
                                              timeout_s=30.,proof_stages_out=stages)
    assert 'fixed_partition_retry_baked' in stages and stages[-1]=='fixed_partition_proven'
    moved=_relocate(b,np.eye(3),np.array([.04,0.,0.]))
    assert not native_guard.guarded_world_reexport(a,moved,.01,**kw)
    modified=describe(BRepPrimAPI_MakeBox(20.,10.,6.9).Shape(),'modified','modified')
    assert not native_guard.guarded_world_reexport(a,modified,.01,**kw)


def test_fixed_partition_rechecks_inflated_tolerances_without_changing_source():
    from OCP.BRep import BRep_Builder, BRep_Tool
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.ShapeFix import ShapeFix_ShapeTolerance
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from dsac29.brep_safety import is_valid, topology_tolerances
    from dsac29.fixed_pose_partition import same_partition

    left = BRepPrimAPI_MakeBox(20., 10., 7.).Shape()
    right = BRepPrimAPI_MakeBox(20., 10., 7.).Shape()
    ShapeFix_ShapeTolerance().SetTolerance(right, .1, TopAbs_VERTEX)
    original_tolerances = topology_tolerances(right)
    phases = []
    assert same_partition(left, right, .01, phases.append)
    assert 'fixed_partition_tightened_source_valid' in phases
    assert topology_tolerances(right) == original_tolerances

    # A geometric inconsistency accepted at 0.1 mm must fail the same check.
    vertex = TopoDS.Vertex_s(TopExp_Explorer(right, TopAbs_VERTEX).Current())
    point = BRep_Tool.Pnt_s(vertex)
    point.SetX(point.X() + .04)
    BRep_Builder().UpdateVertex(vertex, point, .1)
    assert is_valid(right)
    phases.clear()
    assert not same_partition(left, right, .01, phases.append)
    assert phases[-1] == 'fixed_partition_tightened_source_unverified'
    assert 'fixed_partition_intersections' not in phases
    assert topology_tolerances(right) == original_tolerances


def test_stationary_family_recovered_within_near_limit_step_tolerance(monkeypatch):
    from OCP.BRep import BRep_Builder, BRep_Tool
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from dsac29 import compare as engine
    from dsac29.geometry import describe

    # The imported vertex really needs more than 0.0099 mm of its declared
    # tolerance. The fixed 0.0001 mm Boolean allowance used to reject it.
    shape = BRepPrimAPI_MakeBox(20., 10., 7.).Shape()
    vertex = TopoDS.Vertex_s(TopExp_Explorer(shape, TopAbs_VERTEX).Current())
    point = BRep_Tool.Pnt_s(vertex)
    point.SetX(point.X() + .00994)
    BRep_Builder().UpdateVertex(vertex, point, .00996796692)
    assert BRepCheck_Analyzer(shape, True, False, True).IsValid()

    a = parts(count=54, shift=2000)
    definition = describe(shape, 'new', 'new')
    b = [replace(_relocate(definition, np.eye(3), part.center-definition.center),
                 name=part.name) for part in a]
    b[-1] = _relocate(b[-1], np.eye(3), np.array([1000., 0., 0.]))
    others = parts(width=15, count=26, shift=50000)
    a.extend(others)
    b.extend(others)

    def timeout(*args, **kwargs):
        raise native_guard.NativeGeometryFailure('Timeout validated_solid_symmetric_difference')

    for name in ('guarded_world_equivalent', 'guarded_world_reexport', 'guarded_registered_world'):
        monkeypatch.setattr(engine, name, timeout)
    monkeypatch.setattr(native_guard, 'guarded_rigid', lambda *args, **kwargs: (False, None, None))
    original = native_guard.guarded_world_reexport
    completed = []

    def verify(left, right, tolerance, **kwargs):
        match = original(left, right, tolerance, **kwargs)
        completed.append((kwargs['operation'], match))
        return match

    monkeypatch.setattr(native_guard, 'guarded_world_reexport', verify)
    rows = compare(a, b, revision_only=True, exact_serialization=False)
    assert completed == [('world_fixed_partition', True)]
    assert {r.a_index for r in rows if r.status == 'SAME'} == set(range(80)) - {53}
    assert {r.a_index for r in rows if r.status == 'REMOVED'} == {53}
    assert {r.b_index for r in rows if r.status == 'ADDED'} == {53}


def test_small_repeat_family_keeps_short_partition_deadline(monkeypatch):
    a = parts(count=8)
    b = parts(count=8)
    calls = []
    def verify(left, right, tolerance, **kwargs):
        calls.append(kwargs['timeout_s'])
        return True
    monkeypatch.setattr(native_guard, 'guarded_world_reexport', verify)
    policy = RepeatedWorldRecovery(a, b, [0]*8, [1]*8, .01)
    assert policy.verify_alternative(0, 0)
    assert calls == [30.]


@pytest.mark.parametrize('local_shift,expected', [(0., True), (.2, False)])
def test_fixed_partition_retries_a_native_warning_at_same_pose(monkeypatch, local_shift, expected):
    from types import SimpleNamespace

    from OCP.Message import Message_Warning
    from dsac29 import fixed_pose_partition as partition
    from dsac29.geometry import _precise_world_bounds

    a = parts(count=1, shift=2000)[0]
    b = parts(count=1, shift=2000+local_shift, separate=True)[0]
    native_filler = partition.BOPAlgo_PaveFiller
    run_intersections = partition._intersections
    calls = []

    class WarningFiller:
        def __init__(self):
            self.options = native_filler()

        def __getattr__(self, name):
            return getattr(self.options, name)

        def Perform(self):
            pass

        def HasWarnings(self):
            return True

        def GetReport(self):
            alert = SimpleNamespace(GetMessageKey=lambda: 'BOPAlgo_AlertBadPositioning')
            return SimpleNamespace(GetAlerts=lambda level: [alert] if level == Message_Warning else [])

    def intersections(left, right, fuzzy, progress, *, parallel):
        calls.append((parallel, fuzzy))
        if not parallel:
            assert left.Location().IsIdentity() and right.Location().IsIdentity()
            np.testing.assert_allclose(_precise_world_bounds(left), _precise_world_bounds(a.shape))
            np.testing.assert_allclose(_precise_world_bounds(right), _precise_world_bounds(b.shape))
        return run_intersections(left, right, fuzzy, progress, parallel=parallel)

    fillers = iter((WarningFiller(), native_filler()))
    monkeypatch.setattr(partition, 'BOPAlgo_PaveFiller', lambda: next(fillers))
    monkeypatch.setattr(partition, '_intersections', intersections)
    phases = []
    assert not partition.same_partition(a.shape, b.shape, .01, phases.append)
    assert partition.same_partition(a.shape, b.shape, .01, phases.append, baked=True) is expected
    assert calls == [(True, .0001), (False, .0001)]
    assert 'fixed_partition_warning BOPAlgo_AlertBadPositioning' in phases
    assert not a.shape.Location().IsIdentity()


@pytest.mark.parametrize('loose_vertex', [False, True])
def test_inventory_reports_all_blocking_faces_and_keeps_partial_matches_out_of_same(tmp_path,monkeypatch,loose_vertex):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from dsac29.geometry import describe
    from dsac29 import trace_r22
    a=describe(BRepPrimAPI_MakeBox(20.,10.,7.).Shape(),'old','old')
    # Two displaced sides prevent a complete 1:1 assignment.
    b=describe(BRepBuilderAPI_NurbsConvert(BRepPrimAPI_MakeBox(20.2,10.2,7.).Shape(),True).Shape(),'new','new')
    if loose_vertex:
        from OCP.BRep import BRep_Builder
        from OCP.TopAbs import TopAbs_VERTEX
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
        vertex = TopoDS.Vertex_s(TopExp_Explorer(a.shape, TopAbs_VERTEX).Current())
        BRep_Builder().UpdateVertex(vertex, .4)
    monkeypatch.setattr(trace_r22,'_path',tmp_path/'stages.jsonl')
    stages=[]
    def verify():
        return native_guard.guarded_world_reexport(a,b,.01,operation='world_family_reexport',
            timeout_s=30,allow_solid_set_proof=True,proof_stages_out=stages)
    if loose_vertex:
        with pytest.raises(native_guard.NativeGeometryFailure, match='po pełnym przeglądzie ścian'):
            verify()
    else:
        assert not verify()
    txt=(tmp_path/'DIAGNOSTYKA_SCIAN.txt').read_text(encoding='utf-8')
    assert 'old / new' in txt and 'Ściany A=6, B=6' in txt
    assert txt.count('Nierozstrzygnięta A[')>=2 and 'Zakończono przegląd' in txt
    assert 'family_inventory_unresolved' in stages
    assert ('boundary_separation_proven' in txt) == (not loose_vertex)
    assert stages.count('validated_solid_symmetric_difference') == 1
    assert 'solid_symmetric_difference_unproven' in stages


def test_repeated_torus_with_different_step_seam_proves_stationary_copies_once(monkeypatch):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeTorus
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from dsac29 import compare as engine
    from dsac29.geometry import describe
    from dsac29.revision_rules import classify_revisions

    # Moving the parametric seam changes the boundary correspondence of this
    # mixed STEP representation while preserving exactly the same material.
    source = BRepPrimAPI_MakeTorus(8.25, 1.).Shape()
    axes = gp_Ax2(gp_Pnt(), gp_Dir(0, 0, 1), gp_Dir(0, 1, 0))
    target = BRepBuilderAPI_NurbsConvert(BRepPrimAPI_MakeTorus(axes, 8.25, 1.).Shape(), True).Shape()

    def occurrences(shape, name, positions):
        part = describe(shape, name, name)
        return [_relocate(part, np.eye(3), np.array([130. + 30.*i, 280., 524.])) for i in positions]

    old = occurrences(source, '03143777', range(85))
    new = occurrences(target, 'C03143777', [*range(50), *range(100, 193)])
    stages = []

    def verify(*args, **kwargs):
        return native_guard.guarded_world_reexport(*args, **kwargs, proof_stages_out=stages)

    monkeypatch.setattr(engine, 'guarded_world_reexport', verify)
    rows = classify_revisions(old, new, compare(old, new, revision_only=True, registered_frame=True),
                              geometry_first=True)

    assert stages.count('family_inventory_unresolved') == 1
    assert stages.count('validated_solid_symmetric_difference') == 1
    assert stages.count('solid_symmetric_difference_proven') == 1
    assert {(r.a_index, r.b_index) for r in rows if r.status == 'SAME'} == {(i, i) for i in range(50)}
    assert Counter(r.status for r in rows) == {'SAME': 50, 'REMOVED': 35, 'ADDED': 93}


@pytest.mark.parametrize('phase',['family_inventory_started','family_inventory_unresolved'])
def test_rejected_inventory_uses_one_partition_per_family(monkeypatch,phase):
    a,b=parts(count=5),parts(count=5)
    policy=RepeatedWorldRecovery(a,b,[0]*5,[1]*5,.01)
    assert policy.first_inventory(0,0) and not policy.first_inventory(1,1)
    error=native_guard.NativeGeometryFailure('incomplete')
    error.proof_stages=[phase]
    calls=[]
    def partition(*args, operation,proof_stages_out,**kwargs):
        calls.append(operation)
        proof_stages_out.extend(('fixed_partition_warning BOPAlgo_AlertIntersectionOfPairOfShapesFailed',
                                 'fixed_partition_unverified_intersections'))
        return False
    monkeypatch.setattr(native_guard,'guarded_world_reexport',partition)
    assert policy.recover(0,0,error) is None
    assert policy.recover(1,1,error) is None
    assert calls==['world_fixed_partition']


@pytest.mark.parametrize(('count', 'moved'), [(8, False), (8, True), (50, True)])
def test_original_frame_proves_repeats_before_common(monkeypatch, count, moved):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from dsac29 import compare as engine
    from dsac29.geometry import describe

    # Different local coordinate systems and face order, identical world solid.
    axes = gp_Ax2(gp_Pnt(20, 10, 0), gp_Dir(0, 0, 1), gp_Dir(-1, 0, 0))
    left = describe(BRepPrimAPI_MakeBox(20, 10, 7).Shape(), '10872676.1.1', 'old')
    right = describe(BRepPrimAPI_MakeBox(axes, 20, 10, 7).Shape(), '10872676.1.1', 'new')

    def copies(part, positions):
        return [_relocate(part, np.eye(3), np.array([80.*i, 250., 900.])) for i in positions]

    stationary = count - int(moved)
    positions = list(range(stationary)) + ([count + 10] if moved else [])
    old = copies(left, range(count))
    new = copies(right, reversed(positions))
    others = parts(width=15, count=80-count, shift=50000)
    stages = []
    def boundary(a, b, tolerance, **kw):
        assert kw['operation'] == 'world_family_boundary'
        return native_guard.guarded_world_reexport(a, b, tolerance, proof_stages_out=stages, **kw)

    def common(*args, **kwargs):
        pytest.fail('Common ran before the stationary family boundary was reused')

    monkeypatch.setattr(engine, 'guarded_world_reexport', boundary)
    monkeypatch.setattr(engine, 'guarded_world_equivalent', common)
    rows = compare(old + others, new + others, revision_only=True, exact_serialization=True)
    assert stages.count('load_brep') == 1
    assert 'validated_solid_symmetric_difference' not in stages
    assert {(r.a_index, r.b_index) for r in rows if r.status == 'SAME' and r.a_index < count} == {
        (i, count-1-i) for i in range(stationary)}
    expected = {'SAME': stationary + len(others)}
    if moved:
        expected.update(REMOVED=1, ADDED=1)
    assert Counter(r.status for r in rows) == expected


@pytest.mark.parametrize('timeout', [False, True])
def test_inconclusive_original_family_boundary_keeps_common(monkeypatch, timeout):
    from dsac29 import compare as engine
    old, new = parts(count=80), parts(count=80)
    calls = []
    def boundary(*args, **kwargs):
        calls.append(kwargs['operation'])
        if timeout:
            raise native_guard.NativeGeometryFailure('Timeout')
        return False
    def common(*args, **kwargs):
        calls.append('common')
        return True
    monkeypatch.setattr(engine, 'guarded_world_reexport', boundary)
    monkeypatch.setattr(engine, 'guarded_world_equivalent', common)
    rows = compare(old, new, revision_only=True)
    assert calls == ['world_family_boundary', 'common']
    assert Counter(r.status for r in rows) == {'SAME': 80}


def test_boundary_probe_rejects_relocated_hole_with_equal_volume():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from dsac29.geometry import describe

    stock = BRepPrimAPI_MakeBox(20., 10., 7.).Shape()
    def drilled(x):
        axis = gp_Ax2(gp_Pnt(x, 5., -1.), gp_Dir(0, 0, 1))
        hole = BRepPrimAPI_MakeCylinder(axis, 1., 9.).Shape()
        return describe(BRepAlgoAPI_Cut(stock, hole).Shape(), 'part', 'part')

    a, b = drilled(8.), drilled(9.)
    assert a.volume == pytest.approx(b.volume)
    assert not native_guard.guarded_world_reexport(a, b, .01, operation='world_family_boundary')


def test_registered_family_with_six_rotated_occurrences(tmp_path, monkeypatch):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from dsac29 import trace_r22
    from dsac29.geometry import describe
    from dsac29.revision_rules import classify_revisions

    box = BRepPrimAPI_MakeBox(gp_Pnt(-10., -5., -3.), 20., 10., 6.).Shape()
    old_part = describe(box, '03143777', 'old')
    new_part = describe(BRepBuilderAPI_NurbsConvert(box, True).Shape(), 'C03143777', 'new')
    turned = _relocate(new_part, np.array([[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]]), np.zeros(3))

    def place(part, i):
        return _relocate(part, np.eye(3), np.array([100.*i, 280., 410.]))

    old = [place(old_part, i) for i in range(85)]
    new = [place(turned if 50 <= i < 56 else new_part, i) for i in [*range(56), *range(100,187)]]
    monkeypatch.setattr(trace_r22, '_path', tmp_path/'stages.jsonl')
    rows = compare(old, new, revision_only=True, registered_frame=True,
                   certified_pairs=[(i,i) for i in range(50)])
    rows = classify_revisions(old, new, rows, geometry_first=True)
    assert Counter(r.status for r in rows) == {'SAME': 50, 'REMOVED': 35, 'ADDED': 93}
    assert {(r.a_index,r.b_index) for r in rows if r.status=='SAME'} == {(i,i) for i in range(50)}
    assert 'boundary_separation_proven' in (tmp_path/'DIAGNOSTYKA_SCIAN.txt').read_text(encoding='utf-8')


def test_boundary_witness_respects_geometric_and_stored_tolerance():
    from OCP.BRep import BRep_Builder
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt
    from dsac29.original_boundary import separated_vertex

    left = BRepPrimAPI_MakeBox(20., 10., 7.).Shape()
    near = BRepPrimAPI_MakeBox(gp_Pnt(.005, 0., 0.), 20., 10., 7.).Shape()
    far = BRepPrimAPI_MakeBox(gp_Pnt(.02, 0., 0.), 20., 10., 7.).Shape()
    assert separated_vertex(left, near, .01) is None
    assert separated_vertex(left, far, .01) is not None
    vertex = TopoDS.Vertex_s(TopExp_Explorer(far, TopAbs_VERTEX).Current())
    BRep_Builder().UpdateVertex(vertex, .03)
    assert separated_vertex(left, far, .01) is None
