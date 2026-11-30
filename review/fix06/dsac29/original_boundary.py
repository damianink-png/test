"""Prove exporter-independent surfaces while retaining ORIGINAL trimming wires."""
import numpy as np


def _surface_face(face):
    from OCP.BRep import BRep_Tool
    from OCP.BRepTools import BRepTools
    from OCP.Geom import Geom_RectangularTrimmedSurface
    from OCP.GeomConvert import GeomConvert
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace

    bounds=BRepTools.UVBounds_s(face)
    if not all(np.isfinite(v) for v in bounds):return None
    if bounds[0]>=bounds[1] or bounds[2]>=bounds[3]:return None
    # Convert the bounded underlying surface only. Never convert, sew,
    # repair or replace the original face's edges/pcurves.
    trimmed=Geom_RectangularTrimmedSurface(BRep_Tool.Surface_s(face),*bounds)
    spline=GeomConvert.SurfaceToBSplineSurface_s(trimmed)
    builder=BRepBuilderAPI_MakeFace(spline,1e-7)
    if not builder.IsDone():return None
    result=builder.Face();result.Orientation(face.Orientation())
    return result

class SurfaceCache:
    """Operation-local cache, keyed by exact shape, placement and orientation."""
    def __init__(self):self.entries={}
    def get(self,face):
        key=(hash(face),int(face.Orientation()))
        bucket=self.entries.setdefault(key,[])
        for saved,value in bucket:
            if face.IsEqual(saved):return value
        value=_surface_face(face)
        bucket.append((face,value))
        return value


def _planar_surface_equal(a, b, tolerance):
    """Prove an oriented graph over a plane without matching UV frames."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_BSplineSurface

    if any(int(face.Orientation()) not in (0, 1) for face in (a, b)):
        return False
    left, right = BRepAdaptor_Surface(a), BRepAdaptor_Surface(b)
    if left.GetType() != GeomAbs_Plane:
        a, b = b, a
        left, right = right, left
    if left.GetType() != GeomAbs_Plane:
        return False

    plane = left.Plane()
    axes = plane.Position()
    normal = np.cross(axes.XDirection().Coord(), axes.YDirection().Coord())
    if int(a.Orientation()) == 1:
        normal = -normal
    if right.GetType() == GeomAbs_Plane:
        us = (right.FirstUParameter(), right.LastUParameter())
        vs = (right.FirstVParameter(), right.LastVParameter())
        poles = np.array([[right.Value(u, v).Coord() for v in vs] for u in us])
    elif right.GetType() == GeomAbs_BSplineSurface:
        spline = right.BSpline()
        if ((spline.UDegree(), spline.VDegree(), spline.NbUPoles(), spline.NbVPoles()) != (1, 1, 2, 2)
                or spline.NbUKnots() != 2 or spline.NbVKnots() != 2
                or spline.IsUPeriodic() or spline.IsVPeriodic()
                or spline.IsURational() or spline.IsVRational()):
            return False
        poles = np.array([[spline.Pole(u, v).Coord() for v in (1, 2)] for u in (1, 2)])
    else:
        return False

    # A bilinear patch is inside the hull of its poles. Its projected
    # Jacobian is affine in UV, so strict agreement at all four corners
    # proves the projection is oriented and one-to-one over the whole patch.
    if not np.isfinite(poles).all() or np.max(np.abs((poles - plane.Location().Coord()) @ normal)) > tolerance:
        return False
    du = poles[1] - poles[0]
    dv = poles[:, 1] - poles[:, 0]
    if int(b.Orientation()) == 1:
        normal = -normal
    jacobian = np.cross(du[:, None, :], dv[None, :, :]) @ normal
    scale = np.linalg.norm(du, axis=1)[:, None] * np.linalg.norm(dv, axis=1)[None, :]
    return bool(np.all(jacobian > 1e-10 * scale))


def _shared_spline_carrier(a, b, tolerance):
    """Use an inferred carrier only after both original splines prove it."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.Geom import Geom_Plane, Geom_CylindricalSurface
    from OCP.GeomAbs import GeomAbs_BSplineSurface
    from OCP.GeomConvert import GeomConvert_SurfToAnaSurf
    from OCP.TopoDS import TopoDS
    from .cylindrical_boundary import equivalent as revolution_equal

    left, right = BRepAdaptor_Surface(a), BRepAdaptor_Surface(b)
    if any(s.GetType() != GeomAbs_BSplineSurface for s in (left, right)):
        return False
    spline = left.BSpline()
    if spline.NbUPoles()*spline.NbVPoles() > 4096:
        return False
    half = tolerance/2
    def candidates():
        from OCP.GC import GC_MakeCircle
        from OCP.gp import gp_Ax3
        u0, u1 = left.FirstUParameter(), left.LastUParameter()
        v0, v1 = left.FirstVParameter(), left.LastVParameter()
        yield GeomConvert_SurfToAnaSurf(spline).ConvertToAnalytical(half, u0, u1, v0, v1)
        # STEP can encode a cylinder as a general rational extrusion. Its
        # isocircles give a carrier proposal; only whole-patch bounds count.
        for varying_u in (True, False):
            points = [left.Value(u0+t*(u1-u0), (v0+v1)/2) if varying_u else
                      left.Value((u0+u1)/2, v0+t*(v1-v0)) for t in (0., 1/3, 2/3)]
            guess = GC_MakeCircle(*points)
            if guess.IsDone():
                circle = guess.Value().Circ()
                yield Geom_CylindricalSurface(gp_Ax3(circle.Position()), circle.Radius())

    for carrier in candidates():
        if isinstance(carrier, Geom_Plane):
            verify = _planar_surface_equal
        elif isinstance(carrier, Geom_CylindricalSurface):
            verify = revolution_equal
        else:
            continue
        builder = BRepBuilderAPI_MakeFace(carrier, 0., 1., 0., 1., 1e-7)
        if not builder.IsDone():
            continue
        reference = builder.Face()
        for oriented in (reference, TopoDS.Face_s(reference.Reversed())):
            if verify(oriented, a, half) and verify(oriented, b, half):
                return True
    return False


