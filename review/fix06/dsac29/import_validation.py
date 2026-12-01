"""Handle an unmeasurable imported solid without changing its geometry."""
import math
from OCP.GProp import GProp_GProps
from OCP.Precision import Precision
from OCP.BRepCheck import BRepCheck_Analyzer
from .cad_properties import volume_properties


class InvalidStepSolid(ValueError):
    pass


class NonPositiveVolume(InvalidStepSolid):
    def __init__(self, path, volume):
        super().__init__(f'Nie można porównać części: {path}\n'
                         f'Niepotwierdzona dodatnia objętość ({volume:.9g} mm³).')
        self.volume = volume


def validate_thin_solid(shape, path, volume, area):
    # A void coincident with its outer shell can leave either sign of roundoff.
    # Thickness only triggers inspection; valid thin solids keep their mass.
    if volume <= area * Precision.Confusion_s() and not BRepCheck_Analyzer(shape).IsValid():
        raise InvalidStepSolid(f'Nie można porównać części: {path}\nBryła ma niepoprawną '
                               f'strukturę B-Rep przy objętości {volume:.9g} mm³.')


def orient_positive_solid(shape, path, volume=None):
    if volume is None:
        props = GProp_GProps()
        volume_properties(shape, props)
        volume = float(props.Mass())
    valid = BRepCheck_Analyzer(shape).IsValid()
    if valid and math.isfinite(volume) and volume < 0:
        corrected = shape.Reversed()
        check = GProp_GProps()
        volume_properties(corrected, check)
        if math.isfinite(check.Mass()) and check.Mass() > 0:
            return corrected
    reason = 'niepoprawną strukturę B-Rep' if not valid else 'niepotwierdzoną dodatnią objętość'
    raise InvalidStepSolid(f'Nie można porównać części: {path}\nBryła ma {reason} '
                           f'(objętość ze znakiem: {volume:.9g} mm³). Napraw tę część '
                           'w programie CAD i ponownie wyeksportuj STEP.')
