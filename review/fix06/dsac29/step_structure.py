"""Read-only STEP scans without copying a potentially gigabyte-sized file.

Mappings and handles are closed before callers rename/delete output on Windows.
Patterns and token counting retain the original structural verification rules.
"""
from contextlib import contextmanager
import mmap
import re


@contextmanager
def mapped_step(path):
    with open(path,'rb') as source:
        if source.seek(0,2)==0:
            yield b''
        else:
            with mmap.mmap(source.fileno(),0,access=mmap.ACCESS_READ) as data:
                yield data


def entity_records(data, name):
    """Yield offsets after NAME( for records matching ^#digits whitespace = whitespace NAME(."""
    # Most of a STEP is coordinates and geometry. Search for the literal in
    # native code and check the record prefix only at its rare occurrences.
    for hit in re.finditer(re.escape(name + b'('), data):
        pos = hit.start() - 1
        while pos >= 0 and data[pos] in b' \t\r\n\v\f':
            pos -= 1
        if pos < 0 or data[pos] != ord('='):
            continue
        pos -= 1
        while pos >= 0 and data[pos] in b' \t\r\n\v\f':
            pos -= 1
        last_digit = pos
        while pos >= 0 and 48 <= data[pos] <= 57:
            pos -= 1
        if pos < last_digit and pos >= 0 and data[pos] == ord('#') and (pos == 0 or data[pos-1] == 10):
            yield hit.end()


def structure_counts(path):
    with mapped_step(path) as data:
        result={key:sum(1 for _ in re.finditer(re.escape(token),data)) for key,token in (
            ('colors',b'COLOUR_RGB('),('styles',b'STYLED_ITEM('),
            ('alpha',b'SURFACE_STYLE_TRANSPARENT('))}
        for key,token in (('products',b'PRODUCT'),('usages',b'NEXT_ASSEMBLY_USAGE_OCCURRENCE'),('representations',b'SHAPE_REPRESENTATION')):
            result[key]=sum(1 for _ in entity_records(data,token))
        return result