def surface_equal(a,b,tolerance,cache=None,diagnostic=None):
    from .cylindrical_boundary import equivalent as revolution_equal
    from .nurbs_orientation import oriented_surface_equal
    if not np.isfinite(tolerance) or tolerance<=0:return False
    try:
        if _planar_surface_equal(a, b, tolerance) or revolution_equal(a, b, tolerance, diagnostic):
            return True
    except Exception as exc:
        if diagnostic is not None:
            diagnostic['native_exception'] = f'{type(exc).__name__} {str(exc)[:100]}'
    try:
        convert=cache.get if cache is not None else _surface_face
        x,y=convert(a),convert(b)
        if x is not None and y is not None and oriented_surface_equal(x,y,tolerance):
            return True
    except Exception:
        pass
    try:
        return _shared_spline_carrier(a,b,tolerance)
    except Exception:
        return False


def equivalent(a,b,tolerance,progress=None):
    from types import SimpleNamespace
    from .brep_safety import is_valid
    from .step_reexport_tolerance import _faces
    from .parametric_identity import prove
    from .cylindrical_boundary import circular_edge_equal
    from OCP.TopAbs import TopAbs_SOLID,TopAbs_FACE,TopAbs_WIRE,TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from .parametric_identity import items
    from .same_domain import _count
    if not np.isfinite(tolerance) or tolerance<=0:raise ValueError('Invalid tolerance')
    if not all(is_valid(s) and _count(s,TopAbs_SOLID)==1 for s in (a,b)):return False
    report=progress or (lambda phase:None)
    inventory = getattr(report,'inventory',None)
    if inventory:
        report('family_inventory_started')
    report('original_boundary_surface_candidates')
    report('original_boundary_face_descriptors_A')
    fa=_faces(SimpleNamespace(shape=a))
    report('original_boundary_face_descriptors_B')
    fb=_faces(SimpleNamespace(shape=b))
    if inventory:
        inventory(f'Ściany A={len(fa)}, B={len(fb)}. Tolerancja {tolerance:g} mm.')
    if not fa or not fb or (len(fa)!=len(fb) and not inventory):return False
    centers=np.array([f[3] for f in fb]);boxes=np.array([f[4] for f in fb])
    faces_a=items(a,TopAbs_FACE,TopoDS.Face_s)
    faces_b=items(b,TopAbs_FACE,TopoDS.Face_s)
    cache=SurfaceCache()
    options=[]
    for index,f in enumerate(fa):
        dc=np.linalg.norm(centers-f[3],axis=1);db=np.max(np.abs(boxes-f[4]),axis=1)
        candidates=np.flatnonzero(np.minimum(dc,db)<=max(.03,3*tolerance))
        if not len(candidates) and not inventory:return False
        options.append(sorted(map(int,candidates),key=lambda j:min(dc[j],db[j])))
    from .boundary_work import verified_face_owner
    attempted=0
    first_rejections={}
    def check(i,j):
        nonlocal attempted
        attempted+=1
        if attempted==1 or attempted%16==0:
            report(f'original_boundary_face_{i+1}_of_{len(fa)}_candidate_{j+1}_attempt_{attempted}')
        stage='face_precheck'
        def cached_surface(left,right,tol):
            nonlocal stage
            stage='surface'
            matched=surface_equal(left,right,tol,cache,diagnostic)
            if matched:stage='trims'
            return matched
        diagnostic = {}
        if all('BSpline' in kind for kind in (fa[i][0],fb[j][0])):
            from .nurbs_orientation import native_polynomial_equal
            try:
                proven = native_polynomial_equal(faces_a[i],faces_b[j],.875*tolerance,diagnostic)
            except (RuntimeError,ValueError,ArithmeticError) as exc:
                diagnostic['native_exception'] = f'{type(exc).__name__} {str(exc)[:100]}'
                proven = False
            if proven:
                # Keep the total surface and trim displacement within tolerance.
                trim = min(tolerance/2, tolerance-diagnostic['certified'])
                if prove(faces_a[i],faces_b[j],{0:0},[fa[i]],2*trim,
                         strict_repair=False,allow_original_micro_degenerate=True,
                         surface_prover=lambda *_: True,edge_prover=circular_edge_equal):
                    return True
                diagnostic['trim_proof'] = 'rejected'
                if trim == tolerance/2:
                    # The fallback uses the same oriented wires and edge budget.
                    first_rejections.setdefault(i,{}).setdefault('trims',(i,j,diagnostic))
                    if inventory:
                        inventory(f'  A[{i+1}]/B[{j+1}] etap=trims {diagnostic}')
                    return False
        matched=prove(faces_a[i],faces_b[j],{0:0},[fa[i]],tolerance,
                      strict_repair=False,allow_original_micro_degenerate=True,
                      surface_prover=cached_surface,edge_prover=circular_edge_equal)
        if not matched:
            first_rejections.setdefault(i,{}).setdefault(stage,(i,j,diagnostic))
            if inventory:
                inventory(f'  A[{i+1}]/B[{j+1}] etap={stage} {diagnostic}')
        return matched
    verify = check
    if inventory:
        from time import perf_counter
        def verify(i,j):
            start = perf_counter()
            ok = check(i,j)
            inventory(f'A[{i+1}] {fa[i][0]} / B[{j+1}] {fb[j][0]} | '
                      f'{"powierzchnia i obrys zgodne" if ok else "brak potwierdzenia"} | '
                      f'{perf_counter()-start:.3f} s')
            return ok
    blocked = {}
    logged_unmatched = False
    def unmatched(root, visited):
        nonlocal logged_unmatched
        if inventory:
            inventory(f'Nierozstrzygnięta A[{root+1}] {fa[root][0]}, kandydaci={len(options[root])}')
        if not logged_unmatched:
            logged_unmatched = True
            report(f'original_boundary_unmatched A[{root+1}] candidates={len(options[root])} visited={len(visited)}')
        # A rejection elsewhere may already have been resolved by a different
        # partner. Report only failures from this unsuccessful augmenting path.
        for index in [root,*sorted(visited-{root})]:
            for stage,rejection in first_rejections.get(index,{}).items():
                blocked.setdefault(stage,rejection)
    owner=verified_face_owner(options,verify,unmatched,scan_all=bool(inventory))
    if inventory:
        unmatched_b = [j+1 for j in range(len(fb)) if j not in owner]
        inventory(f'Zakończono przegląd. Przypisano 1:1 {len(owner)}. Ściany B bez pary: {unmatched_b}')
    if owner is None or len(owner)!=len(fa) or len(owner)!=len(fb):
        if inventory:
            report.inventory_unresolved = True
            report('family_inventory_unresolved')
        for stage,(i,j,diagnostic) in blocked.items():
            detail = ''
            if 'BSpline' in fa[i][0] and 'BSpline' in fb[j][0]:
                from OCP.BRepAdaptor import BRepAdaptor_Surface
                for label, face in (('A', faces_a[i]), ('B', faces_b[j])):
                    adaptor = BRepAdaptor_Surface(face)
                    spline = adaptor.BSpline()
                    bounds = (adaptor.FirstUParameter(),adaptor.LastUParameter(),
                              adaptor.FirstVParameter(),adaptor.LastVParameter())
                    detail += (f' {label}: degree={spline.UDegree()}x{spline.VDegree()}'
                               f' poles={spline.NbUPoles()}x{spline.NbVPoles()}'
                               f' knots={spline.NbUKnots()}x{spline.NbVKnots()}'
                               f' periodic={int(spline.IsUPeriodic())},{int(spline.IsVPeriodic())}'
                               f' rational={int(spline.IsURational())},{int(spline.IsVRational())}'
                               f' orientation={int(face.Orientation())}'
                               f' uv={tuple(float(v) for v in bounds)} support={spline.Bounds()}')
            if stage == 'trims' or 'trim_proof' in diagnostic:
                from collections import Counter
                from OCP.BRep import BRep_Tool
                from OCP.BRepAdaptor import BRepAdaptor_Curve
                for label,face in (('A',faces_a[i]),('B',faces_b[j])):
                    wires = items(face,TopAbs_WIRE,TopoDS.Wire_s)
                    edges = items(face,TopAbs_EDGE,TopoDS.Edge_s)
                    kinds = Counter()
                    for edge in edges:
                        try:
                            kind = ('point' if BRep_Tool.Degenerated_s(edge) else
                                    str(BRepAdaptor_Curve(edge).GetType()).split('.')[-1])
                        except RuntimeError:
                            kind = 'unreadable_curve'
                        kinds[kind] += 1
                    detail += (f' {label}_wires={len(wires)} edges={dict(kinds)}'
                               f' closed={sum(BRep_Tool.IsClosed_s(e) for e in edges)}')
            for key in ('reason','radius_mm','minor_radius_mm','tol_mm','degree','knots','trim','support','orientations','patch',
                        'squared_radius_ratio_hull','probe_radial_error_mm','probe_tube_error_mm','jacobian_hull','A','B','native_exception','span_layout','max_overhang_spans','corner_gap_mm','trimmed_patch_mm','cell_budget','certified','trim_proof'):
                if key in diagnostic:
                    detail += f' {key}={diagnostic[key]}'
            if 'bound' in diagnostic:
                detail += (f" native_hull_mm={diagnostic['poles']:.8g}"
                           f" trim_box_bound_mm={diagnostic['trim']:.8g}")
            report(f'original_boundary_candidate_rejected_{stage} A[{i+1}] {fa[i][0]} / B[{j+1}] {fb[j][0]}{detail}')
        return False
    # Matching uses only fully verified face/wire pairs. A greedy geometric
    # choice cannot hide a valid alternate correspondence between near faces.
    report('original_boundary_proven')
    return True


