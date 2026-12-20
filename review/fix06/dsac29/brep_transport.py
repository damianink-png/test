"""Exchange OCCT shapes without decimal conversion."""
from pathlib import Path
import hashlib
import os
import tempfile
from OCP.BinTools import BinTools
from OCP.TopoDS import TopoDS_Shape
from OCP.BRep import BRep_Builder
from OCP.BRepTools import BRepTools


def write_brep(shape, path):
    if not BinTools.Write_s(shape, str(path)):
        raise ValueError('Nie udało się zapisać wyniku B-Rep')


def read_brep(path):
    # Older diagnostic workers can still supply an ASCII BRepTools file.
    with Path(path).open('rb') as stream:
        binary = stream.read(64).lstrip().startswith(b'Open CASCADE Topology ')
    shape = TopoDS_Shape()
    ok = (BinTools.Read_s(shape, str(path)) if binary else
          BRepTools.Read_s(shape, str(path), BRep_Builder()))
    if not ok or shape.IsNull():
        raise ValueError('Nie udało się odczytać wyniku B-Rep')
    return shape


def file_signature(path, *, max_bytes=None):
    """Hash the bytes actually written, without loading a complete B-Rep."""
    with Path(path).open('rb') as stream:
        size = os.fstat(stream.fileno()).st_size
        if not size:
            raise ValueError('Pusty plik B-Rep')
        if max_bytes is not None and size > max_bytes:
            return None
        return size, hashlib.file_digest(stream, 'sha256').digest()


def serialized_brep_signature(shape, *, max_bytes=None):
    """Release scratch storage immediately, including when OCCT fails."""
    fd, filename = tempfile.mkstemp(prefix='dscompare_exact_', suffix='.brep')
    try:
        os.close(fd)  # OCCT reopens the path itself on Windows.
        write_brep(shape, filename)
        return file_signature(filename, max_bytes=max_bytes)
    finally:
        Path(filename).unlink(missing_ok=True)


def brep_digest(path):
    return file_signature(path)[1].hex()
