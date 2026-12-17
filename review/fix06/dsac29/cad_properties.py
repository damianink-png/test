"""Consistent adaptive CAD integration across import, matching and Booleans.

The no-Eps OCCT overload uses fixed quadrature: even an exact rational NURBS
cylinder can have a materially wrong mass/inertia. Eps is a dimensionless
integration accuracy, NOT a geometric tolerance and never moves a surface.
"""
import math
from OCP.BRepGProp import BRepGProp
from OCP.TopAbs import TopAbs_SOLID, TopAbs_SHELL
from OCP.TopExp import TopExp_Explorer
from OCP.BRep import BRep_Tool
from OCP.BRepCheck import BRepCheck_Analyzer

RELATIVE_INTEGRATION_ERROR = 1e-12


def has_closed_shells(shape):
    """Check shell boundaries without running a Boolean or repairing topology."""
    if shape.IsNull():
        return False
    shells = TopExp_Explorer(shape, TopAbs_SHELL)
    if not shells.More():
        return False
    while shells.More():
        if not BRep_Tool.IsClosed_s(shells.Current()):
            return False
        shells.Next()
    return True


def volume_properties(shape, properties):
    error = BRepGProp.VolumeProperties_s(shape, properties, RELATIVE_INTEGRATION_ERROR)
    if properties.Mass() != 0 or shape.IsNull() or shape.ShapeType() != TopAbs_SOLID:
        return error
    if not has_closed_shells(shape):
        return error
    if not BRepCheck_Analyzer(shape).IsValid():
        return error
    # On import DescriptionCache supplies the local definition. Request the
    # centre and inertia as well as volume from the independent integrator.
    try:
        accuracy = BRepGProp.VolumePropertiesGK_s(
            shape, properties, 1e-10, True, True, True, True)
        if 0 <= accuracy <= 1e-8 and math.isfinite(properties.Mass()):
            return accuracy
    except RuntimeError:
        pass
    # GK may have partially written its output before failing.
    return BRepGProp.VolumeProperties_s(shape, properties, RELATIVE_INTEGRATION_ERROR)


def surface_properties(shape, properties):
    return BRepGProp.SurfaceProperties_s(shape, properties, RELATIVE_INTEGRATION_ERROR)