def separated_vertex(left, right, tolerance):
    """Find a vertex outside the tolerance of the entire opposite boundary.

    Operands are validated original solids in the same world frame. A missing
    witness, including a distance solver failure, says nothing about equality.
    """
    from OCP.BRep import BRep_Tool
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.Precision import Precision
    from OCP.TopAbs import TopAbs_SOLID, TopAbs_SHELL, TopAbs_VERTEX, TopAbs_FORWARD, TopAbs_REVERSED
    from OCP.TopExp import TopExp, TopExp_Explorer
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from .brep_safety import topology_tolerances

    precision = Precision.Confusion_s()
    limit = tolerance + precision
    shells = []
    for solid in (left, right):
        if solid.ShapeType() != TopAbs_SOLID:
            return None
        it = TopExp_Explorer(solid, TopAbs_SHELL)
        if not it.More():
            return None
        shell = it.Current()
        it.Next()
        if it.More() or not BRep_Tool.IsClosed_s(shell):
            return None
        shells.append(shell)
        limit += max(topology_tolerances(shell).values())

    for side, (source, target) in zip(('A', 'B'), (shells, shells[::-1])):
        vertices = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(source, TopAbs_VERTEX, vertices)
        solver = BRepExtrema_DistShapeShape()
        solver.SetDeflection(precision)
        solver.LoadS2(target)
        # Bound work on large families. A single separated vertex suffices.
        for index in np.linspace(1, vertices.Extent(), min(8, vertices.Extent()), dtype=int):
            vertex = vertices.FindKey(int(index))
            if vertex.Orientation() not in (TopAbs_FORWARD, TopAbs_REVERSED):
                continue
            solver.LoadS1(vertex)
            if solver.Perform() and solver.IsDone() and solver.NbSolution() > 0:
                gap = solver.Value()
                if np.isfinite(gap) and gap > limit:
                    return side, int(index), gap, limit
    return None
