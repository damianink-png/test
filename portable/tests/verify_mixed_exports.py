"""Compare independent AP214 and AP242 exports using the packaged CAD worker."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone
from OCP.TopLoc import TopLoc_Location
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

from dsac29.step_io import ColoredDocument


SHIFT = np.array([130., 280., 524.])
LOCAL_MOVES = {106: .02, 107: 6.}


def export(path, *, new, flat=False, shifted=False):
    schema = 'AP242DIS' if new else 'AP214IS'
    model = ColoredDocument(flat_zw3d=flat)
    insert = BRepPrimAPI_MakeCone(10., 4., 30.).Shape()
    if new:
        # Same analytic surface, but the parameter seam moved by half a turn.
        turn = gp_Trsf()
        turn.SetRotation(gp_Ax1(gp_Pnt(0., 0., 0.), gp_Dir(0., 0., 1.)), np.pi)
        insert = BRepBuilderAPI_Transform(insert, turn, True).Shape()
    for i in range(120):
        if i < 108:
            name = 'C04156745' if new else '04156745'
            shape = insert
            point = np.array([(i % 12) * 55., (i // 12) * 75., (i % 7) * 17.])
            if new:
                point[0] += LOCAL_MOVES.get(i, 0.)
        else:
            # Twelve distinct witnesses separate assembly translation from local moves.
            k = i - 108
            name = f'BASE{k}'
            shape = BRepPrimAPI_MakeBox(16. + 2.5 * k, 44. + 2. * k, 34. + 5. * k).Shape()
            point = np.array([-80. - k * 51., (k % 4) * 120., k * k * 3.])
        position = gp_Trsf()
        position.SetTranslation(gp_Vec(*(point + SHIFT if shifted else point)))
        model.add(shape.Moved(TopLoc_Location(position)), name, (.2, .5, .8))
    from unittest.mock import patch
    with patch.dict(os.environ, DSCOMPARE_STEP_SCHEMA=schema):
        model.write(path)
    with path.open('rb') as stream:
        assert (b'AP242_MANAGED_MODEL' if new else b'AUTOMOTIVE_DESIGN') in stream.read(4096)


def compare(engine, root, old, flat, shifted):
    name = f'mixed_flat_{int(flat)}_shift_{int(shifted)}'
    new = root / (name + '.step')
    export(new, new=True, flat=flat, shifted=shifted)
    out = root / name
    with tempfile.TemporaryDirectory() as cache:
        command = [engine, '--worker', 'compare', '--a', old, '--b', new,
                   '--output', out, '--revision-style', '--generate-step',
                   '--preview3d', '--align-auto']
        process = subprocess.Popen(command, env={**os.environ, 'DSCOMPARE_CACHE_DIR': cache})
        question = out / '_WYROWNANIE_PYTANIE.json'
        deadline = time.monotonic() + 300
        try:
            while process.poll() is None:
                if time.monotonic() > deadline:
                    raise TimeoutError(name)
                assert not question.exists(), f'{name} requested manual alignment'
                time.sleep(.25)
            assert process.returncode == 0 and not question.exists(), name
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    result = json.loads((out / 'PODSUMOWANIE.json').read_text(encoding='utf-8'))
    assert result['analysis_complete'] and result['main_step_ready'] and not result.get('material_errors')
    assert result['statuses'] == {'SAME': 118, 'REMOVED': 2, 'ADDED': 2}, result['statuses']
    pairs = {(r['a_index'], r['b_index'], r['status']) for r in result['records']}
    expected = {(i, i, 'SAME') for i in range(120) if i not in LOCAL_MOVES}
    expected.update((i, None, 'REMOVED') for i in LOCAL_MOVES)
    expected.update((None, i, 'ADDED') for i in LOCAL_MOVES)
    assert pairs == expected and len(result['records']) == len(expected), pairs ^ expected
    alignment = result['alignment']
    assert bool(alignment.get('applied')) == shifted, alignment
    if shifted:
        np.testing.assert_allclose(alignment['translation_B_to_A_mm'], -SHIFT, rtol=0, atol=1e-5)
    print(f'MIXED_STEP_PASS {name} 106 repeats, 12 anchors, 2 local moves', flush=True)


if __name__ == '__main__':
    executable, destination = (Path(arg).resolve() for arg in sys.argv[1:])
    destination.mkdir(parents=True, exist_ok=False)
    source = destination / 'old.step'
    export(source, new=False)
    for flat_mode in (False, True):
        for translate in (False, True):
            compare(executable, destination, source, flat_mode, translate)
