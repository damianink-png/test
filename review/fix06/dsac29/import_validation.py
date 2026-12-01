"""Handle an unmeasurable imported solid without changing its geometry."""
import math
from OCP.GProp import GProp_GProps
from OCP.BRepCheck import BRepCheck_Analyzer
from .cad_properties import volume_properties


class NonPositiveVolume(ValueError):
    def __init__(self, path, volume):
        super().__init__(f'Bryla {path} ma zerowa/ujemna objetosc')
        self.volume = volume


class InvalidStepSolid(ValueError):
    pass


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
